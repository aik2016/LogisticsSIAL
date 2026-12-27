'use strict';
function releaseTable(headers,rows){
 return '<div class="s-grid"><table><thead><tr>'+headers.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(x=>'<td><bdi>'+(typeof x==='number'?x.toLocaleString('en-US',{maximumFractionDigits:8}):esc(String(x??'—')))+'</bdi></td>').join('')+'</tr>').join('')+'</tbody></table></div>'
}
function releasePanel(head,actions,body){
 return `<section class="s-panel"><header><h3>${esc(head)}</h3><div class="s-tools">${actions}</div></header>${body}</section>`
}
function stockLink(){
 return `<a class="button secondary" href="/api/stock-export?ar=${lang==='ar'}">${loc('Export stock','تصدير المخزون')}</a>`
}
function releaseReport(main,k){
 const host=document.createElement('div');host.id='s-report';main.append(host);
 if(k==='weekly')return drawWeek();
 if(!(can('inventory_view')||can('inventory_edit'))){host.textContent=loc('Inventory access required','صلاحية المخزون مطلوبة');return}
 const rows=(data.batches||[]).map(b=>[b.item_code,b.batch_no,b.mfg_date,b.expiry_date,b.quantity,b.quantity-b.free_quantity,b.free_quantity]);
 host.innerHTML=releasePanel(tr('inventory'),stockLink()+`<button class="primary" onclick="go('inventory')">${loc('Manage','إدارة')}</button>`,
 `<input type="search" placeholder="${loc('Item or batch','الصنف أو الدفعة')}">`+releaseTable([tr('item'),loc('Batch','الدفعة'),loc('Manufactured','الإنتاج'),loc('Expiry','الصلاحية'),loc('On hand','الفعلي'),loc('Booked','المحجوز'),loc('Available','المتاح')],rows));
 host.querySelector('input').oninput=e=>host.querySelectorAll('tbody tr').forEach(r=>r.hidden=!r.textContent.toLowerCase().includes(e.target.value.trim().toLowerCase()))
}
'use strict';
function weekModel(r){
 const groups=[
  ['del',loc('Deliveries','التسليمات'),[tr('po'),tr('item'),loc('Qty','الكمية'),loc('Unit SAR','سعر الوحدة'),loc('Value SAR','القيمة بالريال')],r.deliveries,x=>[x.po,x.item,x.qty,x.price,x.amount]],
  ['orders',loc('New purchase orders','أوامر الشراء الجديدة'),[tr('po'),loc('Destination','الوجهة'),loc('Items and quantities','الأصناف والكميات'),loc('Value SAR','القيمة بالريال')],r.orders,x=>[x.po,x.address||x.region,r.details.filter(d=>d.po===x.po).map(d=>d.item+' × '+fmt(d.qty)).join(' · '),x.value]],
  ['gr',loc('Goods receipts','إشعارات الاستلام'),['GR',tr('po'),loc('Invoice','الفاتورة'),loc('Date','التاريخ')],r.receipts,x=>[x.gr,x.po,x.invoice,x.day]],
  ['proof',loc('Receiving documents','مستندات الاستلام'),[tr('po'),loc('Destination','الوجهة'),loc('Required','المطلوب')],missingProof(),x=>[x.number,x.destination,x.kind]],
  ['issues',loc('Unresolved problems','المشكلات المفتوحة'),[tr('po'),loc('Problem','المشكلة'),tr('status')],can('issue_edit')?problemData.problems.filter(p=>p.status!=='resolved'):[],x=>[x.po_number,x.remarks,problemLabel('status',x.status)]],
  ['stock',loc('Warehouse shortages','نقص المستودع'),[tr('item'),loc('Shortfall','العجز'),loc('Expected','التوريد المتوقع')],[],x=>x],
  ['notes',loc('Management notes','ملاحظات الإدارة'),[loc('Notes','ملاحظات')],[],x=>x]
 ];
 return groups.map(([id,title,head,rows,cells])=>({id,title,head,rows,cells,omit:new Set()}));
}
function weekPrint(r,groups,hidden){
 const amount=v=>Number(v).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
 const selected=g=>hidden.has(g.id)?[]:g.rows.filter((x,i)=>!g.omit.has(i));
 const dataRows=groups.map(selected);
 const [del,orders,gr]=dataRows;
 const sum=(rows,key)=>rows.reduce((s,x)=>s+Number(x[key]||0),0);
 const value=(rows,k)=>'SAR '+amount(sum(rows,k))+(rows.some(x=>x[k]==null||x[k]==='')?' · '+loc('Missing prices excluded','لا يشمل الأسعار المفقودة'):'');
 const kpis=[];
 if(orders.length)kpis.push([loc('New POs','أوامر جديدة'),orders.length]);
 if(del.length)kpis.push([loc('Delivered value','قيمة التسليمات'),value(del,'amount')]);
 if(gr.length)kpis.push([loc('GRs issued','إشعارات صادرة'),gr.length]);
 const render=(g,i)=>{
  const rows=dataRows[i];if(!rows.length)return '';
  let total='',footer='';
  if(i===0)total=fmt(sum(rows,'qty'))+' '+loc('pcs','قطعة')+' · '+value(rows,'amount');
  if(i===1){
   total=value(rows,'value');
   const ids=new Set(rows.map(x=>x.po)),items=new Map();
   for(const d of r.details)if(ids.has(d.po))items.set(d.item,(items.get(d.item)||0)+Number(d.qty));
   footer=[...items].map(([sku,n])=>esc(sku)+' × '+fmt(n)).join(' &nbsp; · &nbsp; ');
  }
  const body=rows.map(x=>g.cells(x).map((v,j)=>{
   if(v==null||v==='')return '';
   if((i===0&&j===4)||(i===1&&j===3))return amount(v);
   return v;
  }));
  const cols=g.head.map((_,j)=>j).filter(j=>body.some(row=>row[j]!==''));
  return '<section><h3>'+esc(g.title)+' <bdi>'+esc(total||rows.length)+'</bdi></h3>'+releaseTable(cols.map(j=>g.head[j]),body.map(row=>cols.map(j=>row[j])))+(footer?'<div class="item-sums">'+footer+'</div>':'')+'</section>';
 };
 const tables=groups.map(render);
 const page=(title,date,body)=>'<article><header><b>SIAL MEDICAL</b><bdi>'+esc(date)+'</bdi></header><h2>'+title+'</h2>'+body+'</article>';
 const summary=!hidden.has('summary')&&kpis.length?'<div class="w-totals">'+kpis.map(([k,v])=>'<div>'+esc(k)+'<strong>'+esc(v)+'</strong></div>').join('')+'</div>':'';
 const activity=tables.slice(0,3).join(''),actions=tables.slice(3).join('');
 return (activity?page(loc('Weekly performance','الأداء الأسبوعي'),r.start+' — '+r.end,summary+activity):'')+
 (actions?page(loc('Open actions','المتابعة'),loc('As of ','حتى ')+data.today,actions):'');
}
async function drawWeek(week='',live=false,rolling=false){
 const host=document.querySelector('#s-report');if(!host)return;
 const q=new URLSearchParams({ar:lang==='ar',live,rolling});if(week)q.set('week',week);
 const wait=document.createElement('progress');host.replaceChildren(wait);
 try{
  const r=await api('reports/weekly?'+q);if(!wait.isConnected)return;
  const groups=weekModel(r),key='sial-week-options:'+user.username;
  let hidden=new Set();
  try{hidden=new Set(JSON.parse(localStorage.getItem(key)||'[]'))}catch{}
  host.innerHTML=`<div class="s-panel week-tools"><h3>${loc('Weekly report','التقرير الأسبوعي')}</h3>
  <div class="s-tools"><label>${loc('Week starting','بداية الأسبوع')}<input type="date" value="${esc(r.start)}" onchange="drawWeek(this.value,true,true)"></label>
  <button class="secondary" id="last-seven">${loc('Last 7 days','آخر ٧ أيام')}</button>
  <select aria-label="${loc('Archive','الأرشيف')}" onchange="drawWeek(this.value)"><option value="">${loc('Archive','الأرشيف')}</option>${r.archive.map(w=>'<option>'+esc(w)+'</option>').join('')}</select>
  <button class="secondary" onclick="drawWeek('${r.start}',true,true)">${loc('Recalculate','إعادة الحساب')}</button>
  <a class="button secondary" href="/api/reports/weekly.xlsx?week=${r.start}&live=${live}&ar=${lang==='ar'}&rolling=${rolling}">${loc('Full Excel','إكسل كامل')}</a>
  <button class="primary" id="print-week" onclick="window.print()">${loc('Print PDF','طباعة PDF')}</button></div>
  <p>${r.saved?loc('Archived activity','نشاط مؤرشف'):loc('Live activity','نشاط مباشر')} · ${loc('Open actions reflect today. Selections affect the PDF only.','المتابعة حسب وضع اليوم. التحديد لملف PDF فقط.')}</p>
  <details open><summary>${loc('Customize PDF','تخصيص التقرير')}</summary><div id="w-options"></div>
  <form class="s-tools" id="w-stock"><input required name="sku" placeholder="${tr('item')}"><input name="qty" type="number" min="1" required placeholder="${loc('Shortfall','العجز')}"><label>${loc('Expected','الموعد المتوقع')}<input type="date" name="eta"></label><button class="secondary">${loc('Add shortage','إضافة عجز')}</button></form>
  <form class="s-tools" id="w-notes"><input name="note" required placeholder="${loc('Management note','ملاحظة للإدارة')}"><button class="secondary">${loc('Add note','إضافة ملاحظة')}</button></form>
  <button class="secondary" id="w-save">${loc('Save section preferences','حفظ تفضيلات الأقسام')}</button></details></div><div class="weekly-paper"></div>`;
  const get=s=>host.querySelector(s);
  get('#last-seven').onclick=()=>drawWeek(new Date(Date.parse(data.today)-6*86400000).toISOString().slice(0,10),true,true);
  const preview=()=>{
   const html=weekPrint(r,groups,hidden);get('.weekly-paper').innerHTML=html;
   get('#print-week').disabled=!html;
  };
  function paint(){
   const list=get('#w-options');
   list.innerHTML=[{id:'summary',title:loc('Summary','الملخص'),rows:[]},...groups].map(g=>
    '<div><label><input type="checkbox" data-group="'+g.id+'" '+(hidden.has(g.id)?'':'checked')+'>'+esc(g.title)+'</label>'+
    (g.rows.length?'<details><summary>'+loc('Select rows','تحديد الصفوف')+' · '+g.rows.length+'</summary>'+g.rows.map((x,i)=>'<label><input type="checkbox" data-item="'+g.id+'" value="'+i+'" '+(g.omit.has(i)?'':'checked')+'><bdi>'+esc(g.cells(x).filter(Boolean).join(' · '))+'</bdi></label>').join('')+'</details>':'')+'</div>').join('');
   list.onchange=e=>{
    const box=e.target,id=box.dataset.group;
    const set=id?hidden:groups.find(g=>g.id===box.dataset.item).omit;
    set[box.checked?'delete':'add'](id||Number(box.value));preview();
   };
   preview();
  }
  function add(id,row){groups.find(g=>g.id===id).rows.push(row);hidden.delete(id);paint()}
  get('#w-stock').onsubmit=e=>{e.preventDefault();const f=e.target;if(f.sku.value.trim())add('stock',[f.sku.value.trim(),Number(f.qty.value),f.eta.value]);f.reset()};
  get('#w-notes').onsubmit=e=>{e.preventDefault();const f=e.target;if(f.note.value.trim())add('notes',[f.note.value.trim()]);f.reset()};
  get('#w-save').onclick=()=>{localStorage.setItem(key,JSON.stringify([...hidden]));toast(loc('Preferences saved','تم حفظ التفضيلات'))};
  paint();
 }catch(e){host.textContent=e.message}
};

const releaseShell=shell;
shell=function(content,...args){
 if(view==='inventory')content=releasePanel(loc('Physical stock','الرصيد الفعلي'),stockLink()+(isOwner()?`<label class="button primary">${loc('Compare Odoo','مقارنة أودو')}<input type="file" hidden accept=".xlsx" onchange="compareOdoo(this)"></label>`:''),'<div id="s-compare"></div>')+content;
 const work=['studio','tasks'].includes(view)&&user?.role!=='warehouse';
 if(work)content='<div id="s-work"></div>'+content;
 releaseShell(content,...args);
 if(work)loadWork();
};
const reviewOtherFile=showUploadReview;
showUploadReview=function(){
 const r=uploadCurrent;
 if(r?.kind!=='odoo')return reviewOtherFile();
 const h=document.querySelector('#upload-review');
 h.innerHTML='<section class="s-panel" id="odoo-review"></section>';
 drawOdoo(h.firstChild,r.file,r.id);
};
function compareOdoo(input){
 const file=input.files[0];input.value='';
 if(file)drawOdoo(document.querySelector('#s-compare'),file);
}
async function drawOdoo(host,file,review){
 const h=document.createElement('div');h.className='odoo';host.replaceChildren(h);
 if(!isOwner()){h.textContent=loc('The primary administrator must review Odoo stock.','مراجعة مخزون أودو متاحة للمسؤول الرئيسي فقط');return}
 const fd=new FormData();fd.append('file',file);
 h.innerHTML='<progress></progress>';
 try{
 const r=await api('odoo','POST',fd);
 if(!h.isConnected)return;
 const ar=lang==='ar';
 const labels=ar?['الصنف','الدفعة','الإنتاج','الانتهاء','سيال','أودو','الفرق','المحجوز','الحالة']:['Item','Batch','Mfg','Expiry','Sial','Odoo','Difference','Reserved','Status'];
 const states={'New batch':'دفعة جديدة',Change:'تعديل',Match:'مطابق','Missing in Odoo':'غائب من أودو','Unknown item':'صنف غير معروف','Below reserved':'أقل من المحجوز','Date conflict':'تعارض التواريخ'};
 const rows=r.rows.map((x,i)=>{
 const ok=['New batch','Change'].includes(x.state);
 const delta=x.qty===null?null:x.qty-(x.old??0);
 return {i,ok,group:ok?'changes':x.state==='Match'?'match':'blocked',values:[x.item,x.batch,x.mfg,x.expiry,x.old,x.qty,delta,x.reserved,ar?states[x.state]:x.state]}
 });
 const eligible=rows.filter(x=>x.ok),selected=new Set();
 const groups={changes:loc('Changes','التعديلات'),blocked:loc('Check','للمراجعة'),match:loc('Matched','المطابق'),all:loc('All','الكل')};
 let filter=eligible.length?'changes':rows.some(x=>x.group==='blocked')?'blocked':'match',col=0,dir=1;
 h.innerHTML=`<div class="s-banner"><strong>Odoo · Zarys</strong><span>${loc('On hand','الرصيد الفعلي')} <bdi>${fmt(r.rows.reduce((a,b)=>a+(b.qty||0),0))}</bdi></span></div>
 <p>${loc('Physical stock across all WH locations. Reservations stay in place. Only checked changes will be applied.','الرصيد الفعلي لجميع مواقع المستودع. تبقى الحجوزات محفوظة وتعتمد التغييرات المحددة فقط.')}</p>
 <div class="s-tools">${Object.entries(groups).map(([k,v])=>`<button data-filter="${k}">${v} · ${rows.filter(x=>k==='all'||x.group===k).length}</button>`).join('')}
 <input type="search" placeholder="${loc('Item or batch','الصنف أو الدفعة')}"><button class="secondary" data-export>Excel</button></div>
 <div class="o-table"></div><div class="s-tools o-foot"><strong></strong><button class="secondary" data-dismiss>${loc('Close','إغلاق')}</button><button class="primary" data-apply></button></div><p role="alert"></p>`;
 const $=s=>h.querySelector(s),apply=$('[data-apply]'),search=$('input[type=search]');
 const count=()=>{
 apply.disabled=!selected.size;
 apply.textContent=loc('Approve selected','اعتماد المحدد')+' · '+selected.size;
 $('.o-foot strong').textContent=loc('Selected change','صافي التغيير')+'  '+fmt(eligible.reduce((a,x)=>a+(selected.has(x.i)?x.values[6]:0),0));
 };
 function paint(){
 for(const btn of h.querySelectorAll('[data-filter]')){
 btn.className=btn.dataset.filter===filter?'primary':'secondary';
 btn.onclick=()=>{filter=btn.dataset.filter;paint()}
 }
 const shown=rows.filter(x=>(filter==='all'||x.group===filter)&&x.values.slice(0,2).join(' ').toLowerCase().includes(search.value.trim().toLowerCase())).sort((a,b)=>dir*String(a.values[col]??'').localeCompare(String(b.values[col]??''),'en',{numeric:true}));
 const targets=shown.filter(x=>x.ok);
 $('.o-table').innerHTML=shown.length?releaseTable(['',...labels],shown.map(x=>['',...x.values])):'<p>'+loc('No batches found','لا توجد دفعات')+'</p>';
 const box=(el,checked,callback,name)=>{
 const input=document.createElement('input');input.type='checkbox';input.checked=checked;input.setAttribute('aria-label',name);input.onchange=()=>{callback(input.checked);paint()};el.replaceChildren(input)
 };
 const select=(x,on)=>on?selected.add(x.i):selected.delete(x.i);
 if(targets.length)box($('th'),targets.every(x=>selected.has(x.i)),on=>targets.forEach(x=>select(x,on)),loc('Select visible changes','تحديد التعديلات الظاهرة'));
 h.querySelectorAll('th').forEach((th,j)=>{
 if(!j)return;
 const b=document.createElement('button');b.textContent=labels[j-1]+(j===col+1?(dir===1?' ↑':' ↓'):'');b.onclick=()=>{dir=col===j-1?-dir:1;col=j-1;paint()};th.replaceChildren(b)
 });
 h.querySelectorAll('tbody tr').forEach((tr,j)=>{
 const x=shown[j];tr.className=x.group;
 if(x.ok)box(tr.cells[0],selected.has(x.i),on=>select(x,on),x.values.slice(0,2).join(' '));
 if(x.values[6]>0)tr.cells[7].textContent='+'+fmt(x.values[6]);
 });
 count()
 }
 search.oninput=paint;paint();
 if(review)host.scrollIntoView({block:'start'});
 $('[data-export]').onclick=()=>workbook('Sial-Odoo',[labels,...rows.map(x=>x.values.map(v=>v??'—'))]);
 $('[data-dismiss]').onclick=()=>{host.replaceChildren();if(review){host.remove();uploadCurrent=null}};
 apply.onclick=async()=>{
 if(!confirm(loc('Update physical stock for these batches? ','تحديث الرصيد الفعلي للدفعات المحددة؟ ')+selected.size))return;
 apply.disabled=true;
 try{
 const n=await api('odoo/'+r.token,'POST',[...selected]);
 if(review){follow.completeUpload(review);uploadCurrent=null}
 await refresh();toast(loc('Updated batches','الدفعات المحدثة')+' · '+n)
 }catch(e){$('[role=alert]').textContent=e.message;count()}
 };
 }catch(e){h.textContent=e.message}
}
async function loadWork(){
 const h=document.querySelector('#s-work');if(!h)return;
 const kinds={'ASN':'إشعار الشحن','Invoice':'فاتورة','Final invoice':'فاتورة نهائية','RCV':'استلام','MRR':'تقرير استلام المواد'};
 try{
 const {tasks,grs}=await api('work-files');
 const people=users.filter(u=>u.active&&u.role!=='warehouse');
 const form=user.is_admin?`<form class="s-tools">
 <label>${loc('Requested PDF','المستند المطلوب')}<select name="kind">${choices(Object.keys(kinds).map(k=>[k,loc(k,kinds[k])]))}</select></label>
 <label>${tr('po')}<input type="search" required name="po" list="s-orders" placeholder="${loc('PO number','رقم الأمر')}"><datalist id="s-orders"></datalist></label>
 <label hidden>GR<select name="source"></select></label>
 <label>${tr('assignTo')}<select name="assignee" required>${choices([['',loc('Select user','اختر المستخدم')],...people.map(x=>[x.username,x.username])])}</select></label>
 <button class="primary">${loc('Assign','تكليف')}</button></form>`:'';
 const file=(id,title)=>id?`<a class="button secondary" href="/api/documents/${id}">${title}</a>`:'';
 h.innerHTML=releasePanel(loc('Document requests','طلبات المستندات'),'',form+tasks.map(t=>`<div class="s-job"><strong>${esc(t.number)}</strong><span>${loc(t.kind,kinds[t.kind])}</span><span>${esc(t.username)}</span><div class="s-tools">${file(t.source,'GR')}${file(t.output,'PDF')||(t.assignee===user.id?`<label class="button primary">${loc('Attach PDF','إرفاق ملف')}<input hidden type="file" accept=".pdf" data-task="${t.id}"></label>`:loc('Awaiting file','بانتظار الملف'))}</div></div>`).join(''));
 const f=h.querySelector('form');
 if(f){
 const {kind,po,source,assignee}=f.elements;
 const find=()=>data.pos.find(p=>p.number===po.value.trim());
 const update=()=>{
 const final=kind.value==='Final invoice';
 source.closest('label').hidden=!final;source.required=final;
 source.innerHTML=choices([['',loc('Select GR','اختر الإشعار')],...grs.filter(g=>g.po_id===find()?.id).map(g=>[g.id,g.gr||g.filename])]);
 };
 kind.onchange=()=>{
 f.querySelector('datalist').innerHTML=data.pos.filter(p=>kind.value!=='Final invoice'||grs.some(g=>g.po_id===p.id)).map(p=>'<option value="'+esc(p.number)+'"></option>').join('');
 update()
 };
 po.oninput=update;kind.onchange();
 f.onsubmit=async e=>{
 e.preventDefault();
 if(!find())return toast(loc('Select a valid PO','اختر أمر شراء صحيح'));
 try{await api('work-files','POST',{po:find().id,assignee:assignee.value,kind:kind.value,source:kind.value==='Final invoice'?+source.value:null});loadWork()}catch(e){toast(e.message)}
 }
 }
 for(const input of h.querySelectorAll('[data-task]'))input.onchange=async()=>{
 const fd=new FormData();fd.append('file',input.files[0]);
 try{await api('work-files/'+input.dataset.task,'POST',fd);await refresh()}catch(e){toast(e.message)}
 }
 }catch(e){h.textContent=e.message}
}

// Keep the export language aligned with the current interface.
document.addEventListener('click',e=>{
 const link=e.target.closest('a[href^="/api/"]');
 if(!link)return;
 const url=new URL(link.href);
 if(!['/api/export/masterlist.xlsx','/api/reports/received.xlsx','/api/shortages.xlsx','/api/payment-advice/reports/collections.xlsx','/api/problems-export','/api/reports/workbook.xlsx'].includes(url.pathname))return;
 url.searchParams.set('ar',lang==='ar');link.href=url.href
},true);
mergeForm=function(){
 return releasePanel(tr('mergePDF'),'',`<form class="s-merge" onsubmit="mergePDFs(event)">
 <label>${loc('Choose 2 to 50 PDFs in the order you want them merged','اختر من ملفين إلى ٥٠ ملفاً حسب ترتيب الدمج')}
 <input type="file" name="files" accept=".pdf" required multiple onchange="mergeList(this)"></label>
 <ol></ol><button class="primary" disabled>${tr('mergePDF')}</button></form>`)
};
function mergeList(input){
 const files=[...input.files],list=input.form.querySelector('ol');
 input.form.querySelector('button.primary').disabled=files.length<2||files.length>50;
 list.innerHTML=files.map((f,i)=>`<li><bdi>${esc(f.name)}</bdi> <button type="button" class="secondary" ${i?'':'disabled'}>${loc('Move up','تحريك لأعلى')}</button> <button type="button" class="secondary">${loc('Remove','إزالة')}</button></li>`).join('');
 list.querySelectorAll('button').forEach((button,index)=>button.onclick=()=>{
 const i=Math.floor(index/2);
 if(index%2)files.splice(i,1);else [files[i-1],files[i]]=[files[i],files[i-1]];
 const dt=new DataTransfer();files.forEach(f=>dt.items.add(f));input.files=dt.files;mergeList(input)
 })
}
async function attachBooking(input,id){
 const body=new FormData();body.append('file',input.files[0]);
 try{
 const doc=await api('shipment-booking/'+id+'/attachment','POST',body);
 document.querySelector('form[oninput="describeBooking(this)"] .primary').disabled=false;
 input.closest('label').outerHTML=`<a class="button secondary" href="/api/documents/${doc}">${tr('download')}</a>`
 }catch(e){input.value='';toast(e.message)}
}
