// An organisation signs in, a shop owner agrees through its request link, and the shop appears on its desk. Disposable API.
const assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const {once}=require('node:events');
const readline=require('node:readline');
const path=require('node:path');
const {chromium}=require('../web/node_modules/playwright');

(async()=>{
  const server=spawn(process.env.PYTHON||'python',['scripts/serve_golden_site.py'],{cwd:path.resolve(__dirname,'..'),stdio:['ignore','pipe','inherit']});
  let browser;
  try{
    const [origin]=await Promise.race([once(readline.createInterface({input:server.stdout}),'line'),once(server,'exit').then(()=>{throw Error('Synthetic server failed to start');})]);
    let ready=false;
    for(let i=0;i<100&&!ready;i++){try{ready=(await fetch(origin+'/api/ready')).ok;}catch{}if(!ready)await new Promise(r=>setTimeout(r,100));}
    assert.ok(ready);
    browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined});
    const errors=[];
    async function visitor(width){
      const context=await browser.newContext({viewport:{width,height:900},locale:process.env.SHOT_LOCALE||'en-US',timezoneId:'Asia/Dhaka',reducedMotion:'reduce'});
      await context.route(/^https?:\/\//,r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
      const page=await context.newPage();page.setDefaultTimeout(15000);page.on('pageerror',e=>errors.push(e.message));return page;
    }
    const shot=(page,name)=>process.env.ORG_SHOTS?page.screenshot({path:path.join(process.env.ORG_SHOTS,name+'.png'),fullPage:true}):null;
    const narrow=page=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1);
    const headers={Origin:origin,'X-SafeLedger-Client':'web'},password='Fictional desk passphrase 57!';

    const officer=await visitor(1280);
    await officer.goto(origin+'/partner');
    await officer.getByRole('heading',{name:/See a shop’s cash flow/}).waitFor();await shot(officer,'1-door');
    await officer.getByRole('button',{name:'Create account'}).first().click();
    await officer.locator('#username').fill('desk_admin');await officer.locator('#password').fill(password);
    await officer.locator('form button.full-width').click();
    await officer.getByLabel('Name of the organisation').fill('Synthetic SME Foundation');
    await officer.getByLabel('Kind of organisation').selectOption('foundation');await shot(officer,'2-new');
    await officer.getByRole('button',{name:'Open the desk'}).click();
    await officer.getByRole('heading',{name:'No shop has shared its summary yet'}).waitFor();
    const link=await officer.getByLabel('Your request link').inputValue();
    assert.match(link,/\/\?share=[A-HJKMNP-Z2-9]{12}$/);await shot(officer,'3-empty-desk');

    // The owner opens the link on a phone, signs in, and lands on the question with the organisation's name.
    const owner=await visitor(390);
    assert.equal((await owner.request.post(origin+'/api/auth/signup',{headers,data:{username:'shop_owner',password}})).status(),201);
    await owner.goto(link);
    const asking=owner.locator('.lender-asking');
    await asking.getByText('Synthetic SME Foundation asks to see your shop’s summary').waitFor();
    await asking.getByText(/Capzoryx has not checked who they are/).waitFor();
    assert.equal(new URL(owner.url()).search,'');
    const card=owner.locator('#lender-access');
    await card.getByLabel('Your shop’s name, as they know it').fill('Synthetic Grocery');
    // The setup window must stay away: opening late, it took the keyboard while the owner was typing.
    await owner.waitForLoadState('networkidle');assert.equal(await owner.getByRole('dialog',{name:'Set up your business'}).count(),0);
    await card.scrollIntoViewIfNeeded();await shot(owner,'4-owner-asked');assert.ok(await narrow(owner));
    await card.getByRole('button',{name:'Agree and share'}).click();
    await card.getByText(/can now see your summary/).waitFor();
    await card.getByText('Not looked at yet',{exact:false}).waitFor();await shot(owner,'5-owner-shared');

    await officer.reload();
    await officer.getByRole('button',{name:'Open the report of Synthetic Grocery'}).click();
    await officer.getByRole('heading',{name:'Screening band N'}).waitFor();
    await officer.getByLabel(/Where this request stands/).selectOption('reviewing');await officer.getByRole('button',{name:'Save and tell the owner'}).click();await officer.getByRole('button',{name:'Save and tell the owner'}).waitFor({state:'detached'});await shot(officer,'6-report');
    await officer.getByRole('button',{name:/All shops/}).click();
    await officer.getByText('Looking at it').first().waitFor();await shot(officer,'7-desk');
    await officer.getByRole('button',{name:'Invite a colleague'}).click();
    const team=await officer.getByLabel(/Send this to one colleague/).inputValue();

    const colleague=await visitor(390);
    await colleague.goto(team);
    await colleague.getByRole('button',{name:'Create account'}).first().click();
    await colleague.locator('#username').fill('desk_officer');await colleague.locator('#password').fill(password);
    await colleague.locator('form button.full-width').click();
    await colleague.getByRole('button',{name:'Join the team'}).click();
    await colleague.getByRole('button',{name:'Open the report of Synthetic Grocery'}).waitFor();await shot(colleague,'8-officer-phone');
    assert.ok(await narrow(colleague));assert.equal(await colleague.getByRole('heading',{name:'Your team'}).count(),0);

    await card.getByRole('button',{name:'See who has access'}).click();
    await card.getByText('They are looking at it',{exact:false}).waitFor();
    await card.getByRole('button',{name:'Stop access'}).click();
    await card.getByText('Stopped',{exact:false}).waitFor();
    await colleague.reload();
    await colleague.getByRole('heading',{name:'No shop has shared its summary yet'}).waitFor();
    assert.deepEqual(errors,[]);
    console.log('PASS organisation signs in, owner agrees to a named request, team reads only the shared summary, and stopping ends it for everyone');
  }finally{await browser?.close();server.kill('SIGTERM');}
})().catch(error=>{console.error(error);process.exit(1);});
