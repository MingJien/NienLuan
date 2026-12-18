import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp,mkdir,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve,sep,basename} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createServer} from 'node:net';
import {setTimeout as delay} from 'node:timers/promises';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const root=fileURLToPath(new URL('../../',import.meta.url));
const temporary=await mkdtemp(join(tmpdir(),'dauvet-auth-browser-'));
const output=process.env.E2E_OUTPUT_DIR || temporary;await mkdir(output,{recursive:true});
const finder=createServer();await new Promise(r=>finder.listen(0,'127.0.0.1',r));const port=finder.address().port;await new Promise(r=>finder.close(r));
const base=`http://127.0.0.1:${port}`;
const python=process.env.DAUVET_PYTHON || join(root,'.venv','Scripts','python.exe');
const pass='Browser-test-password-2026',newPass='Changed-browser-password-2026';
const server=spawn(python,['backend/run.py'],{cwd:root,windowsHide:true,env:{...process.env,PORT:String(port),DATABASE_URL:'sqlite:///'+join(temporary,'auth.sqlite').replaceAll('\\','/'),DEMO_QUICK_LOGIN:'true',DEMO_ADMIN_PASSWORD:pass,DEMO_USER_PASSWORD:pass},stdio:['ignore','pipe','pipe']});
let log='',browser;server.stdout.on('data',x=>log+=x);server.stderr.on('data',x=>log+=x);
const errors=[];
const json=(body)=>({headers:{'Content-Type':'application/json'},data:body});
async function login(page,name,password=pass){
  await page.goto(base);await page.locator('#auth-login-form').waitFor();
  await page.locator('[name="username"]').fill(name);await page.locator('[name="password"]').fill(password);
  await page.locator('#auth-login-form [type="submit"]').click();await page.locator('.metric-card').first().waitFor();
}
try {
  let ready=false;for(let i=0;i<100;i++){try{ready=(await fetch(base+'/api/health')).ok;}catch{}if(ready)break;if(server.exitCode!==null)throw new Error(log);await delay(200);}
  assert.ok(ready,log);
  browser=await chromium.launch({headless:true,executablePath:process.env.BROWSER_EXECUTABLE});
  const adminContext=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
  const admin=await adminContext.newPage();admin.on('pageerror',e=>errors.push(String(e)));
  await admin.goto(base);await admin.locator('#auth-login-form').waitFor();
  await admin.screenshot({path:join(output,'01-setup-desktop.png'),fullPage:true});
  for(const width of [390,768,1440]){await admin.setViewportSize({width,height:1000});assert.ok(await admin.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));}
  await admin.setViewportSize({width:390,height:844});await admin.screenshot({path:join(output,'02-setup-mobile.png'),fullPage:true});await admin.setViewportSize({width:1440,height:1000});
  await admin.locator('[name="display_name"]').fill('Quản trị Dấu Vết');await admin.locator('[name="username"]').fill('qa_admin');
  await admin.locator('[name="password"]').fill(pass);await admin.locator('[name="confirm_password"]').fill(pass);
  await admin.locator('#auth-login-form [type="submit"]').click();await admin.locator('.metric-card').first().waitFor();
  const setupStatus=await (await adminContext.request.get(base+'/api/auth/status')).json();
  for(const role of ['admin','user']){
    const created=await adminContext.request.post(base+'/api/admin/users',{headers:{'X-CSRF-Token':setupStatus.csrf_token},data:{username:role+'_demo',display_name:role+' demo',role,password:pass}});
    assert.equal(created.status(),201);
  }
  for(const role of ['admin','user']){
    const quickContext=await browser.newContext({viewport:{width:role==='admin'?1440:390,height:900}});
    const quickPage=await quickContext.newPage();quickPage.on('pageerror',error=>errors.push(String(error)));
    await quickPage.goto(base);const menu=quickPage.locator('.auth-quick-login');await menu.waitFor();
    assert.equal(await menu.getAttribute('open'),null);await menu.locator('summary').click();
    assert.ok(await quickPage.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    await quickPage.locator(`[data-action="account-demo-login"][data-role="${role}"]`).click();
    await quickPage.locator('.metric-card').first().waitFor();
    const quickStatus=await (await quickContext.request.get(base+'/api/auth/status')).json();
    assert.equal(quickStatus.user.username,role+'_demo');assert.equal(quickStatus.user.role,role);
    assert.equal(await quickPage.locator('#admin-nav').isVisible(),role==='admin');
    if(role==='user')await quickPage.locator('[data-action="menu"]').click();
    await quickPage.locator('[data-action="account-logout"]').click();await quickPage.locator('#auth-login-form').waitFor();
    await quickContext.close();
  }
  await admin.goto(base+'/#/admin/users');await admin.locator('#account-create-group > summary').click();await admin.locator('#account-create-form').waitFor();
  for(const name of ['qa_alice','qa_bob']){
    await admin.locator('#account-create-form [name="username"]').fill(name);
    await admin.locator('#account-create-form [name="display_name"]').fill(name==='qa_alice'?'Nguyễn An':'Trần Bình');
    await admin.locator('#account-create-form [name="password"]').fill(pass);
    await admin.locator('#account-create-form [type="submit"]').click();await admin.getByText(name,{exact:true}).waitFor();
  }
  await admin.screenshot({path:join(output,'03-admin-users.png'),fullPage:true});
  await admin.goto(base+'/#/library');await admin.locator('[data-action="new-collection"]').click();
  await admin.locator('#collection-name').fill('Tài liệu dùng chung');await admin.locator('#collection-shared').check();
  await admin.locator('[data-action="save-collection"]').click();await admin.waitForFunction(()=>!document.querySelector('.dialog'));
  const adminStatus=(await (await adminContext.request.get(base+'/api/auth/status')).json());
  const adminHeaders={'X-CSRF-Token':adminStatus.csrf_token};
  const shared=(await (await adminContext.request.get(base+'/api/collections')).json()).items[0];assert.equal(shared.is_shared,true);
  const sharedUpload=await adminContext.request.post(base+'/api/documents',{headers:adminHeaders,multipart:{collection_id:shared.id,files:{name:'shared.txt',mimeType:'text/plain',buffer:Buffer.from('alpha beta gamma delta epsilon zeta')}}});assert.equal(sharedUpload.status(),201);
  const sharedDoc=(await sharedUpload.json()).added[0];
  assert.equal(sharedDoc.publication_status,'approved');
  assert.equal(sharedDoc.published_collection_id,shared.id);
  const aliceContext=await browser.newContext({viewport:{width:1440,height:1000}});const alice=await aliceContext.newPage();alice.on('pageerror',e=>errors.push(String(e)));
  await alice.goto(base);await alice.locator('#auth-login-form').waitFor();
  await alice.locator('[name="username"]').fill('qa_alice');await alice.locator('[name="password"]').fill('incorrect-password');await alice.locator('[type="submit"]').click();
  await alice.locator('.account-error').filter({hasText:'không đúng'}).waitFor();
  await alice.locator('[name="password"]').fill(pass);await alice.locator('#auth-login-form [type="submit"]').click();await alice.locator('.metric-card').first().waitFor();
  assert.equal(await alice.locator('#admin-nav').isVisible(),false);
  await alice.goto(base+'/#/library');await alice.locator('.data-table').waitFor();
  assert.ok(await alice.locator(`[data-action="edit-document"][data-id="${sharedDoc.id}"]`).isDisabled());
  assert.ok(await alice.locator(`[data-action="delete-document"][data-id="${sharedDoc.id}"]`).isDisabled());
  await alice.locator('[data-action="new-collection"]').click();assert.equal(await alice.locator('#collection-shared').count(),0);
  await alice.locator('#collection-name').fill('Kho riêng của An');await alice.locator('[data-action="save-collection"]').click();await alice.waitForFunction(()=>!document.querySelector('.dialog'));
  await alice.locator('[data-action="open-upload"]').first().click();
  await alice.locator('#library-file-input').setInputFiles({name:'alice-private.txt',mimeType:'text/plain',buffer:Buffer.from('private document owned only by alice')});
  await alice.locator('#upload-next').click();
  const aliceGroups=(await (await aliceContext.request.get(base+'/api/collections')).json()).items;
  const own=aliceGroups.find(c=>c.name==='Kho riêng của An');
  assert.equal(await alice.locator(`#upload-collection option[value="${shared.id}"]`).count(),0);
  await alice.locator('#upload-collection').selectOption(own.id);await alice.locator('#save-upload').click();await alice.waitForFunction(()=>!document.querySelector('.dialog'));
  await alice.goto(base+'/#/check');await alice.locator('#check-file-input').setInputFiles({name:'target.txt',mimeType:'text/plain',buffer:Buffer.from('alpha beta gamma delta epsilon zeta')});
  await alice.locator('#source-collection').selectOption(shared.id);await alice.locator('#match-range').fill('4');await alice.locator('#start-check').click();
  await alice.locator('.result-score strong').waitFor();assert.equal(await alice.locator('.result-score strong').textContent(),'100,0%');
  const checkId=await alice.evaluate(()=>location.hash.split('/').at(-1));
  const aliceDocs=(await (await aliceContext.request.get(base+'/api/documents')).json()).items;
  const privateDoc=aliceDocs.find(d=>d.filename==='alice-private.txt');
  const bobContext=await browser.newContext();const bob=await bobContext.newPage();await login(bob,'qa_bob');
  assert.equal((await (await bobContext.request.get(base+'/api/documents')).json()).total,1);
  assert.equal((await (await bobContext.request.get(base+'/api/checks')).json()).total,0);
  assert.equal((await bobContext.request.get(base+'/api/documents/'+privateDoc.id)).status(),404);
  assert.equal((await bobContext.request.get(base+'/api/checks/'+checkId+'/report.pdf')).status(),404);
  const secondary=await browser.newContext();const secondLogin=await secondary.request.post(base+'/api/auth/login',json({username:'qa_alice',password:pass}));assert.equal(secondLogin.status(),200);
  await alice.goto(base+'/#/account');await alice.locator('#account-password-form').waitFor();await alice.screenshot({path:join(output,'04-user-account.png'),fullPage:true});
  await alice.locator('[name="current_password"]').fill(pass);await alice.locator('[name="new_password"]').fill(newPass);await alice.locator('[name="confirm_password"]').fill(newPass);
  await alice.locator('#account-password-form [type="submit"]').click();await alice.getByText('Đã đổi mật khẩu. Các phiên khác đã được thu hồi.',{exact:true}).waitFor();
  assert.equal((await secondary.request.get(base+'/api/documents')).status(),401);
  await alice.locator('[data-action="account-logout"]').click();await alice.locator('#auth-login-form').waitFor();
  await alice.setViewportSize({width:390,height:844});await alice.screenshot({path:join(output,'05-login-mobile.png'),fullPage:true});assert.ok(await alice.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await login(alice,'qa_alice',newPass);
  await alice.goto(base+'/#/library');await alice.locator('.data-table').waitFor();await alice.screenshot({path:join(output,'06-private-library-mobile.png'),fullPage:true});
  await admin.goto(base+'/#/admin/users');await admin.getByText('qa_alice',{exact:true}).waitFor();
  await admin.locator('tr',{hasText:'qa_alice'}).getByRole('button',{name:'Cập nhật'}).click();await admin.locator('[name="is_active"]').uncheck();await admin.locator('#account-admin-form [type="submit"]').click();await admin.waitForFunction(()=>!document.querySelector('.dialog'));
  await alice.goto(base+'/#/');await alice.locator('#auth-login-form').waitFor();
  bob.on('pageerror',error=>errors.push(String(error)));
  for(const [actor,role] of [[admin,'admin'],[bob,'user']]){
    for(const width of [1440,390]){
      await actor.setViewportSize({width,height:900});
      for(const [path,selector] of [['/method','.method-group'],['/evaluation','#quality-dataset-group'],['/notifications','.notice-tabs'],['/history','#history-search'],['/account','#account-password-form'],['/check','#check-advanced'],['/library','#library-collections']]){
        await actor.goto(base+'/#'+path);await actor.locator(selector).first().waitFor();
        assert.ok(await actor.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),role+' overflow '+path+' '+width);
        if(path==='/method'){
          assert.equal(await actor.locator('.method-group').count(),4);
          if(width===390)await actor.waitForFunction(()=>document.querySelector('#sidebar').getBoundingClientRect().right<=0);
          await actor.screenshot({path:join(output,`07-${role}-methods-${width}.png`),fullPage:true});
        }
      }
    }
    assert.equal(await actor.locator('#admin-nav-group').isHidden(),role==='user');
  }
  await bob.goto(base+'/#/%');
  await bob.getByText('Trang không tồn tại',{exact:true}).waitFor();
  await bob.locator('#app').getByRole('link',{name:'Về tổng quan'}).click();
  await bob.locator('.metric-card').first().waitFor();
  assert.deepEqual(errors,[]);
  console.log('PASS setup/login, quick Admin/User login, admin account UI, shared read-only library, private collections, ownership, password change/session revocation, logout, account lock, malformed-route recovery and responsive screens');
} finally {
  if(browser)await browser.close();server.kill();await new Promise(r=>server.exitCode===null?server.once('exit',r):r());
  assert.ok(resolve(temporary).startsWith(resolve(tmpdir())+sep)&&basename(temporary).startsWith('dauvet-auth-browser-'));
  await rm(temporary,{recursive:true,force:true,maxRetries:5,retryDelay:200});
}
