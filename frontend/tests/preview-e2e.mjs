import assert from 'node:assert/strict';
import {spawn,execFileSync} from 'node:child_process';
import {mkdtemp,mkdir,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve,sep,basename} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createServer} from 'node:net';
import {setTimeout as delay} from 'node:timers/promises';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const root=fileURLToPath(new URL('../../',import.meta.url));
const temporary=await mkdtemp(join(tmpdir(),'dauvet-preview-browser-'));
const output=process.env.E2E_OUTPUT_DIR || temporary;await mkdir(output,{recursive:true});
const finder=createServer();await new Promise(r=>finder.listen(0,'127.0.0.1',r));const port=finder.address().port;await new Promise(r=>finder.close(r));
const base=`http://127.0.0.1:${port}`,python=process.env.DAUVET_PYTHON || join(root,'.venv','Scripts','python.exe');
execFileSync(python,['-c',`from pathlib import Path
import sys,pymupdf
from docx import Document
from PIL import Image
p=Path(sys.argv[1])
Image.new('RGB',(600,300),'#c79375').save(p/'cv.png')
word=Document();word.add_heading('CV ung tuyen',0);word.add_paragraph('Python Flask va JavaScript');word.save(p/'cv.docx')
with pymupdf.open() as pdf:
    for i in range(2): pdf.new_page().insert_text((50,70),f'CV frontend developer - page {i+1}',fontsize=20)
    pdf.save(p/'cv.pdf')`,temporary],{cwd:root,windowsHide:true});
const server=spawn(python,['backend/run.py'],{cwd:root,windowsHide:true,env:{...process.env,PORT:String(port),DATABASE_URL:'sqlite:///'+join(temporary,'preview.sqlite').replaceAll('\\','/')},stdio:['ignore','pipe','pipe']});
let log='',browser;server.stdout.on('data',x=>log+=x);server.stderr.on('data',x=>log+=x);
try{
  let ready=false;for(let i=0;i<100;i++){try{ready=(await fetch(base+'/api/health')).ok;}catch{}if(ready)break;if(server.exitCode!==null)throw new Error(log);await delay(200);}assert.ok(ready,log);
  browser=await chromium.launch({headless:true,executablePath:process.env.BROWSER_EXECUTABLE});
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
  assert.equal((await context.request.post(base+'/api/auth/setup',{data:{username:'preview_admin',display_name:'Quan tri',password:'Preview-test-password-2026'}})).status(),200);
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(String(e)));
  await page.goto(base+'/#/check');await page.locator('#check-file-input').waitFor();
  const text='<script>window.previewUnsafe=true</script>\nCV tiếng Việt: Python và JavaScript';
  await page.locator('#check-file-input').setInputFiles({name:'cv.txt',mimeType:'text/plain',buffer:Buffer.from(text)});
  await page.locator('.check-preview-text').waitFor();assert.equal(await page.locator('.check-preview-text').textContent(),text);
  assert.equal(await page.evaluate(()=>window.previewUnsafe),undefined);
  const picker=page.waitForEvent('filechooser');await page.getByRole('button',{name:'Thay tệp',exact:true}).click();await (await picker).setFiles(join(temporary,'cv.docx'));
  await page.locator('.check-preview-text').getByText('CV ung tuyen',{exact:false}).waitFor();
  await page.locator('#check-file-input').setInputFiles(join(temporary,'cv.pdf'));
  await page.waitForFunction(()=>document.querySelector('.check-preview-page img')?.naturalWidth>0);
  assert.equal(await page.locator('.check-preview-page').count(),2);
  await page.screenshot({path:join(output,'01-pdf-check-preview.png'),fullPage:true});
  await page.setViewportSize({width:390,height:844});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  assert.ok(await page.locator('.check-preview-scroll').evaluate(el=>el.scrollHeight>el.clientHeight));
  await page.screenshot({path:join(output,'02-mobile-check-preview.png'),fullPage:true});
  await page.locator('#check-file-input').setInputFiles(join(temporary,'cv.png'));
  await page.waitForFunction(()=>document.querySelector('.check-preview-page img')?.naturalWidth===600);
  await page.locator('#check-file-input').setInputFiles({name:'bad.pdf',mimeType:'application/pdf',buffer:Buffer.from('broken pdf')});
  await page.locator('#check-preview-content [role="alert"]').waitFor();
  await page.route('**/api/check-preview',async route=>{
    if(route.request().postDataBuffer()?.includes(Buffer.from('slow.txt'))){
      await delay(700);await route.fulfill({json:{text:'STALE PREVIEW',images:[],note:''}}).catch(()=>{});
    }else await route.continue();
  });
  await page.locator('#check-file-input').setInputFiles({name:'slow.txt',mimeType:'text/plain',buffer:Buffer.from('old text')});
  await page.locator('#check-file-input').setInputFiles({name:'new.txt',mimeType:'text/plain',buffer:Buffer.from('newest preview text')});
  await page.locator('.check-preview-text').waitFor();await delay(800);
  assert.equal(await page.locator('.check-preview-text').textContent(),'newest preview text');
  await page.evaluate(()=>{const data=new DataTransfer();data.items.add(new File(['drag and drop preview works'], 'drop.txt',{type:'text/plain'}));document.querySelector('#check-drop').dispatchEvent(new DragEvent('drop',{bubbles:true,dataTransfer:data}));});
  await page.waitForFunction(()=>document.querySelector('.check-preview-text')?.textContent==='drag and drop preview works');
  await page.goto(base+'/#/');await page.locator('.metric-card').first().waitFor();await page.goto(base+'/#/check');
  await page.locator('.check-preview-text').waitFor();assert.equal(await page.locator('.check-preview-text').textContent(),'drag and drop preview works');
  assert.equal((await (await context.request.get(base+'/api/documents')).json()).total,0);
  assert.equal((await (await context.request.get(base+'/api/checks')).json()).total,0);
  await page.setViewportSize({width:1440,height:1000});
  const status=await (await context.request.get(base+'/api/auth/status')).json();
  const headers={'X-CSRF-Token':status.csrf_token};
  const collection=await (await context.request.post(base+'/api/collections',{headers,data:{name:'Recheck sources'}})).json();
  const upload=await context.request.post(base+'/api/documents',{headers,multipart:{collection_id:collection.id,files:{name:'source.txt',mimeType:'text/plain',buffer:Buffer.from('drag and drop preview works')}}});
  assert.equal(upload.status(),201);
  await page.locator('#check-file-input').setInputFiles({name:'rounds.txt',mimeType:'text/plain',buffer:Buffer.from('drag and drop preview works alpha beta gamma delta epsilon')});
  await page.locator('#match-range').fill('4');
  await page.locator('#start-check').click();await page.locator('.result-score strong').waitFor();
  const firstId=new URL(page.url()).hash.split('/').at(-1);
  assert.match(await page.locator('.result-score strong').textContent(),/50/);
  await page.locator('#marked-document .reader-paragraph-content').first().scrollIntoViewIfNeeded();
  const selectedBox=await page.evaluate(()=>{
    const root=document.querySelector('#marked-document .reader-paragraph-content');
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);const first=walker.nextNode();
    const range=document.createRange();range.setStart(first,0);range.setEnd(first,8);
    const rect=range.getBoundingClientRect();return {left:rect.left,right:rect.right,y:(rect.top+rect.bottom)/2};
  });
  await page.mouse.move(selectedBox.left+1,selectedBox.y);await page.mouse.down();
  await page.mouse.move(selectedBox.right-1,selectedBox.y,{steps:12});await page.mouse.up();
  await page.locator('#selection-toolbar').waitFor();
  await page.screenshot({path:join(output,'selection-toolbar-desktop.png'),fullPage:false});
  assert.ok(await page.locator('#selection-toolbar').getByRole('button',{name:'Thêm',exact:true}).isDisabled());
  await page.locator('#selection-toolbar').getByRole('button',{name:'Loại bỏ',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('#adjusted-score')?.textContent?.includes('37,5'));
  // Restore one word from inside the excluded area, keeping the other word excluded.
  await page.locator('#marked-document .excluded-text').first().scrollIntoViewIfNeeded();
  await page.evaluate(()=>{
    const root=document.querySelector('#marked-document .excluded-text');
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);let node;
    while((node=walker.nextNode()))if(node.textContent.includes('and')){
      const start=node.textContent.indexOf('and'),range=document.createRange();range.setStart(node,start);range.setEnd(node,start+3);
      const selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);break;
    }
  });
  await page.locator('#selection-toolbar').getByRole('button',{name:'Thêm',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('#adjusted-score')?.textContent?.includes('44,44'));
  await page.evaluate(()=>{
    const root=document.querySelector('#marked-document .reader-paragraph-content');
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);let node;
    while((node=walker.nextNode()))if(node.textContent.includes('and')){
      const start=node.textContent.indexOf('and'),range=document.createRange();range.setStart(node,start);range.setEnd(node,start+3);
      const selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);break;
    }
  });
  await page.locator('#selection-toolbar').getByRole('button',{name:'Loại bỏ',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('#adjusted-score')?.textContent?.includes('37,5'));
  await page.reload();await page.getByRole('button',{name:'Kiểm tra lại',exact:true}).waitFor();
  const downloads=[];page.on('request',request=>{if(request.url().endsWith('/file'))downloads.push(request.url());});
  await page.getByRole('button',{name:'Kiểm tra lại',exact:true}).click();
  await page.getByText('Đã kiểm tra lại lần 1',{exact:true}).waitFor();
  assert.ok(page.url().endsWith('/result/'+firstId));
  assert.match(await page.locator('#match-picker').textContent(),/3 từ còn trùng/);
  await page.waitForFunction(()=>[...document.querySelectorAll('#match-detail .excluded-text')].map(node=>node.textContent).join(' ').includes('drag and'));
  assert.equal(await page.locator('#match-detail .excluded-text .source-highlight').count(),0);
  assert.equal(await page.locator('#match-detail .source-highlight').allTextContents().then(parts=>parts.join('')),' drop preview works');
  assert.equal((await (await context.request.get(base+'/api/checks')).json()).total,1);
  assert.equal(downloads.length,0,'Recheck must not download the file or return to the upload form');
  await page.reload();await page.getByText('Đã kiểm tra lại lần 1',{exact:true}).waitFor();
  assert.match(await page.locator('#adjusted-score').textContent(),/37,5/);
  await page.getByRole('button',{name:'Xem các đoạn gốc',exact:true}).click();
  assert.match(await page.locator('#match-picker').textContent(),/5 từ/);
  await page.waitForFunction(()=>document.querySelector('#match-detail .source-highlight')?.textContent==='drag and drop preview works');
  await page.getByRole('button',{name:'Xem phần còn lại',exact:true}).click();
  await page.getByRole('button',{name:'Kiểm tra lại',exact:true}).click();
  await page.getByText('Đã kiểm tra lại lần 2',{exact:true}).waitFor();
  await page.locator('.selected-review-form > summary').click();
  await page.getByRole('button',{name:'Loại trừ cả đoạn này',exact:true}).click();
  await page.getByRole('button',{name:'Kiểm tra lại',exact:true}).click();
  await page.getByText('Đã kiểm tra lại lần 3',{exact:true}).waitFor();
  assert.ok(await page.locator('#match-picker').isDisabled());
  assert.match(await page.locator('#match-detail').textContent(),/Không còn đoạn trùng/);
  await page.setViewportSize({width:390,height:900});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.screenshot({path:join(output,'recheck-current-round-mobile.png'),fullPage:true});
  await page.locator('#marked-document .reader-paragraph-content').first().scrollIntoViewIfNeeded();
  await page.evaluate(()=>{
    const root=document.querySelector('#marked-document .reader-paragraph-content'),walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT),node=walker.nextNode();
    const range=document.createRange();range.setStart(node,0);range.setEnd(node,4);
    const selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);
  });
  await page.locator('#selection-toolbar').waitFor();
  const toolbarBox=await page.locator('#selection-toolbar').boundingBox();
  assert.ok(toolbarBox.x>=0&&toolbarBox.x+toolbarBox.width<=390&&toolbarBox.y>=0&&toolbarBox.y+toolbarBox.height<=900);
  await page.screenshot({path:join(output,'selection-toolbar-mobile.png'),fullPage:false});
  await page.locator('#selection-toolbar').getByRole('button',{name:'Thêm',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('#adjusted-score')?.textContent?.includes('16,67'));
  assert.ok(!(await page.locator('#match-picker').isDisabled()),'Restoring a selected word must make the match available again');
  await page.getByRole('button',{name:'Kiểm tra mới',exact:true}).click();
  await page.waitForURL('**/#/check');await page.locator('#check-file-input').waitFor();
  assert.equal(await page.locator('#check-file-input').evaluate(input=>input.files.length),0);
  assert.ok(await page.locator('#start-check').isDisabled());
  await page.locator('#check-file-input').setInputFiles({name:'another.txt',mimeType:'text/plain',buffer:Buffer.from('another document alpha beta gamma delta')});
  await page.locator('#match-range').fill('4');await page.locator('#start-check').click();await page.locator('.result-score strong').waitFor();
  const secondId=new URL(page.url()).hash.split('/').at(-1);assert.notEqual(secondId,firstId);
  assert.equal((await (await context.request.get(base+'/api/checks')).json()).total,2);
  assert.equal((await context.request.get(base+'/api/checks/'+firstId)).status(),200);
  assert.deepEqual(errors,[]);
  console.log('PASS previews, drag-drop, stale responses, current-result recheck after reload, retained exclusions, remaining-match counts, original-view toggle, repeated rounds, fully excluded matches, blank new-check form and independent history results');
}finally{
  if(browser)await browser.close();server.kill();await new Promise(r=>server.exitCode===null?server.once('exit',r):r());
  assert.ok(resolve(temporary).startsWith(resolve(tmpdir())+sep)&&basename(temporary).startsWith('dauvet-preview-browser-'));
  await rm(temporary,{recursive:true,force:true,maxRetries:5,retryDelay:200});
}
