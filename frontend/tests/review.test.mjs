import test from 'node:test';
import assert from 'node:assert/strict';
import {highlightText,renderDocumentText} from '../js/result.js';
import {renderReviewPanel,renderMatchReview} from '../js/review.js';

test('overlapping exclusions retain one copy of the original text',()=>{
  const content='😀 a b c d';
  const html=highlightText(content,[],null,null,{exclusions:[
    {id:'a',start_char:2,end_char:7,reason:'first'},
    {id:'b',start_char:4,end_char:9,reason:'second'},
  ]});
  assert.equal(html.replace(/<[^>]+>/g,''),content);
  assert.match(html,/class="excluded-text"/);
});

test('excluded matching passage remains clickable for original source navigation',()=>{
  const html=highlightText('a b c d',[{id:'m',source_key:'s',start_char:0,end_char:7,word_count:4}],null,null,
    {exclusions:[{id:'x',start_char:0,end_char:7,reason:'approved quote'}]});
  assert.match(html,/<span class="excluded-text"[^>]*><mark data-action="select-match" data-match="m"/);
  assert.equal(html.replace(/<[^>]+>/g,''),'a b c d');
});

test('reader carries canonical code-point offsets for safe manual selection',()=>{
  const html=renderDocumentText('😀 first\nsecond',[],{});
  assert.match(html,/data-start="0" data-end="7"/);
  assert.match(html,/data-start="8" data-end="14"/);
});

test('inactive exclusions are not styled as removed content',()=>{
  const html=renderDocumentText('a b c d',[],{}, {exclusions:[{id:'x',start_char:0,end_char:7,reason:'off',active:false}]});
  assert.ok(!html.includes('class="excluded-text"'));
});

test('review metrics distinguish undefined percentage from zero',()=>{
  const html=renderReviewPanel({version:2,rules:{templates:[]},exclusions:[],summary:{
    original:{words:4,covered_words:4,similarity:100},adjusted:{words:0,covered_words:0,similarity:null},
    remaining:{words:0,covered_words:0,similarity:null},excluded_words:4,excluded_covered_words:4,
    active_exclusions:0,total_matches:1,reviewed_matches:0,compatible:true,
  }});
  assert.match(html,/id="adjusted-score">—/);
  assert.match(html,/id="remaining-score">—/);
});

test('comments remain plain text and review status is explicit',()=>{
  const html=renderMatchReview({review:{status:'valid_citation',comment:'<script>alert(1)</script>'}},true);
  assert.ok(!html.includes('<script>'));assert.match(html,/&lt;script&gt;/);
  assert.match(html,/value="valid_citation" selected/);
  assert.match(html,/class="selected-review-form" open/);
});
