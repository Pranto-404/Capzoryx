// Close a cash gap from the first figure to the follow-up list, and bring a statement and a journal into the books. Disposable API, made-up shop.
const assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const {randomUUID}=require('node:crypto');
const {once}=require('node:events');
const fs=require('node:fs');
const readline=require('node:readline');
const path=require('node:path');
const {chromium}=require('../web/node_modules/playwright');

const day=n=>new Date(Date.now()+6*36e5+n*864e5).toISOString().slice(0,10);
function books(days,big){
  const cash=(id,direction,amount,offset,status='cleared')=>({source_record_id:id,event_id:id,direction,status,effective_on:day(offset),amount_minor:amount,currency:'BDT',invoice_id:null});
  const events=[cash('rent','outflow',big,10,'scheduled'),cash('wages','outflow',9000000,14,'scheduled')];
  for(let n=days;n>0;n--)events.push(cash('in'+n,'inflow',300000+n%7*20000,-n),cash('out'+n,'outflow',280000+n%5*10000,-n));
  return {opening_source_id:'open',opening_on:day(-days-5),as_of:day(0),opening_balance_minor:20000000,currency:'BDT',invoices:[],events};
}

(async()=>{
  const root=path.resolve(__dirname,'..'),server=spawn(process.env.PYTHON||'python',['scripts/serve_golden_site.py'],{cwd:root,stdio:['ignore','pipe','inherit']});
  let browser,last;
  try{
    const [origin]=await Promise.race([once(readline.createInterface({input:server.stdout}),'line'),once(server,'exit').then(()=>{throw Error('Synthetic server failed to start');})]);
    let ready=false;
    for(let i=0;i<100&&!ready;i++){try{ready=(await fetch(origin+'/api/ready')).ok;}catch{}if(!ready)await new Promise(r=>setTimeout(r,100));}
    assert.ok(ready);
    browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined});
    const errors=[],headers={Origin:origin,'X-SafeLedger-Client':'web'},password='Fictional finance passphrase 57!',shots=process.env.CAP_SHOTS;
    if(shots)fs.mkdirSync(shots,{recursive:true});
    const shot=async(page,name)=>{const width=page.viewportSize().width;assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),name+' is wider than the screen');
      if(shots){await page.setViewportSize({width,height:Math.min(7000,await page.evaluate(()=>document.documentElement.scrollHeight))});await page.screenshot({path:path.join(shots,`${name}.png`)});await page.setViewportSize({width,height:900});}};
    async function shop(name,width,data){
      const context=await browser.newContext({viewport:{width,height:900},locale:'en-US',timezoneId:'Asia/Dhaka',reducedMotion:'reduce',acceptDownloads:true});
      await context.route(/^https?:\/\//,r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
      const page=await context.newPage();page.setDefaultTimeout(10000);last=page;page.on('pageerror',e=>errors.push(e.message));
      const post=async(url,body,status=201)=>{let r=await page.request.post(origin+'/api'+url,{headers,data:body});
        if(r.status()===429){await page.waitForTimeout(((await r.json()).error.retry_after+1)*1000);r=await page.request.post(origin+'/api'+url,{headers,data:body});}  // sign-ups are limited each minute
        assert.equal(r.status(),status,url+' '+await r.text());return r.json();};
      await post('/auth/signup',{username:name,password});await post('/workspace/import',data);
      const me=await (await page.request.get(origin+'/api/session',{headers})).json();
      const open=async id=>{const phone=width<760;await page.locator(phone?'.app-tabs':'.more-toggle[aria-controls=more-pages]').waitFor();
        const item=page.locator('button[data-tour="'+id+'"]').first();if(!await item.isVisible())await page.locator(phone?'.more-toggle[aria-haspopup=dialog]':'.more-toggle[aria-controls=more-pages]').click();await item.click();};
      const enter=async()=>{await page.goto(origin);await page.locator('dialog[open], [role=dialog]').getByRole('button',{name:/later|skip|not now|পরে/i}).click({timeout:5000}).catch(()=>{});};
      // The same page once more in Bangla, for its picture and its width.
      const bangla=async(tab,name,go)=>{await page.evaluate(()=>localStorage.setItem('capzoryx-lang','bn'));await page.reload();await open(tab);await go();await shot(page,name+'-bn-'+width);};
      return {page,post,open,enter,me,bangla};
    }
    const owe=async(s,name,amount,due)=>{const {id}=await s.post('/workspace/customers',{request_id:randomUUID(),name});await s.post('/workspace/receivables',{request_id:randomUUID(),customer_id:id,number:null,currency:'BDT',amount_minor:amount,issued_on:day(-5),due_on:due});};

    const gap=async width=>{
      const s=await shop('cap_owner_'+width,width,books(130,36000000)),{page}=s,tag=width;
      await owe(s,'Karim Store',16000000,day(20));await owe(s,'Rahima Traders',12000000,day(22));
      const quote={quote_id:'quote-1',lender_name:'Sample Bank',product_type:'term_loan',currency:'BDT',principal_minor:15000000,upfront_fee_minor:100000,rate_type:'annual_reducing',rate_bps:1200,repayment:'equal_installments',installments:12,term_days:360,quote_source:'Made-up offer letter',quoted_on:day(0)};
      await s.enter();await page.evaluate(([k,q])=>sessionStorage.setItem(k,JSON.stringify([q])),[`safeledger-financing-quotes-v1:${s.me.user_id}:${s.me.business_id}`,quote]);
      await s.open('Cash flow');const box=page.locator('#cash-gap');await box.locator('.fin-card').first().waitFor();
      await box.getByText(/You could be .* short, first on/).waitFor();await box.getByRole('heading',{name:/Ask customers to pay earlier/}).waitFor();await box.getByRole('heading',{name:/Borrow from Sample Bank/}).waitFor();
      await box.getByText('You typed this offer in.',{exact:false}).waitFor();await shot(page,'1-gap-'+tag);
      const before=await page.request.get(origin+'/api/workspace',{headers}).then(r=>r.json());
      await box.getByText(/^Payments in the next 30 days/).click();await box.locator('.gap-waits input[type=checkbox]').first().check();
      assert.ok(await box.getByRole('button',{name:/Add to my follow-ups/}).isDisabled(),'an old answer must not be accepted');
      await box.getByText('Something you plan to buy').click();await box.getByLabel('What will you buy?').fill('Festival stock');await box.getByLabel(/^Amount/).fill('50000');await box.getByLabel('Planned for').fill(day(8));await box.getByLabel(/Could wait until/).fill(day(40));await box.getByRole('button',{name:'Add',exact:true}).click();
      await box.getByRole('button',{name:'Compare again'}).click();await box.getByRole('heading',{name:/Pay some bills later/}).waitFor();await box.getByRole('heading',{name:/Buy it later/}).waitFor();
      await box.getByText('Where these figures come from').click();await shot(page,'2-compared-'+tag);
      await box.getByRole('button',{name:/Add to my follow-ups/}).click();await box.getByText(/Added to your follow-ups/).waitFor();
      const after=await page.request.get(origin+'/api/workspace',{headers}).then(r=>r.json());
      assert.equal(after.snapshot.balance_minor,before.snapshot.balance_minor);assert.equal(after.events.length,before.events.length);
      const rows=box.locator('#gap-tasks + ul > li'),count=await rows.count();assert.ok(count>=1);assert.match(await rows.first().textContent(),/Karim Store|Rahima Traders/);await shot(page,'3-accepted-'+tag);
      await rows.first().getByRole('button',{name:'Done'}).click();await page.waitForFunction(n=>document.querySelectorAll('#gap-tasks + ul > li').length===n-1,count);
      await box.getByRole('button',{name:'Open Loans'}).click();await page.getByText('Sample Bank').first().waitFor();
      await s.bangla('Cash flow','gap',()=>box.locator('.fin-card').first().waitFor());
    };
    const calm=async()=>{
      const s=await shop('cap_calm',1280,books(20,100000));await s.enter();await s.open('Cash flow');
      await s.page.getByText(/This needs .* days of records/).first().waitFor();await s.page.getByRole('heading',{name:'What is already written down'}).waitFor();await s.page.locator('#cash-gap').getByText('Where these figures come from').waitFor();await shot(s.page,'4-new-shop');
    };
    const files=async width=>{
      const s=await shop('cap_files_'+width,width,{...books(50,100000),opening_on:'2026-10-01',opening_balance_minor:4000000}),{page}=s,tag=width;await s.enter();
      if(width>760){await s.open('Cash flow');await page.getByText(/The 30-day view opens after/).waitFor();await page.getByText('How often has this been right?').click();await shot(page,'5-seven-days-only');}
      await s.open('Data');
      if(width<760)await page.locator('.jump-chips button').last().click();
      const box=page.locator('#statement-review');await box.locator('summary').first().click();
      const bring=async(label,file,kind)=>{await box.locator('select').first().selectOption(kind);await box.locator('input:not([type])').first().fill(label);await box.locator('input[type=file]').setInputFiles(file);await box.locator('form button').click();await box.locator('.import-states').waitFor();};
      const sample=n=>path.join(root,'web/public/samples',n);
      await bring('Current',sample('capzoryx-statement-sample.csv'),'statement');
      await box.getByText('The rows add up exactly to the closing balance.').waitFor();await box.getByRole('button',{name:'Select all new rows'}).click();await shot(page,'6-statement-'+tag);
      await box.getByRole('button',{name:'Record 5 selected rows'}).click();await box.getByText('Rows recorded: 5').waitFor();
      await bring('Accountant',sample('capzoryx-journal-sample.csv'),'journal');await box.getByText('This is the opening balance, not a movement.',{exact:false}).waitFor();await shot(page,'7-journal-'+tag);
      await bring('Current',sample('capzoryx-statement-sample.csv'),'statement');assert.equal(await box.locator('[data-state=MATCHED] b').textContent(),'5');
      const [file]=await Promise.all([page.waitForEvent('download'),box.getByRole('link',{name:'bank statement'}).click()]);assert.match(fs.readFileSync(await file.path(),'utf8'),/^Date,Reference/);
      await s.open('Watch');await page.getByRole('heading',{name:'How complete are your books?'}).waitFor();await shot(page,'8-complete-'+tag);
      await s.bangla('Watch','complete',()=>page.locator('.fin-checks').waitFor());
      await s.bangla('Data','files',async()=>{if(width<760)await page.locator('.jump-chips button').last().click();if(!await box.locator('form').isVisible())await box.locator('summary').first().click();await bring('Current',sample('capzoryx-statement-sample.csv'),'statement');});
    };
    await Promise.all([gap(1280),gap(360),calm(),files(1280),files(360)]);
    assert.deepEqual(errors,[]);
    console.log('PASS cash gap from need to follow-up list, and a statement and a journal into the books, on a computer and a phone');
  }catch(error){if(process.env.CAP_SHOTS)await last?.screenshot({path:path.join(process.env.CAP_SHOTS,'failed.png'),fullPage:true}).catch(()=>{});throw error;
  }finally{await browser?.close();server.kill('SIGTERM');}
})().catch(error=>{console.error(error);process.exit(1);});
