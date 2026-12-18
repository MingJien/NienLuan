import test from 'node:test';
import assert from 'node:assert/strict';
import {renderDocumentText,renderSourceText,renderMatchDetail} from '../js/result.js';
import {renderMatchReference,safeWebUrl} from '../js/result-view.js';

const match={id:'match',source_key:'source',source_name:'book.pdf',start_char:2,end_char:9,
  source_start_char:20,source_end_char:27,word_count:4,reference:{title:'Sách mẫu',citation:'Sách mẫu, trang 7, đoạn 2',
    source:{label:'trang 7, đoạn 2'},target:{label:'đoạn trích 1'}}};

test('reader preserves emoji offsets and appends an actionable page citation',()=>{
  const html=renderDocumentText('😀 a b c d tail',[match],{}, {selectedMatchId:'match'});
  assert.match(html,/<mark[^>]*>a b c d<\/mark>/);
  assert.match(html,/class="inline-citation" data-action="select-match" data-match="match"/);
  assert.match(html,/\(Sách mẫu, trang 7, đoạn 2\)/);
  assert.match(html,/😀 /);
});

test('context mode selects only the true PDF page containing the match',()=>{
  const content='first page\n\nsecond page match\n\nthird page';
  const layout={pages:[{number:6,start:0,end:10},{number:7,start:12,end:29},{number:8,start:31,end:41}]};
  const hit={...match,start_char:24,end_char:29};
  const html=renderDocumentText(content,[hit],layout,{context:true,selectedMatchId:hit.id});
  assert.match(html,/Trang 7/);assert.ok(!html.includes('Trang 6'));assert.ok(!html.includes('Trang 8'));
  assert.match(html,/<mark[^>]*>match<\/mark>/);
});

test('formatted reader never drops text between incomplete stored block boundaries',()=>{
  const html=renderDocumentText('one hidden gap two',[],{pages:[{number:1,start:0,end:18,blocks:[{number:1,start:0,end:3},{number:2,start:15,end:18}]}]});
  assert.ok(html.includes('hidden gap'));assert.ok(html.includes('one'));assert.ok(html.includes('two'));
});

test('source rendering maps excerpt offsets and keeps navigation accessible',()=>{
  const html=renderSourceText({...match,source_start_char:20,source_end_char:27},
    {content:'a b c d tail',content_offset:20,deleted:false}, {formatted:true});
  assert.match(html,/<em class="source-highlight focused"[^>]*data-match="match"[^>]*>a b c d<\/em>/);
  assert.ok(!html.includes('Nguồn đã xóa'));
});

test('source excludes only mapped words from red highlighting, including excerpt offsets',()=>{
  const source={content:'a b c d tail',content_offset:20,deleted:false};
  const options={formatted:true,exclusions:[{id:'x',active:true,start_char:20,end_char:23,reason:'Excluded'}]};
  const html=renderSourceText(match,source,options);
  assert.match(html,/<span class="excluded-text"[^>]*>a b<\/span>/);
  assert.ok(!/<em[^>]*>a b/.test(html));
  assert.match(html,/<em class="source-highlight focused"[^>]*> c d<\/em>/);
  const original=renderSourceText(match,source,{formatted:true,exclusions:[]});
  assert.match(original,/<em class="source-highlight focused"[^>]*>a b c d<\/em>/);
  const whole=renderSourceText(match,source,{formatted:false,exclusions:[{id:'all',active:true,start_char:20,end_char:27,reason:'All'}]});
  assert.ok(!whole.includes('<em class="source-highlight'));
  assert.match(whole,/a b c d/);
});

test('citations and reader text cannot inject markup or event handlers',()=>{
  const html=renderDocumentText('😀 a b c d tail',[{...match,reference:{...match.reference,title:'</button><img src=x onerror=bad>'}}]);
  assert.ok(!html.includes('<img'));assert.match(html,/&lt;\/button&gt;/);
});

test('reference card rejects unsafe web URL schemes and preserves literal citation',()=>{
  const html=renderMatchReference({...match,reference:{...match.reference,url:'javascript:alert(1)'}});
  assert.ok(!html.includes('javascript:'));assert.ok(!html.includes('class="text-link reference-url"'));assert.match(html,/Sách mẫu, trang 7, đoạn 2/);
  assert.equal(safeWebUrl('data:text/html,bad'),'');
  assert.equal(safeWebUrl('https://user:pass@example.com'),'');
  assert.equal(safeWebUrl('https://example.com/book'),'https://example.com/book');
});

test('raw-line display is an explicit option and no-content state is readable',()=>{
  assert.match(renderDocumentText('one\ntwo',[],{}, {formatted:false}),/reader-raw/);
  assert.match(renderDocumentText('',[],{}),/Không có chữ được nhận diện/);
});

test('internet excerpt fallback is not mislabelled as a deleted library source',()=>{
  const html=renderMatchDetail({...match,document_id:null,source_excerpt:'a b c d',reference:{url:'https://example.com/book'}});
  assert.ok(!html.includes('Nguồn đã xóa'));
});
