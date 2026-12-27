// Money watch, usual trade, credit view, savings plan, pay abroad, journal, and a lender's no that a person must give. Disposable API.
const assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const {once}=require('node:events');
const fs=require('node:fs');
const readline=require('node:readline');
const path=require('node:path');
const {chromium}=require('../web/node_modules/playwright');

const day=n=>new Date(Date.now()+6*36e5+n*864e5).toISOString().slice(0,10);
function books(){
  const cash=(id,direction,amount,offset,invoice_id=null)=>({source_record_id:id,event_id:id,direction,status:'cleared',effective_on:day(offset),amount_minor:amount,currency:'BDT',invoice_id});
  const bill=(id,vendor,amount,offset,number=id)=>({source_record_id:id,invoice_id:id,vendor_id:vendor,invoice_number:number,issued_on:day(offset),due_on:day(offset+60),amount_minor:amount,currency:'BDT',status:'open'});
  const events=[],invoices=[];
  for(let n=130;n>0;n--)events.push(cash('in'+n,'inflow',300000+n%7*20000,-n),cash('out'+n,'outflow',200000+n%5*10000,-n));
  for(let n=1;n<13;n++)invoices.push(bill('r'+n,'rahman_traders',400000+n*1000,-n*8));
  invoices.push(bill('twin1','karim_store',650000,-3,'K-77'),bill('twin2','karim_store',650000,-3,'K77'),bill('fake','rahman_tradars',420000,-1));
  events.push(cash('zero','outflow',21000000,-1));
  return {opening_source_id:'open',opening_on:day(-140),as_of:day(0),opening_balance_minor:40000000,currency:'BDT',invoices,events};
}

(async()=>{
  const server=spawn(process.env.PYTHON||'python',['scripts/serve_golden_site.py'],{cwd:path.resolve(__dirname,'..'),stdio:['ignore','pipe','inherit']});
  let browser,last;
  try{
    const [origin]=await Promise.race([once(readline.createInterface({input:server.stdout}),'line'),once(server,'exit').then(()=>{throw Error('Synthetic server failed to start');})]);
    let ready=false;
    for(let i=0;i<100&&!ready;i++){try{ready=(await fetch(origin+'/api/ready')).ok;}catch{}if(!ready)await new Promise(r=>setTimeout(r,100));}
    assert.ok(ready);
    browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined});
    const errors=[],headers={Origin:origin,'X-SafeLedger-Client':'web'},password='Fictional finance passphrase 57!',shots=process.env.FIN_SHOTS;
    if(shots)fs.mkdirSync(shots,{recursive:true});
    async function visitor(width){
      const context=await browser.newContext({viewport:{width,height:900},locale:'en-US',timezoneId:'Asia/Dhaka',reducedMotion:'reduce',acceptDownloads:true});
      await context.route(/^https?:\/\//,r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
      const page=await context.newPage();page.setDefaultTimeout(8000);last=page;page.on('pageerror',e=>errors.push(e.message));return page;
    }
    // Each owner walks the same path, one on a computer and one on a small phone, where nothing may stick out.
    const shot=async(page,name)=>{const width=page.viewportSize().width;assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),name+' is wider than the screen');
      // A full-page picture narrows the window for a moment, and the app would switch to its phone layout and back. A tall window does not.
      if(shots){await page.setViewportSize({width,height:Math.min(6000,await page.evaluate(()=>document.documentElement.scrollHeight))});await page.screenshot({path:path.join(shots,`${name}-${width}.png`)});await page.setViewportSize({width,height:900});}};
    const post=async(page,url,data,status)=>{const r=await page.request.post(origin+'/api'+url,{headers,data});assert.equal(r.status(),status,url+' '+await r.text());return r.json();};

    const walk=async width=>{
    const owner=await visitor(width);
    await post(owner,'/auth/signup',{username:'fin_owner_'+width,password},201);await post(owner,'/workspace/import',books(),201);
    await owner.goto(origin);
    const later=owner.getByRole('dialog',{name:'Set up your business'}).getByRole('button',{name:/later|skip|not now/i});
    await later.click({timeout:4000}).catch(()=>{});
    const open=async id=>{const phone=width<760;await owner.locator(phone?'.app-tabs':'.more-toggle[aria-controls=more-pages]').waitFor();
      const item=owner.locator('button[data-tour="'+id+'"]').first();if(!await item.isVisible())await owner.locator(phone?'.more-toggle[aria-haspopup=dialog]':'.more-toggle[aria-controls=more-pages]').click();await item.click();};
    const heading=(name,level=2)=>owner.getByRole('heading',{name,level}).waitFor();

    await owner.getByText(/entr(y|ies) to look at/).first().waitFor();await shot(owner,'0-today');
    await open('Watch');await heading(/entries to look at/);await heading(/A name that looks like another/,3);await heading(/The same bill twice/,3);await heading(/An amount far from your usual/,3);
    const fake=owner.locator('.fin-case',{hasText:'A name that looks like another'});
    await fake.getByRole('button',{name:'Something is wrong'}).click();await owner.getByText('This bill cannot be paid from Capzoryx until you say it is fine.').waitFor();await fake.getByText('Marked wrong').waitFor();
    await owner.getByText('What it looks for, and what it misses').click();await shot(owner,'1-watch');

    await open('Cash flow');await heading('If trade goes on as usual');await owner.getByRole('button',{name:'7 days',exact:true}).last().click();
    await owner.getByText('How often has this been right?').click();await owner.getByText('Just using your daily average').waitFor();await shot(owner,'2-usual');

    await open('Financing');await heading('How a lender would read your books');await owner.getByText(/checks pass/).waitFor();await shot(owner,'3-credit');

    await open('Plan');await heading('Plan a savings goal');
    await owner.getByLabel(/How much do you need/).fill('5,00,000');await owner.getByLabel(/You can put in each month/).fill('7000');
    await owner.getByRole('button',{name:'Work it out'}).click();await heading('Three ways to do it');
    assert.equal(await owner.locator('.fin-card').count(),3);await owner.getByText('You said you would stop if it fell.',{exact:false}).first().waitFor();
    await owner.getByText('Six real years in Bangladesh').click();await shot(owner,'4-plan');

    await open('Abroad');await owner.getByRole('button',{name:'Fill in an example'}).click();await owner.getByText('This example is made up.',{exact:false}).waitFor();
    await owner.getByRole('button',{name:'Compare',exact:true}).click();await heading('Some papers are still missing');
    await heading(/costs the least of those that work/);await owner.getByText('Hidden in the rate').first().waitFor();await shot(owner,'5-abroad');
    await owner.locator('.fin-card[data-best=true]').getByRole('button',{name:'Keep this plan'}).click();await heading('Your payments abroad');
    await owner.getByText('It is done. Write what happened').click();await owner.getByLabel(/What left your account/).fill('210000');await owner.getByLabel(/What the payee received/).fill('11850');
    await owner.getByRole('button',{name:'Compare with the plan'}).click();await owner.getByText(/150(\.00)? less than planned/).waitFor();await shot(owner,'6-abroad-done');
    // A name from the public United Nations list: nothing can be kept until a person says it was checked.
    await owner.getByLabel('Who gets the money?').fill('Eric Badege');await owner.getByRole('button',{name:'Compare',exact:true}).click();
    await heading('Stop. A person must check this first');assert.ok(await owner.getByRole('button',{name:'Keep this plan'}).first().isDisabled());await shot(owner,'7-abroad-stop');
    await owner.getByLabel(/has checked this payee/).check();assert.ok(await owner.getByRole('button',{name:'Keep this plan'}).first().isEnabled());

    await open('Settings');await owner.getByRole('tab',{name:/Data/}).or(owner.getByRole('button',{name:/^Data/})).first().click();
    const [file]=await Promise.all([owner.waitForEvent('download'),owner.getByRole('button',{name:'Accountant’s journal (CSV)'}).click()]);
    const rows=fs.readFileSync(await file.path(),'utf8').trim().split('\r\n').slice(1),minor=v=>Math.round(Number(v||0)*100);
    let debit=0,credit=0,cash=0;for(const r of rows){const c=r.split(',').slice(-3),d=minor(c[0]),k=minor(c[1]);debit+=d;credit+=k;if(r.split(',')[2]==='Cash and bank')cash+=d-k;}
    assert.ok(rows.length>500);assert.equal(debit,credit);
    const b=books(),end=b.events.reduce((s,e)=>s+(e.direction==='inflow'?1:-1)*e.amount_minor,b.opening_balance_minor);assert.equal(cash,end);
    return owner;};
    const [,owner]=await Promise.all([walk(1280),walk(360)]);

    // The lender says no: a person must say so, with reasons; the owner reads them and asks once for another look.
    const officer=await visitor(1280);
    await officer.goto(origin+'/partner');await officer.getByRole('button',{name:'Create account'}).first().click();
    await officer.locator('#username').fill('fin_desk');await officer.locator('#password').fill(password);await officer.locator('form button.full-width').click();
    await officer.getByLabel('Name of the organisation').fill('Synthetic Lender');await officer.getByLabel('Kind of organisation').selectOption({index:1});await officer.getByRole('button',{name:'Open the desk'}).click();
    const link=await officer.getByLabel('Your request link').inputValue();
    await owner.goto(link);const card=owner.locator('#lender-access');
    await card.getByLabel('Your shop’s name, as they know it').fill('Synthetic Grocery');await card.getByRole('button',{name:'Agree and share'}).click();await card.getByText(/can now see your summary/).waitFor();
    await officer.reload();await officer.getByRole('button',{name:'Open the report of Synthetic Grocery'}).click();
    const status=officer.locator('form.partner-status');await status.getByLabel(/Where this request stands/).selectOption('declined');
    const save=status.getByRole('button',{name:'Save and tell the owner'});assert.ok(await save.isDisabled());
    await status.getByLabel('Papers are missing').check();assert.ok(await save.isDisabled());
    await status.getByLabel(/A person read this report and decided/).check();await shot(officer,'8-decide');await save.click();await save.waitFor({state:'detached'});
    await owner.goto(link);await owner.locator('#lender-access').getByRole('button',{name:'See who has access'}).click();
    await card.getByText('Papers are missing',{exact:false}).waitFor();await card.getByRole('button',{name:'Ask a person to look again'}).click();await card.getByText('You asked them to look again once.').waitFor();await shot(owner,'9-owner-no');
    await officer.reload();await officer.getByText('asked to look again',{exact:false}).first().waitFor();await shot(officer,'10-desk-again');

    assert.deepEqual(errors,[]);
    console.log('PASS money watch, usual trade, credit view, savings plan, pay abroad, journal and a lender decision made by a person');
  }catch(error){if(process.env.FIN_SHOTS)await last?.screenshot({path:path.join(process.env.FIN_SHOTS,'failed.png'),fullPage:true}).catch(()=>{});throw error;
  }finally{await browser?.close();server.kill('SIGTERM');}
})().catch(error=>{console.error(error);process.exit(1);});
