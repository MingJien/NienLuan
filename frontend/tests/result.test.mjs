import assert from 'node:assert/strict';
import test from 'node:test';
import {highlightText, renderMatchDetail, renderSourceText} from '../js/result.js';

test('Unicode code point offsets highlight the full passage after emoji', () => {
  const html = highlightText('😀 a b c d e f', [
    {id: 'match', source_key: 'source', start_char: 2, end_char: 13, word_count: 6},
  ]);
  assert.match(html, /^😀 <mark[^>]*>a b c d e f<\/mark>$/);
});

test('a selected shorter overlapping match remains reachable', () => {
  const matches = [
    {id: 'long', source_key: 'source', start_char: 0, end_char: 20, word_count: 9},
    {id: 'short', source_key: 'source', start_char: 0, end_char: 11, word_count: 6},
  ];
  const html = highlightText('a b c d e f gh ij kl', matches, 'source', 'short');
  assert.match(html, /data-match="short"[^>]*>a b c d e f<\/mark>/);
  assert.doesNotMatch(html, /class="multi-source"/);
});

test('highlighting escapes source text', () => {
  assert.equal(highlightText('<script>alert(1)</script>', []), '&lt;script&gt;alert(1)&lt;/script&gt;');
});

test('source excerpt uses Unicode code point offsets too', () => {
  const html = renderMatchDetail({
    id: 'match', source_name: 'source.txt', document_id: null,
    source_excerpt: '📚 a b c d', source_start_char: 2, source_end_char: 9, word_count: 4,
  });
  assert.match(html, /📚 <em>a b c d<\/em>/);
  assert.match(html, /Nguồn đã xóa khỏi kho/);
});

test('several sources sharing a span keep one copy of the displayed text', () => {
  const html = highlightText('a b c d', ['a', 'b'].map(id => ({
    id, source_key: id, start_char: 0, end_char: 7, word_count: 4,
  })), 'b', 'b');
  assert.match(html, /data-match="b"/);
  assert.match(html, /class="multi-source"/);
  assert.equal(html.replace(/<[^>]*>/g, ''), 'a b c d');
});

test('full source and legacy excerpt use the same original Unicode coordinates', () => {
  const match = {source_start_char: 2, source_end_char: 9};
  assert.match(renderSourceText(match, {content:'📚 a b c d tail', content_offset:0, deleted:false}),
    /^📚 <em[^>]*>a b c d<\/em> tail$/);
  assert.match(renderSourceText(match, {content:'a b c d tail', content_offset:2, deleted:false}),
    /^<em[^>]*>a b c d<\/em> tail$/);
});

test('source pane escapes markup around and inside a match', () => {
  assert.match(renderSourceText({source_start_char:0,source_end_char:3}, {content:'<a> tail',content_offset:0,deleted:false}),
    /^<em[^>]*>&lt;a&gt;<\/em> tail$/);
});

test('source highlight supports safe keyboard and click navigation', () => {
  const html = renderSourceText({id:'a" onclick="bad',source_start_char:0,source_end_char:3}, {content:'abc',content_offset:0,deleted:false});
  assert.match(html,/role="button" tabindex="0" data-action="select-match"/);
  assert.match(html,/data-match="a&quot; onclick=&quot;bad"/);
  assert.ok(!html.includes(' onclick="bad'));
});
