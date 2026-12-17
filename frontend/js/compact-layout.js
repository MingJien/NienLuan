const groups=new Map();

export function rememberGroups(root){
  root.querySelectorAll('details[data-ui-group]').forEach(node=>groups.set(node.id,node.open));
}

function groupSection(node,id,title){
  if(!node||node.closest('details[data-ui-group]'))return;
  const group=document.createElement('details'),summary=document.createElement('summary');
  group.id=id;group.className='panel ui-group';group.dataset.uiGroup='';
  summary.textContent=title;node.before(group);group.append(summary,node);
}

export function compactLayout(root){
  groupSection(root.querySelector('#account-create-form'),'account-create-group','Cấp tài khoản mới');
  const intro=root.querySelector('.quality-intro');
  groupSection(intro,'quality-dataset-group',intro?.querySelector('strong')?.textContent || 'Thông tin bộ đánh giá');
  root.querySelectorAll('.method-card').forEach((card,index)=>{
    const group=document.createElement('details'),summary=document.createElement('summary'),body=document.createElement('div');
    group.className='panel ui-group method-group';group.id='method-group-'+index;group.dataset.uiGroup='';
    const label=card.querySelector('h2');summary.textContent=label?.textContent || 'Thông tin phương pháp';
    body.className='ui-group-body';card.querySelector('.overline')?.remove();label?.remove();
    while(card.firstChild)body.append(card.firstChild);
    group.append(summary,body);card.replaceWith(group);
  });
  root.querySelectorAll('.managed-row-actions:not([data-compacted])').forEach(row=>{
    row.dataset.compacted='';
    const extra=[...row.querySelectorAll('[data-action="managed-edit"],[data-action="managed-replace"],[data-action="doc-history-open"],[data-action="managed-delete"]')];
    if(!extra.length)return;
    const group=document.createElement('details'),summary=document.createElement('summary'),body=document.createElement('div');
    group.className='ui-row-tools';summary.textContent='Thêm';body.className='ui-row-tools-body';
    group.append(summary,body);extra.forEach(node=>body.append(node));row.append(group);
  });
  root.querySelectorAll('.notice-list,.journal-list').forEach(list=>{
    if(list.querySelector(':scope > .ui-scroll-list'))return;
    const entries=[...list.querySelectorAll(':scope > .notice-item,:scope > .journal-item')];
    if(!entries.length)return;
    const body=document.createElement('div');body.className='ui-scroll-list';body.tabIndex=0;body.setAttribute('aria-label','Danh sách bản ghi');
    entries[0].before(body);entries.forEach(node=>body.append(node));
  });
  root.querySelectorAll('.table-wrap').forEach(node=>{node.tabIndex=0;node.setAttribute('aria-label','Bảng dữ liệu, có thể cuộn');});
  root.querySelectorAll('details[data-ui-group]').forEach(node=>{if(groups.has(node.id))node.open=groups.get(node.id);});
}
