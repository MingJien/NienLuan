import assert from 'node:assert/strict';
import {execFileSync, spawn} from 'node:child_process';
import {mkdtemp, mkdir, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {basename, join, resolve, sep} from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';
import {createServer} from 'node:net';
import {fileURLToPath} from 'node:url';

const {chromium} = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const root = fileURLToPath(new URL('../../', import.meta.url));
const temporary = await mkdtemp(join(tmpdir(), 'dauvet-browser-'));
const output = process.env.E2E_OUTPUT_DIR || temporary;
await mkdir(output, {recursive: true});
const portFinder = createServer();
await new Promise(resolve => portFinder.listen(0, '127.0.0.1', resolve));
const port = portFinder.address().port;
await new Promise(resolve => portFinder.close(resolve));
const base = `http://127.0.0.1:${port}`;
let apiCookie = '', apiCSRF = '';
const nativeFetch = globalThis.fetch;
globalThis.fetch = async (url, options = {}) => {
  const headers = new Headers(options.headers || {});
  if (String(url).startsWith(base + '/api/') && apiCookie) {
    headers.set('Cookie', apiCookie);
    if (apiCSRF) headers.set('X-CSRF-Token', apiCSRF);
  }
  return nativeFetch(url, {...options, headers});
};
const python = process.env.DAUVET_PYTHON || join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const server = spawn(python, ['backend/tests/browser_server.py'], {
  cwd: root, env: {...process.env, PORT: String(port), E2E_INTERNET:'1', DATABASE_URL: 'sqlite:///' + join(temporary, 'browser.sqlite').replaceAll('\\', '/')},
  windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'],
});
let log = '';
server.stdout.on('data', chunk => {log += chunk;});
server.stderr.on('data', chunk => {log += chunk;});
let browser;
async function openAdvanced(page){
  const group=page.locator('#check-advanced');await group.waitFor();
  if(!await group.evaluate(node=>node.open))await group.locator(':scope > summary').click();
}
try {
  let ready = false;
  for (let attempt = 0; attempt < 100; attempt++) {
    try {ready = (await fetch(base + '/api/health')).ok;} catch {}
    if (ready) break;
    if (server.exitCode !== null) throw new Error(log);
    await delay(200);
  }
  assert.ok(ready, 'Server did not become ready: ' + log);
  browser = await chromium.launch({headless: true, executablePath: process.env.BROWSER_EXECUTABLE});
  const context = await browser.newContext({viewport: {width: 1440, height: 1000}, acceptDownloads: true, reducedMotion: 'reduce'});
  const setup = await fetch(base + '/api/auth/setup', {method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({username:'e2e_admin',display_name:'Quản trị kiểm thử',password:'E2E-only-password-2026'})});
  assert.equal(setup.status,200);
  apiCSRF = (await setup.json()).csrf_token;
  apiCookie = setup.headers.get('set-cookie').split(';')[0];
  await context.addCookies([{name:'dauvet_session',value:apiCookie.split('=')[1],domain:'127.0.0.1',path:'/api',httpOnly:true,sameSite:'Strict'}]);
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(String(error)));
  // The application must also work offline after the local server is started.
  await page.route('https://fonts.googleapis.com/**', route => route.abort());
  await page.route('https://fonts.gstatic.com/**', route => route.abort());
  for (const width of [390, 768, 1024, 1440]) {
    await page.setViewportSize({width, height: 1000});
    await page.goto(base + '/#/');
    await page.locator('.metric-card').nth(3).waitFor();
    const cards = await page.locator('.metric-card').evaluateAll(elements => elements.map(element => ({
      row: Math.round(element.getBoundingClientRect().top),
      valueTop: element.querySelector('.metric-value').getBoundingClientRect().top,
      footerTop: element.querySelector('.metric-bottom').getBoundingClientRect().top,
    })));
    for (const card of cards) {
      const sameRow = cards.filter(item => item.row === card.row);
      assert.ok(sameRow.every(item => Math.abs(item.valueTop - card.valueTop) <= 1), `Metric values misaligned at ${width}px`);
      assert.ok(sameRow.every(item => Math.abs(item.footerTop - card.footerTop) <= 1), `Metric descriptions misaligned at ${width}px`);
    }
    await page.goto(base + '/#/check');
    await page.locator('#check-drop-copy .upload-glyph').waitFor();
    const centered = await page.locator('#check-drop').evaluate(element => {
      const zone = element.getBoundingClientRect();
      const glyph = element.querySelector('.upload-glyph').getBoundingClientRect();
      return Math.abs((zone.left + zone.right) / 2 - (glyph.left + glyph.right) / 2) <= 1;
    });
    assert.ok(centered, `Upload icon misaligned at ${width}px`);
  }
  await page.locator('#check-drop').screenshot({path: join(output, 'upload-centered.png')});
  await page.goto(base + '/#/');
  await page.locator('.metric-card').nth(3).waitFor();
  await page.locator('.metric-grid').screenshot({path: join(output, 'metrics-aligned.png')});
  await page.goto(base + '/#/library');
  await page.locator('[data-action="open-upload"]').first().click();
  const passage = 'người học đang nghiên cứu về văn bản tiếng Việt';
  await page.locator('#library-file-input').setInputFiles([
    {name: 'nguon-a.txt', mimeType: 'text/plain', buffer: Buffer.from('📚 ' + 'paragraphe sans correspondance.\n'.repeat(120) + passage + ' séparation. ' + passage + ' annexe unique finale')},
    {name: 'nguon-b.txt', mimeType: 'text/plain', buffer: Buffer.from(passage)},
  ]);
  await page.locator('#upload-next').click();
  assert.ok(await page.locator('#save-upload').isDisabled());
  await page.locator('#inline-collection-name').fill('Kho kiểm thử');
  await page.locator('[data-action="create-inline-collection"]').click();
  await page.waitForFunction(() => document.querySelector('#upload-collection')?.value);
  const groupId = await page.locator('#upload-collection').inputValue();
  await page.locator('#save-upload').click();
  await page.locator('.data-table tbody tr').nth(1).waitFor();
  await page.locator('[data-action="view-document"]').first().click();
  await page.locator('.document-preview').waitFor();
  assert.ok((await page.locator('.document-preview').textContent()).length > 10);
  await page.locator('.dialog [data-action="close-modal"]').first().click();
  await page.goto(base + '/#/check');
  await page.locator('#check-file-input').setInputFiles({
    name: 'kiem-tra.txt', mimeType: 'text/plain',
    buffer: Buffer.from('😀 ' + (passage + ' annexe unique finale').normalize('NFD')),
  });
  await page.locator('#match-range').focus();
  await page.locator('#match-range').press('Home');
  await page.locator('#start-check').click();
  await page.locator('#match-picker').waitFor();
  assert.match(await page.locator('.result-score strong').textContent(), /100/);
  assert.equal((await page.locator('#marked-document').evaluate(el=>[...el.querySelectorAll('.reader-paragraph-content')].map(p=>{const c=p.cloneNode(true);c.querySelectorAll('.inline-citation').forEach(n=>n.remove());return c.textContent;}).join(''))).normalize('NFC'), '😀 ' + passage + ' annexe unique finale');
  assert.equal(await page.locator('#match-picker option').count(), 3);
  await page.locator('.result-source', {hasText: 'nguon-a.txt'}).click();
  assert.equal(await page.locator('#match-picker option').count(), 2);
  await page.locator('#match-picker').selectOption({index: 1});
  await page.locator('#match-detail .source-highlight').first().waitFor();
  assert.equal(await page.locator('#match-detail .source-highlight').evaluate(el=>getComputedStyle(el).color),'rgb(153, 27, 27)');
  await page.locator('#match-detail .source-highlight').click();
  await page.locator('#match-detail').evaluate(el=>{el.scrollTop=0;});
  await page.locator('#marked-document mark.focused').first().click();
  await page.waitForFunction(()=>document.querySelector('#match-detail').scrollTop>0);
  assert.equal((await page.locator('#match-detail em').textContent()).normalize('NFC'), passage);
  assert.equal((await page.locator('#marked-document mark.focused').first().textContent()).normalize('NFC'), passage);
  const sourceVisible = await page.locator('#match-detail').evaluate(element => {
    const marker = element.querySelector('.source-highlight').getBoundingClientRect();
    const pane = element.getBoundingClientRect();
    return element.scrollTop > 0 && marker.top >= pane.top && marker.bottom <= pane.bottom;
  });
  assert.ok(sourceVisible, 'Full source did not scroll to the selected passage');
  await page.locator('[data-action="previous-match"]').click();
  assert.match(await page.locator('#match-detail em').textContent(), /annexe unique finale/);
  await page.locator('[data-action="all-matches"]').click();
  assert.equal(await page.locator('#match-picker option').count(), 3);
  await page.waitForFunction(() => !document.querySelector('.toast'));
  await page.screenshot({path: join(output, 'desktop.png'), fullPage: true});
  const checkPath = await page.evaluate(() => location.hash);
  const downloadEvent = page.waitForEvent('download');
  await page.locator('[data-action="download-report"]').first().click();
  const download = await downloadEvent;
  assert.equal(await download.failure(), null);
  await download.saveAs(join(output, 'report.pdf'));
  for (const start of [0, 12]) {
    const form = new FormData();
    form.append('collection_id',groupId);
    for (let index = start; index < Math.min(21, start + 12); index++) {
      form.append('files', new Blob(['unrelated source content item ' + index], {type:'text/plain'}), `extra-${index}.txt`);
    }
    assert.equal((await fetch(base + '/api/documents', {method:'POST', body:form})).status, 201);
  }
  await page.goto(base + '/#/check');
  await page.locator('input[name="source-mode"][value="selected"]').check();
  await page.locator('#source-search').fill('nguon-b');
  await page.waitForFunction(() => document.querySelectorAll('.source-picker-row').length === 1);
  await page.locator('.source-picker-row', {hasText: 'nguon-b.txt'}).locator('input').check();
  assert.ok(await page.locator('.source-picker-row input').isChecked());
  await page.locator('#source-search').fill('');
  await page.locator('.source-picker-row').nth(19).waitFor();
  await page.locator('[data-action="source-page"][data-page="2"]').click();
  await page.locator('.source-picker-row', {hasText:'nguon-b.txt'}).waitFor();
  assert.ok(await page.locator('.source-picker-row', {hasText:'nguon-b.txt'}).locator('input').isChecked());
  assert.match(await page.locator('#source-selection-summary').textContent(), /1 nguồn đã chọn/);
  await page.locator('#check-file-input').setInputFiles({
    name: 'kiem-tra-' + 'x'.repeat(160) + '.txt', mimeType: 'text/plain',
    buffer: Buffer.from('😀 ' + (passage + ' annexe unique finale').normalize('NFD')),
  });
  await page.locator('#check-form').screenshot({path: join(output, 'source-selection.png')});
  await page.locator('#start-check').click();
  await page.locator('#match-picker').waitFor();
  assert.match(await page.locator('.result-score strong').textContent(), /76,92/);
  assert.equal(await page.locator('#match-picker option').count(), 1);
  assert.match(await page.locator('.result-method').textContent(), /Nguồn được chọn riêng/);
  for (const width of [1440, 1024, 768, 390]) {
    await page.setViewportSize({width, height: 900});
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    const geometry = await page.locator('.comparison-panel').evaluateAll(elements => elements.map(element => {
      const box = element.getBoundingClientRect();
      const body = element.querySelector('.comparison-scroll').getBoundingClientRect();
      return {top: box.top, bottom: box.bottom, width: box.width, bodyTop: body.top, bodyHeight: body.height};
    }));
    assert.ok(Math.abs(geometry[0].width - geometry[1].width) <= 1, `Unequal pane widths at ${width}px`);
    assert.ok(Math.abs(geometry[0].bodyHeight - geometry[1].bodyHeight) <= 1, `Unequal pane heights at ${width}px`);
    if (width > 800) assert.ok(Math.abs(geometry[0].bodyTop - geometry[1].bodyTop) <= 1, `Unequal pane headers at ${width}px`);
    else assert.ok(geometry[1].top >= geometry[0].bottom, `Overlapping panes at ${width}px`);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `Overflow at ${width}px`);
  }
  await page.setViewportSize({width:1440,height:1000});
  await page.goto(base + '/#/check');
  await page.locator('input[name="source-mode"][value="all"]').check();
  await page.locator('#check-file-input').setInputFiles({name:'cancel.txt', mimeType:'text/plain', buffer:Buffer.from(passage)});
  const pendingResponse = page.waitForResponse(response => response.url().endsWith('/api/check-jobs') && response.request().method() === 'POST');
  await page.locator('#start-check').click();
  const pendingJob = await (await pendingResponse).json();
  await page.reload();
  await page.locator('[data-action="cancel-job"]').waitFor();
  assert.match(await page.locator('#source-selection-summary').textContent(), /23 nguồn đã chọn/);
  await page.locator('#job-progress').screenshot({path: join(output, 'progress.png')});
  await page.locator('[data-action="cancel-job"]').click();
  await page.waitForFunction(() => document.querySelector('.job-heading h2')?.textContent === 'Đã hủy kiểm tra');
  const cancelled = await (await fetch(base + '/api/check-jobs/' + pendingJob.id)).json();
  assert.equal(cancelled.status, 'cancelled');
  assert.equal((await (await fetch(base + '/api/checks')).json()).total, 2);
  await page.goto(base + '/#/history');
  await page.goto(base + '/' + checkPath);
  await page.locator('#match-picker').waitFor();
  assert.equal(await page.evaluate(() => location.hash), checkPath);
  await page.goto(base + '/#/library');
  page.on('dialog', dialog => dialog.accept());
  await page.locator('#document-search').fill('nguon-b.txt');
  await page.waitForFunction(() => document.querySelectorAll('.data-table tbody tr').length === 1);
  await page.locator('[data-action="delete-document"]').first().click();
  await page.waitForFunction(() => !document.querySelector('.data-table tbody tr'));
  await page.locator('#document-search').fill('nguon-a.txt');
  await page.waitForFunction(() => document.querySelectorAll('.data-table tbody tr').length === 1);
  await page.locator('[data-action="delete-document"]').first().click();
  await page.waitForFunction(() => !document.querySelector('.data-table tbody tr'));
  await page.goto(base + '/' + checkPath);
  await page.locator('#match-picker').waitFor();
  assert.match(await page.locator('#match-detail').textContent(), /Nguồn đã xóa/);
  await page.setViewportSize({width: 390, height: 844});
  await page.locator('[data-action="menu"]').click();
  assert.ok(await page.locator('#shell').evaluate(element => element.classList.contains('menu-open')));
  await page.locator('#mobile-scrim').click({position: {x: 350, y: 100}});
  assert.ok(await page.locator('#shell').evaluate(element => !element.classList.contains('menu-open')));
  await page.waitForFunction(() => !document.querySelector('.toast'));
  await page.screenshot({path: join(output, 'mobile.png'), fullPage: true});
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'Mobile layout overflows');
  // New catalog, OCR, and visual matching flows use only synthetic local documents.
  const mediaFolder=join(temporary,'media');
  execFileSync(python,['backend/tests/media_fixtures.py',mediaFolder],{cwd:root,windowsHide:true});
  await page.setViewportSize({width:1440,height:1000});
  await page.goto(base+'/#/library');
  await page.locator('[data-action="new-collection"]').click();
  await page.locator('#collection-name').fill('Kho OCR và hình ảnh');
  await page.locator('#collection-description').fill('Tài liệu scan tiếng Việt và hình minh họa');
  await page.locator('[data-action="save-collection"]').click();
  await page.waitForFunction(()=>!document.querySelector('.dialog'));
  const mediaGroup=(await (await fetch(base+'/api/collections')).json()).items.find(c=>c.name==='Kho OCR và hình ảnh');
  assert.ok(mediaGroup);
  await page.locator('[data-action="open-upload"]').first().click();
  await page.locator('#library-file-input').setInputFiles([join(mediaFolder,'words.png'),join(mediaFolder,'picture.png'),join(mediaFolder,'book.pdf')]);
  await page.locator('#upload-next').click();
  await page.locator('#upload-collection').selectOption(mediaGroup.id);
  await page.locator('.file-metadata').first().locator('summary').click();
  await page.locator('[data-file-meta="0"] [data-meta="author"]').fill('Phạm Minh Chiến');
  await page.locator('[data-file-meta="0"] [data-meta="tags"]').fill('OCR, niên luận');
  await page.locator('#save-upload').click();
  await page.waitForFunction(()=>!document.querySelector('.dialog'));
  const mediaDocs=(await (await fetch(base+'/api/documents?collection_id='+mediaGroup.id)).json()).items;
  assert.equal(mediaDocs.length,3);
  const words=mediaDocs.find(d=>d.filename==='words.png');
  const picture=mediaDocs.find(d=>d.filename==='picture.png');
  await page.locator(`[data-action="view-document"][data-id="${words.id}"]`).click();
  await page.locator('.media-gallery img').waitFor();
  assert.match(await page.locator('.document-preview').textContent(),/Kiểm tra trùng lặp/);
  await page.locator('.dialog [data-action="edit-document"]').click();
  await page.locator('[data-meta="author"]').fill('Phạm Văn Tú');
  await page.locator('[data-meta="publication_year"]').fill('2026');
  await page.locator('[data-action="save-document-meta"]').click();
  await page.waitForFunction(()=>!document.querySelector('.dialog'));
  assert.equal((await (await fetch(base+'/api/documents/'+words.id)).json()).author,'Phạm Văn Tú');
  for (const width of [390,768,1024,1440]) {
    await page.setViewportSize({width,height:1000});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`Catalog overflow at ${width}`);
  }
  await page.goto(base+'/#/check');
  await page.locator('#source-collection').selectOption(mediaGroup.id);
  assert.ok(await page.locator('[name="source-mode"][value="collection"]').isChecked());
  await page.locator('#check-file-input').setInputFiles(join(mediaFolder,'scan.pdf'));
  await page.locator('#start-check').click();
  await page.locator('.ocr-notice').waitFor();
  await page.locator('#match-detail .source-highlight').first().waitFor();
  assert.match(await page.locator('.result-method').textContent(),/Kho đã chọn/);
  assert.ok(await page.locator('.visual-pair img').count()>=2);
  await page.screenshot({path:join(output,'ocr-scan-result.png'),fullPage:true});
  await page.goto(base+'/#/check');
  await page.locator('#check-file-input').setInputFiles(join(mediaFolder,'resized.jpg'));
  await page.locator('#start-check').click();
  await page.locator('.visual-results').waitFor();
  // JPEG edges can occasionally be recognized as a short stray OCR token.
  // The visual result must remain available regardless of recognized word count.
  const imageCheckId=await page.evaluate(()=>location.hash.split('/').at(-1));
  const imageCheck=await (await fetch(base+'/api/checks/'+imageCheckId)).json();
  assert.ok(imageCheck.word_count<4);
  assert.equal(await page.locator('.result-score strong').textContent(),imageCheck.word_count ? '0,0%' : '—');
  assert.match(await page.locator('.visual-results .panel-head').textContent(),/1 \/ 1 ảnh/);
  const visualPath=await page.evaluate(()=>location.hash);
  const visualDownload=page.waitForEvent('download');
  await page.locator('[data-action="download-report"]').first().click();
  await (await visualDownload).saveAs(join(output,'visual-report.pdf'));
  await fetch(base+'/api/documents/'+picture.id,{method:'DELETE'});
  await page.goto(base+'/#/history');
  await page.goto(base+'/'+visualPath);
  await page.locator('.visual-pair img').last().waitFor();
  for (const width of [390,768,1024,1440]) {
    await page.setViewportSize({width,height:1000});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`Visual result overflow at ${width}`);
  }
  await page.screenshot({path:join(output,'visual-result.png'),fullPage:true});
  // Page citations, readable panes and opt-in internet via an isolated test provider.
  await page.goto(base+'/#/check');
  await page.locator('#check-file-input').setInputFiles({name:'page-citation.txt',mimeType:'text/plain',buffer:Buffer.from('this reference passage belongs to the seventh page of our source book')});
  await page.locator('#start-check').click();
  await page.locator('#match-reference').waitFor();
  assert.match(await page.locator('#match-reference').textContent(),/trang 7/);
  assert.match(await page.locator('.inline-citation').first().textContent(),/book.pdf, trang 7/);
  await page.locator('.inline-citation').first().click();
  await page.waitForFunction(()=>document.querySelector('#source-view-status')?.textContent.includes('trang 7'));
  await page.locator('#reader-context').check();
  await page.waitForFunction(()=>document.querySelectorAll('#match-detail .reader-page').length===1);
  assert.match(await page.locator('#match-detail .reader-page-heading').textContent(),/Trang 7/);
  await page.locator('#reader-format').selectOption('raw');
  await page.locator('#match-detail .reader-raw').waitFor();
  await page.locator('#reader-format').selectOption('formatted');
  const bookDownload=page.waitForEvent('download');
  await page.locator('[data-action="download-report"]').first().click();
  await (await bookDownload).saveAs(join(output,'citation-report.pdf'));
  for (const width of [390,768,1024,1440]) {
    await page.setViewportSize({width,height:1000});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`Citation layout overflow at ${width}`);
  }
  await page.screenshot({path:join(output,'citation-reader-desktop.png'),fullPage:true});
  await page.setViewportSize({width:390,height:900});
  await page.screenshot({path:join(output,'citation-reader-mobile.png'),fullPage:true});
  await page.setViewportSize({width:1440,height:1000});
  await page.goto(base+'/#/check');
  await openAdvanced(page);await page.locator('.check-warning-options summary').click();
  await page.locator('#warning-review').fill('10');await page.locator('#warning-high').fill('25');
  await page.locator('#internet-enabled').check();
  await page.locator('#check-file-input').setInputFiles({name:'web-check.txt',mimeType:'text/plain',buffer:Buffer.from('the uploaded text is compared with the public source discovered by our test provider')});
  await page.locator('#start-check').click();
  await page.locator('.internet-result').waitFor();
  await page.locator('#match-reference .reference-details > summary').click();
  await page.locator('#match-reference .reference-url').waitFor();
  assert.match(await page.locator('#match-reference').textContent(),/Web QA Source/);
  assert.equal(await page.locator('.warning-summary > strong').textContent(),'Cao');
  assert.match(await page.locator('.warning-summary').textContent(),/25%/);
  assert.equal(await page.locator('#match-detail .source-archive-note').count(),0);
  await page.locator('.internet-result > summary').click();
  assert.equal(await page.locator('.internet-result-body > ol > li').count(),1);
  await page.screenshot({path:join(output,'internet-result.png'),fullPage:true});
  // Exclusions, per-source review and a real quality evaluation run.
  const reviewDocs=[];
  for(const [name,text] of [['review-source-a.txt','alpha beta gamma delta epsilon zeta'],['review-source-b.txt','epsilon zeta eta theta']]){
    const form=new FormData();form.append('collection_id',groupId);form.append('file',new Blob([text]),name);
    const response=await fetch(base+'/api/documents',{method:'POST',body:form});
    assert.equal(response.status,201);reviewDocs.push((await response.json()).added[0]);
  }
  await page.goto(base+'/#/check');
  await openAdvanced(page);await page.locator('#internet-enabled').uncheck();
  await page.locator('[name="source-mode"][value="selected"]').check();
  await page.locator('[data-action="clear-sources"]').click();
  await page.locator('#source-collection').selectOption('');
  await page.locator('#source-search').fill('review-source');
  await page.locator('.source-picker-row',{hasText:'review-source-a.txt'}).waitFor();
  await page.locator('.source-picker-row',{hasText:'review-source-b.txt'}).waitFor();
  for(const row of await page.locator('.source-picker-row input').all())await row.check();
  await page.locator('#match-range').focus();await page.locator('#match-range').press('Home');
  const reviewText='😀 alpha beta gamma delta epsilon zeta eta theta iota kappa';
  await page.locator('#check-file-input').setInputFiles({name:'review-target.txt',mimeType:'text/plain',buffer:Buffer.from(reviewText)});
  await page.locator('#start-check').click();await page.locator('#adjusted-score').waitFor();
  const reviewPath=await page.evaluate(()=>location.hash);
  assert.match(await page.locator('.result-score strong').textContent(),/80/);
  await page.locator('.result-source',{hasText:'review-source-a.txt'}).click();
  await page.locator('.selected-review-form > summary').click();
  await page.locator('#match-review-status').selectOption('valid_citation');
  const note='Đã dẫn nguồn hợp lệ. <script>không được thực thi</script>';
  await page.locator('#match-review-comment').fill(note);
  await page.locator('[data-action="review-save-match"]').click();
  await page.waitForFunction(()=>document.querySelector('#remaining-score')?.textContent==='40,0%');
  await page.locator('[data-action="all-matches"]').click();
  assert.equal(await page.locator('#review-filter').count(),0);
  assert.equal(await page.locator('#match-picker option').count(),2);
  await page.locator('.result-source',{hasText:'review-source-b.txt'}).click();
  await page.locator('#match-review-status').selectOption('needs_changes');
  await page.locator('#match-review-comment').fill('Cần bổ sung nguồn cho đoạn chồng lấn');
  await page.locator('[data-action="review-save-match"]').click();
  await page.locator('[data-action="all-matches"]').click();
  await page.waitForFunction(()=>document.querySelector('#match-picker')?.options.length===2);
  // Select by canonical code-point offsets; inline citation text is excluded.
  await page.locator('#marked-document .reader-paragraph-content').first().scrollIntoViewIfNeeded();
  await page.locator('#marked-document').evaluate((root,{start,end})=>{
    const paragraph=root.querySelector('.reader-paragraph-content');
    const walker=document.createTreeWalker(paragraph,NodeFilter.SHOW_TEXT,{acceptNode:node=>node.parentElement.closest('.inline-citation') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT});
    let cursor=0,node,startPoint,endPoint;
    while((node=walker.nextNode())){
      const units=Array.from(node.textContent),length=units.length;
      if(!startPoint && start>=cursor && start<=cursor+length)startPoint=[node,units.slice(0,start-cursor).join('').length];
      if(!endPoint && end>=cursor && end<=cursor+length)endPoint=[node,units.slice(0,end-cursor).join('').length];
      cursor+=length;
    }
    const range=document.createRange();range.setStart(...startPoint);range.setEnd(...endPoint);
    const selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);
  },{start:13,end:37});
  await page.locator('[data-action="review-exclude-selection"]').click();
  assert.equal(await page.locator('#exclusion-reason').count(),0);
  await page.waitForFunction(()=>document.querySelector('#adjusted-score')?.textContent==='66,67%');
  assert.ok(await page.locator('#marked-document .excluded-text').count()>0);
  await page.locator('#review-settings > summary').click();
  await page.locator('#review-exclusions > summary').click();
  await page.locator('.exclusion-row input').first().uncheck();
  await page.waitForFunction(()=>document.querySelector('#adjusted-score')?.textContent==='80,0%');
  await page.locator('.exclusion-row input').first().check();
  await page.waitForFunction(()=>document.querySelector('#adjusted-score')?.textContent==='66,67%');
  await page.locator('#review-rules > summary').click();
  await page.locator('#review-template-lines').fill('ALPHA beta gamma delta');
  await page.locator('[data-action="review-save-rules"]').click();
  await page.waitForFunction(()=>document.querySelector('#adjusted-score')?.textContent==='50,0%');
  assert.equal(await page.locator('.exclusion-row').count(),2);
  assert.match(await page.locator('.result-score strong').textContent(),/80/);
  const reviewDownload=page.waitForEvent('download');await page.locator('[data-action="download-report"]').first().click();
  await (await reviewDownload).saveAs(join(output,'review-exclusions-report.pdf'));
  await page.locator('[data-action="review-history"]').click();
  await page.locator('.review-history-list article').first().waitFor();
  assert.ok(await page.locator('.review-history-list article').count()>=5);
  await page.locator('.dialog [data-action="close-modal"]').first().click();
  for(const width of [390,768,1024,1440]){
    await page.setViewportSize({width,height:1000});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'Review overflow '+width);
  }
  await page.screenshot({path:join(output,'review-exclusions-desktop.png'),fullPage:true});
  // Pre-check template options create a separate review state, without old comments.
  await page.goto(base+'/#/check');await openAdvanced(page);await page.locator('.check-exclusion-options > summary').click();
  await page.locator('#check-template-lines').fill('alpha beta gamma delta');
  await page.locator('#check-file-input').setInputFiles({name:'precheck-rules.txt',mimeType:'text/plain',buffer:Buffer.from(reviewText)});
  await page.locator('#start-check').click();
  await page.waitForFunction(()=>document.querySelector('#adjusted-score')?.textContent==='66,67%');
  const precheckId=await page.evaluate(()=>location.hash.split('/').at(-1));
  const precheck=await (await fetch(base+'/api/checks/'+precheckId)).json();
  assert.equal(precheck.review.version,0);assert.ok(precheck.matches.every(m=>m.review.status==='unreviewed'));
  await fetch(base+'/api/documents/'+reviewDocs[0].id,{method:'DELETE'});
  await page.goto(base+'/'+reviewPath);await page.locator('#adjusted-score').waitFor();
  assert.equal(await page.locator('#adjusted-score').textContent(),'50,0%');
  await page.locator('.selected-review-form > summary').click();
  assert.equal(await page.locator('#match-review-comment').inputValue(),note);
  await page.locator('#match-detail .source-archive-note').waitFor();
  // Run the actual 56-case synthetic corpus; user-library counts must stay fixed.
  const beforeQuality=await (await fetch(base+'/api/overview')).json();
  await page.goto(base+'/#/evaluation');await page.locator('[data-action="quality-start"]').waitFor();
  await page.locator('[data-action="quality-start"]').click();
  await page.waitForFunction(()=>document.querySelector('.quality-run-state h2')?.textContent==='Đã hoàn tất');
  assert.equal(await page.locator('.quality-case-table tbody tr').count(),56);
  await page.locator('.quality-ocr-detail > summary').first().click();
  assert.ok(await page.locator('.quality-text-pair').first().isVisible());
  const qualityJSON=page.waitForEvent('download');await page.locator('a',{hasText:'Báo cáo JSON'}).click();
  await (await qualityJSON).saveAs(join(output,'quality-report.json'));
  const qualityCSV=page.waitForEvent('download');await page.locator('a',{hasText:'Bảng CSV'}).click();
  await (await qualityCSV).saveAs(join(output,'quality-report.csv'));
  const qualityData=(await (await fetch(base+'/api/evaluation')).json()).runs.find(run=>run.status==='completed');
  assert.equal(qualityData.summary.total,56);assert.equal(qualityData.summary.errors,0);
  const afterQuality=await (await fetch(base+'/api/overview')).json();
  assert.equal(afterQuality.documents,beforeQuality.documents);assert.equal(afterQuality.checks,beforeQuality.checks);
  for(const width of [390,768,1024,1440]){
    await page.setViewportSize({width,height:1000});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'Quality overflow '+width);
  }
  await page.screenshot({path:join(output,'quality-dashboard.png'),fullPage:true});
  await page.locator('[data-action="quality-start"]').click();await page.locator('[data-action="quality-cancel"]').click();
  await page.waitForFunction(()=>document.querySelector('.quality-run-state h2')?.textContent==='Đã hủy');
  await page.locator('#quality-run-picker').selectOption(qualityData.id);
  await page.locator('.quality-case-table').waitFor();

  const emptyCollection = await (await fetch(base + '/api/collections', {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name: 'Kho thử rỗng'}),
  })).json();
  await page.goto(base + '/#/check');
  await page.locator('#source-collection').waitFor();
  await page.locator('#check-file-input').setInputFiles({
    name: 'tai-lieu-ngan.txt', mimeType: 'text/plain', buffer: Buffer.from('văn bản'),
  });
  await openAdvanced(page);await page.locator('#internet-enabled').uncheck();
  await page.locator('input[name="source-mode"][value="selected"]').check();
  await page.locator('[data-action="clear-sources"]').click();
  assert.ok(await page.locator('#start-check').isDisabled());
  await page.locator('input[name="source-mode"][value="collection"]').check();
  await page.locator('#source-collection').selectOption(emptyCollection.id);
  await page.locator('#start-check').click();
  await page.getByText('Phạm vi kiểm tra không có tài liệu nguồn.').waitFor();
  assert.equal(await page.locator('.result-score strong').textContent(), '0,0%');
  await page.screenshot({path: join(output, 'empty-scope-result.png'), fullPage: true});
  assert.deepEqual(errors, []);
  console.log('PASS library, OCR, images, internet mock, exclusions, match review, audit, quality run/cancel, PDF, responsive layout and empty scope');
} finally {
  if (browser) await browser.close();
  server.kill();
  await new Promise(resolve => server.exitCode === null ? server.once('exit', resolve) : resolve());
  assert.ok(resolve(temporary).startsWith(resolve(tmpdir()) + sep) && basename(temporary).startsWith('dauvet-browser-'));
  await rm(temporary, {recursive: true, force: true, maxRetries: 5, retryDelay: 200});
}
