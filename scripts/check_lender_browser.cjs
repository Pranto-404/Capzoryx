// Owner-issued lender access, using the real page and a disposable API. No hosted data or keys.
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
    async function session(width){
      const context=await browser.newContext({viewport:{width,height:860},locale:'en-US',timezoneId:'Asia/Dhaka'});
      await context.route(/^https?:\/\//,r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
      const page=await context.newPage();page.setDefaultTimeout(15000);return page;
    }
    const owner=await session(1280);
    const headers={Origin:origin,'X-SafeLedger-Client':'web'};
    const signup=await owner.request.post(origin+'/api/auth/signup',{headers,data:{username:'lender_synthetic',password:'Fictional lender workspace 57!'}});
    assert.equal(signup.status(),201);
    await owner.goto(origin);
    await owner.getByRole('dialog',{name:'Set up your business'}).getByRole('button',{name:'Not now'}).click();
    const settings=owner.locator('nav [data-tour="Settings"]');
    if(!await settings.isVisible())await owner.locator('nav .more-toggle').click();
    await settings.click();await owner.getByRole('tab',{name:'Connections'}).click();
    const grant=owner.locator('#lender-access');
    await grant.getByLabel('Lender name').fill('Synthetic lender desk');
    await grant.getByRole('button',{name:'Create lender access'}).click();
    const link=grant.getByRole('link',{name:'See what they see'});
    await link.waitFor();const url=await link.getAttribute('href');
    assert.ok(url.startsWith(origin+'/lender#czl_'));
    const key=new URL(url).hash.slice(1);
    const lender=await session(390);
    const errors=[];lender.on('pageerror',error=>errors.push(error.message));
    await lender.goto(origin+'/lender#%');
    await lender.getByRole('heading',{name:'Lender desk'}).waitFor();
    assert.equal(new URL(lender.url()).hash,'');assert.deepEqual(errors,[]);
    await lender.getByRole('button',{name:'Open a sample desk'}).click();
    const rows=lender.locator('.desk-table tbody tr');
    assert.equal(await rows.count(),6);
    await lender.getByLabel('Yearly interest (%)').fill('0.00000000000001');
    assert.doesNotMatch(await lender.locator('.desk-loan [role=status]').innerText(),/∞|NaN/);
    await lender.getByLabel('Yearly interest (%)').fill('14');
    await lender.locator('.desk-counts button[data-verdict=fits]').click();
    assert.equal(await rows.count(),2);
    await lender.getByLabel('Loan amount (BDT)').fill('1000000000');
    assert.equal(await rows.count(),6); // Changing the loan may remove every match for the old filter.
    await lender.getByLabel('Loan amount (BDT)').fill('200000');
    await lender.locator('.desk-counts button[data-verdict=fits]').click();
    await lender.getByLabel('Link or key from the owner').fill(url);
    await lender.getByLabel('Shop name, for your list').fill('Synthetic shop');
    await lender.getByRole('button',{name:'Add shop'}).click();
    await lender.getByRole('button',{name:'Open the report of Synthetic shop'}).waitFor();
    assert.equal(await rows.count(),1);assert.match(await rows.first().innerText(),/Too early/);
    await lender.getByRole('button',{name:'Open the report of Synthetic shop'}).click();
    await lender.getByRole('heading',{name:'Screening band N'}).waitFor();
    await lender.getByRole('heading',{name:'Money in and out by month'}).waitFor();
    assert.ok(await lender.evaluate(()=>document.documentElement.scrollWidth<=392));
    assert.equal(await lender.evaluate(()=>localStorage.getItem('capzoryx-lender-desk')),null);
    // Lender bearer is not an owner session, and revocation immediately rejects new reads.
    const authorization={Authorization:'Bearer '+key};
    assert.equal((await lender.request.get(origin+'/api/workspace',{headers:authorization})).status(),401);
    const profile=await lender.request.get(origin+'/api/lender/v1/profile',{headers:authorization});assert.equal(profile.status(),200);
    assert.equal((await profile.json()).credit_profile.band,'N');
    await grant.getByRole('button',{name:'Stop access'}).click();
    await grant.getByText('Stopped',{exact:false}).waitFor();
    assert.equal((await lender.request.get(origin+'/api/lender/v1/profile',{headers:authorization})).status(),401);
    const fresh=await session(390);await fresh.goto(url);
    await fresh.getByText(/This key does not work/).waitFor();
    assert.equal(new URL(fresh.url()).hash,'');
    assert.deepEqual(errors,[]);
    console.log('PASS owner shares and revokes access, lender reads only aggregates, malformed links recover, loan and shop filters remain usable');
  }finally{await browser?.close();server.kill('SIGTERM');}
})().catch(error=>{console.error(error);process.exit(1);});
