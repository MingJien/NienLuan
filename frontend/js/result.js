import {esc, icon, num} from './ui.js';

export function highlightText(content, matches, preferredSourceKey = null, selectedMatchId = null, options = {}) {
  if (!matches.length && !options.exclusions?.length) return esc(content);
  // API offsets use Unicode code points. Array.from also counts emoji as one
  // character, so current and historical results share the same coordinate unit.
  const characters = Array.from(content);
  const changes = new Map();
  for (const match of matches) {
    const start = Math.max(0, Math.min(characters.length, match.start_char));
    const end = Math.max(start, Math.min(characters.length, match.end_char));
    if (start >= end) continue;
    if (!changes.has(start)) changes.set(start, {adds: [], removes: []});
    if (!changes.has(end)) changes.set(end, {adds: [], removes: []});
    changes.get(start).adds.push(match);
    changes.get(end).removes.push(match);
  }
  for (const exclusion of options.exclusions || []) {
    const start=Math.max(0,Math.min(characters.length,exclusion.start_char));
    const end=Math.max(start,Math.min(characters.length,exclusion.end_char));
    if(start>=end)continue;
    if(!changes.has(start))changes.set(start,{adds:[],removes:[]});
    if(!changes.has(end))changes.set(end,{adds:[],removes:[]});
    (changes.get(start).exclusionAdds ||= []).push(exclusion);
    (changes.get(end).exclusionRemoves ||= []).push(exclusion);
  }
  const points = Array.from(changes.keys()).sort((a, b) => a - b);
  const active = new Map();
  const excluded=new Map();
  let html = '', previous = 0;
  for (const position of points) {
    if (position > previous) {
      const chunk = esc(characters.slice(previous, position).join(''));
      let segment=chunk;
      if (active.size) {
        const list = [...active.values()].sort((a, b) => b.word_count - a.word_count);
        const primary = active.get(selectedMatchId)
          || list.find(match => match.source_key === preferredSourceKey) || list[0];
        const sourceCount = new Set(list.map(match => match.source_key)).size;
        if (options.source) {
          if (!excluded.size) segment = `<em class="source-highlight focused" role="button" tabindex="0" data-action="select-match" data-match="${esc(primary.id)}">${chunk}</em>`;
        }
        else {
          segment = `<mark data-action="select-match" data-match="${esc(primary.id)}" title="${sourceCount} nguồn · ${list.length} đoạn khớp" class="${sourceCount > 1 ? 'multi-source' : ''}" role="button" tabindex="0">${chunk}</mark>`;
          if (options.citations && primary._citationAtEnd && position === primary.end_char) {
            const reference = primary.reference || {};
            const title = reference.title || primary.source_name || 'Nguồn';
            const location = reference.source?.label || `ký tự ${num(primary.source_start_char + 1)}–${num(primary.source_end_char)}`;
            segment += `<button type="button" class="inline-citation" data-action="select-match" data-match="${esc(primary.id)}" title="${esc(reference.citation || title + ', ' + location)}">(${esc(title.length > 55 ? title.slice(0,52) + '…' : title)}, ${esc(location)})</button>`;
          }
        }
      }
      html+=excluded.size ? `<span class="excluded-text" title="${esc('Đã loại trừ: '+[...excluded.values()].map(item=>item.reason).join(' · ').slice(0,240))}">${segment}</span>` : segment;
    }
    const events = changes.get(position);
    events.removes.forEach(match => active.delete(match.id));
    events.adds.forEach(match => active.set(match.id, match));
    events.exclusionRemoves?.forEach(item=>excluded.delete(item.id));
    events.exclusionAdds?.forEach(item=>excluded.set(item.id,item));
    previous = position;
  }
  return html + esc(characters.slice(previous).join(''));
}

export function renderMatchDetail(match) {
  if (!match) return '<p>Không có đoạn trùng đạt ngưỡng của lần kiểm tra này.</p>';
  const characters = Array.from(match.source_excerpt);
  const start = Math.min(95, match.source_start_char);
  const end = Math.min(characters.length, start + match.source_end_char - match.source_start_char);
  const excerpt = `${esc(characters.slice(0, start).join(''))}<em>${esc(characters.slice(start, end).join(''))}</em>${esc(characters.slice(end).join(''))}`;
  const removed = match.document_id === null && !match.reference?.url ? '<p class="excerpt-meta">Nguồn đã xóa khỏi kho. Đang xem trích đoạn được lưu khi kiểm tra.</p>' : '';
  return `<div class="excerpt-source">${icon('file')} ${esc(match.source_name)}</div><div class="excerpt-copy">${excerpt}</div><div class="excerpt-meta">${num(match.word_count)} từ khớp liên tiếp · Vị trí ${num(match.source_start_char + 1)}–${num(match.source_end_char)} trong nguồn</div>${removed}`;
}

export function renderSourceText(match, source, options) {
  if (options) {
    const mapped = {...match, start_char: match.source_start_char - source.content_offset,
      end_char: match.source_end_char - source.content_offset};
    const exclusions=(options.exclusions || []).map(item=>({...item,
      start_char:item.start_char-source.content_offset,end_char:item.end_char-source.content_offset}));
    return (source.deleted ? '<p class="source-archive-note">Nguồn đã xóa khỏi kho. Đang xem bản lưu khi kiểm tra.</p>' : '')
      + renderDocumentText(source.content, [mapped], source.layout || {}, {...options, exclusions, source:true, selectedMatchId:match.id});
  }
  const characters = Array.from(source.content);
  const start = Math.max(0, match.source_start_char - source.content_offset);
  const end = Math.min(characters.length, match.source_end_char - source.content_offset);
  const notice = source.deleted ? '<p class="source-archive-note">Nguồn đã xóa khỏi kho. Đang xem nội dung được lưu khi kiểm tra.</p>' : '';
  return notice + esc(characters.slice(0, start).join(''))
    + `<em class="source-highlight" role="button" tabindex="0" data-action="select-match" data-match="${esc(match.id)}" title="Đến đoạn tương ứng trong tài liệu kiểm tra">${esc(characters.slice(start, end).join(''))}</em>`
    + esc(characters.slice(end).join(''));
}

export function renderDocumentText(content, matches = [], layout = {}, options = {}) {
  if (!content.trim()) return '<p class="reader-empty">Không có chữ được nhận diện để hiển thị. Xem phần đối chiếu hình ảnh nếu có.</p>';
  const characters = Array.from(content);
  const ordered = [...matches].sort((a,b)=>a.start_char-b.start_char);
  const selected = ordered.find(match=>match.id===options.selectedMatchId);
  const allBlocks = [];
  const fallback = () => {
    const blocks = [];let offset = 0;
    // Newlines remain original coordinates; wrapping is a display-only choice.
    for (const line of content.split('\n')) {
      const length = Array.from(line).length;
      if (line.trim()) blocks.push({start:offset,end:offset+length,number:blocks.length+1});
      offset += length + 1;
    }
    return blocks;
  };
  const pages = layout.pages?.length ? layout.pages : [{number:null,start:0,end:characters.length,blocks:layout.blocks?.length ? layout.blocks : fallback()}];
  let cursor = 0, active = [];
  const renderSpan = (start,end) => {
    while (cursor<ordered.length && ordered[cursor].start_char<end) active.push(ordered[cursor++]);
    active = active.filter(match=>match.end_char>start);
    const local = active.filter(match=>match.start_char<end).map(match=>({...match,
      start_char:Math.max(0,match.start_char-start),end_char:Math.min(end-start,match.end_char-start),
      _citationAtEnd:match.end_char<=end}));
    const exclusions=(options.exclusions || []).filter(item=>item.active && item.end_char>start && item.start_char<end)
      .map(item=>({...item,start_char:Math.max(0,item.start_char-start),end_char:Math.min(end-start,item.end_char-start)}));
    return highlightText(characters.slice(start,end).join(''),local,options.preferredSourceKey,options.selectedMatchId,
      {source:options.source,citations:!options.source,exclusions});
  };
  for (const page of pages) {
    if (options.context && selected && (page.end<=selected.start_char || page.start>=selected.end_char)) continue;
    const blocks = [];
    let previous = page.start;
    for (const block of page.blocks || []) {
      if (block.start<previous || block.end>page.end || block.end<=block.start) continue;
      if (characters.slice(previous,block.start).join('').trim()) blocks.push({start:previous,end:block.start,number:null});
      blocks.push(block);previous=block.end;
    }
    if (characters.slice(previous,page.end).join('').trim()) blocks.push({start:previous,end:page.end,number:null});
    if (!blocks.length && page.end>page.start) blocks.push({start:page.start,end:page.end,number:null});
    const selectedIndexes = blocks.map((block,index)=>selected && block.end>selected.start_char && block.start<selected.end_char ? index : -1).filter(index=>index>=0);
    const html = blocks.map((block,index)=>{
      if (options.context && selectedIndexes.length && (index<selectedIndexes[0]-1 || index>selectedIndexes.at(-1)+1)) return '';
      return `<div class="reader-paragraph"><span class="reader-paragraph-number" aria-hidden="true">${block.number || '·'}</span><div class="reader-paragraph-content" data-start="${block.start}" data-end="${block.end}">${renderSpan(block.start,block.end)}</div></div>`;
    }).join('');
    allBlocks.push(`<section class="reader-page"><div class="reader-page-heading">${page.number ? 'Trang ' + num(page.number) : 'Nội dung trích xuất'}${options.context ? '<span>Đoạn liên quan</span>' : ''}</div><div class="reader-page-content ${options.formatted === false ? 'reader-raw' : ''}">${html}</div></section>`);
  }
  return allBlocks.join('') || '<p class="reader-empty">Không có chữ được nhận diện để hiển thị. Xem phần đối chiếu hình ảnh nếu có.</p>';
}
