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
async function drawWeek(week='',live=false){
 const host=document.querySelector('#s-report');if(!host)return;
 const q=new URLSearchParams({ar:lang==='ar',live});if(week)q.set('week',week);
 host.innerHTML='<progress></progress>';
 try{
 const r=await api('reports/weekly?'+q);
 q.set('week',r.start);
 const tabs=Object.entries(r.tables);
 host.innerHTML=releasePanel(loc('Weekly operations','العمليات الأسبوعية'),
 `<input type="date" value="${r.start}" onchange="drawWeek(this.value)"><select onchange="drawWeek(this.value)"><option value="">${loc('Archive','الأرشيف')}</option>${r.archive.map(w=>'<option>'+w+'</option>').join('')}</select><button class="secondary" onclick="drawWeek('${r.start}',true)">${loc('Recalculate','إعادة الحساب')}</button><a class="button secondary" href="/api/reports/weekly.xlsx?${q}">Excel</a><button class="primary" onclick="window.print()">PDF</button>`,
 `<div class="s-banner"><strong>SIAL MEDICAL</strong><bdi>${r.start} — ${r.end}</bdi><span>${r.saved?loc('Archived','مؤرشف'):loc('Live','مباشر')}</span></div>
 <div class="s-kpis">${tabs[0][1].slice(1).map(([k,v])=>`<div><span>${esc(k)}</span><strong>${v.toLocaleString('en-US',{minimumFractionDigits:/SAR|ريال/.test(k)?2:0})}</strong></div>`).join('')}</div>
 <p>${loc('Saudi time · Delivery date, GR posting date and PO issue date. Missing prices are excluded from value.','بتوقيت السعودية · تاريخ التسليم وقيد الاستلام وإصدار الأمر. القيم لا تشمل الأسعار المفقودة.')}</p>`+
 tabs.slice(1).map(([title,[head,...rows]])=>'<h3>'+esc(title)+'</h3>'+releaseTable(head,rows)).join(''))
 }catch(e){host.textContent=e.message}
}
const releaseShell=shell;
shell=function(content,...args){
 if(view==='inventory')content=releasePanel(loc('Physical stock','الرصيد الفعلي'),stockLink()+(isOwner()?`<label class="button primary">${loc('Compare Odoo','مقارنة أودو')}<input type="file" hidden accept=".xlsx" onchange="compareOdoo(this)"></label>`:''),'<div id="s-compare"></div>')+content;
 const work=['studio','tasks'].includes(view)&&user?.role!=='warehouse';
 if(work)content='<div id="s-work"></div>'+content;
 releaseShell(content,...args);
 if(work)loadWork();
};
async function compareOdoo(input){
 const h=document.querySelector('#s-compare'),f=new FormData();f.append('file',input.files[0]);input.value='';
 h.innerHTML='<progress></progress>';
 try{
 const r=await api('odoo','POST',f);
 const rows=r.rows.map(x=>[x.item,x.batch,x.mfg,x.expiry,x.old,x.qty,x.qty==null?'—':x.qty-(x.old||0),x.reserved,x.state]);
 const columns=lang==='ar'?['الصنف','الدفعة','الإنتاج','الانتهاء','سيال','أودو','الفرق','المحجوز','الحالة']:['Item','Batch','Mfg','Expiry','Sial','Odoo','Change','Booked','Status'];
 const states={'New batch':'دفعة جديدة',Change:'تعديل',Match:'مطابق','Missing in Odoo':'غير موجود في أودو','Unknown item':'صنف غير معروف','Below reserved':'أقل من المحجوز','Date conflict':'تعارض التواريخ'};
 if(lang==='ar')rows.forEach(x=>x[8]=states[x[8]]);
 h.innerHTML=`<div class="s-tools"><strong>Zarys · ${rows.length}</strong><button class="secondary">${loc('Select eligible','تحديد المتاح')}</button><button class="primary">${loc('Approve selected','اعتماد المحدد')}</button><button class="secondary">Excel</button><button class="secondary">${loc('Dismiss','إغلاق')}</button></div>`+releaseTable(['',...columns],rows.map(x=>['',...x]));
 h.querySelectorAll('tbody tr').forEach((tr,i)=>{if(['New batch','Change'].includes(r.rows[i].state))tr.cells[0].innerHTML=`<input type="checkbox" aria-label="${i+1}" value="${i}">`});
 const [all,approve,exportBtn,close]=h.querySelectorAll('button');
 all.onclick=()=>h.querySelectorAll('input').forEach(x=>x.checked=true);
 close.onclick=()=>h.replaceChildren();
 exportBtn.onclick=()=>workbook('Sial-Odoo',[columns,...rows]);
 approve.onclick=async()=>{
 const ids=[...h.querySelectorAll('input:checked')].map(x=>Number(x.value));
 if(!ids.length||!confirm(loc('Change physical stock for selected batches? ','تحديث الرصيد الفعلي للدفعات المحددة؟ ')+ids.length))return;
 try{await api('odoo/'+r.token,'POST',ids);await refresh();toast(loc('Inventory updated','تم تحديث المخزون'))}catch(e){toast(e.message)}
 }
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
