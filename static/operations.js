'use strict';
const loc=(en,ar)=>{window.rememberPair?.(en,ar);return bilingual(en,ar)};
function orderLink(id){
 const p=data.pos.find(x=>x.id===id);
 return p?`<button class="po-link" onclick="openPO(${p.id})">${esc(p.number)}</button>`:'';
}
function caseActions(p){
 const closed=p.status==='resolved';
 const due=p.followup&&p.followup<=data.today&&!closed;
 return `<div class="op-actions">
 ${orderLink(p.po_id)}
 ${p.ticket?`<a class="button secondary" rel="noopener" target="_blank" href="https://sada.nupco.com/tickets/${p.ticket}">SADA #${p.ticket}</a>
 <span class="pill ${due?'warn':''}">${loc('Follow up','المتابعة')} ${p.followup}</span>`:!closed?`<button class="secondary" onclick="ticketDialog(${p.id})">${loc('Link ticket','ربط تذكرة')}</button>`:''}
 ${p.gr?'GR '+p.gr:''}
 ${!closed&&(p.received_gr||p.source_key?.startsWith('advice:')&&p.impact===0)?`<strong>${loc('Evidence matched. Review for closure.','الدليل مطابق، راجع للإغلاق')}</strong>`:''}
 <button class="primary" onclick="changeCase(${p.id})">${closed?loc('Reopen','إعادة فتح'):loc('Resolve','حل المشكلة')}</button></div>`;
}
async function changeCase(id){
 const p=problemData.problems.find(p=>p.id===id);
 const status=p.status==='resolved'?'open':'resolved';
 try{
  await api('problems/'+id,'PUT',{...p,status});
  await loadProblemSummary();render();
 }catch(e){toast(e.message)}
}
function ticketForm(x={},rid='',pid=''){
 return `<form class="op-form" onsubmit="saveTicket(event)">
 ${field('ticket',loc('Ticket number or link','رقم التذكرة أو الرابط'),'text',`required value="${esc(x.ticket||'')}"`)}
 ${field('po',tr('po'),'text',`required value="${esc(x.po||'')}"`)}
 ${field('gr',loc('Missing GR','رقم الاستلام المفقود'),'text',`value="${esc(x.gr||'')}"`)}
 ${field('submitted',loc('Submitted','تاريخ الإرسال'),'date','required')}
 ${field('followup',loc('Follow up','المتابعة'),'date','required')}
 ${field('remarks',loc('Problem','المشكلة'),'text',`required value="${esc(x.remarks||(x.gr?loc('Missing GR','مستند استلام مفقود'):''))}"`)}
 <input name="review" type="hidden" value="${rid}"><input name="problem" type="hidden" value="${pid}">
 <button class="primary">${tr('save')}</button><span role="alert"></span></form>`;
}
function ticketDialog(id){
 const p=problemData.problems.find(p=>p.id===id);
 workspaceDialog('SADA',ticketForm({po:p?.po_number,remarks:p?.remarks},'',id));
}
async function saveTicket(e){
 e.preventDefault();const f=e.target,v=Object.fromEntries(new FormData(f));
 for(const key of ['review','problem'])if(!v[key])delete v[key];
 try{
  await api('problems/sada/link','POST',v);
  f.closest('dialog')?.close();
  if(v.review){follow.completeUpload(+v.review);uploadCurrent=null}
  await refresh();toast(loc('Ticket linked','تم ربط التذكرة'));
 }catch(error){f.querySelector('[role=alert]').textContent=error.message}
}
const sar=n=>(n/100).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
async function specialReview(r){
 const el=document.getElementById('upload-review');
 if(!el)return;
 el.innerHTML=`<section class="card"><h3>${esc(r.filename)}</h3>
 <a href="/api/uploads/${r.id}/source" target="_blank" rel="noopener">${loc('Original file','الملف الأصلي')}</a>
 <div id="special-body" aria-live="polite">…</div></section>`;
 el.scrollIntoView();const target=el.querySelector('#special-body');
 try{
  if(r.kind==='SADA'){
   target.innerHTML=ticketForm(await api('uploads/special/'+r.id+'/fields'),r.id);return;
  }
  await excelAdvice(target,r);
 }catch(e){target.textContent=e.message}
}
async function confirmDeposit(batch){
 const when=prompt(loc('Confirm deposit for this entire advice batch. Enter bank date YYYY-MM-DD','تأكيد إيداع كامل الدفعة. أدخل تاريخ البنك YYYY-MM-DD'));
 if(!when)return;
 try{await api('payment-advice/bank/'+batch+'?when='+encodeURIComponent(when),'POST',{});await refresh();showLedger()}catch(e){toast(e.message)}
}
async function deduction(pid,invoice){
 const amount=prompt(loc('Total approved deduction in SAR','إجمالي الخصم المعتمد بالريال'));
 if(!amount)return;
 const reason=prompt(loc('Reason','السبب'));if(!reason)return;
 try{await api('payment-advice/adjust/'+pid+'/'+invoice,'POST',{amount,reason});await refresh();showLedger()}catch(e){toast(e.message)}
}
function showLedger(){
 if(view!=='control')go('control');
 const el=document.querySelector('#ledger');if(el){el.open=true;el.scrollIntoView()}
}
async function ledgerPanel(host,pid){
 if(!host||!can('accounting_edit'))return;
 try{
 const lines=(await api('payment-advice/ledger/list')).filter(x=>!pid||x.po_id===pid);
 if(!host.isConnected)return;
 const groups=new Map(),months=new Map();
 let bank=0,total=0,short=0,discount=0;
 for(const x of lines){
  const key=x.po_id+'/'+x.invoice_no;
  if(!groups.has(key))groups.set(key,{...x,paid:0,rows:[]});
  const g=groups.get(key);g.paid+=x.cents;total+=x.cents;g.rows.push(x);
  if(x.bank_date){bank+=x.cents;const m=x.bank_date.slice(0,7);months.set(m,(months.get(m)||0)+x.cents)}
 }
 const records=[...groups.values()].map(g=>{
  const gap=g.due==null?null:g.due-g.adjustment-g.paid;
  short+=Math.max(0,gap||0);discount+=g.adjustment||0;
  const state=gap==null?loc('Unverified','غير متحقق'):gap>0?loc('Partially paid','مدفوعة جزئياً'):gap<0?loc('Overpaid','دفع زائد'):loc('Paid','مدفوعة');
  const issued=g.issued?.split(/[./]/).reverse().join('-');
  const days=issued?Math.floor((Date.parse(data.today)-Date.parse(issued))/86400000):null;
  return {...g,gap,state,days};
 });
 const labels=[loc('Advice','الإشعارات'),loc('Bank confirmed','المؤكد بنكياً'),loc('Shortfall','الفروقات المستحقة'),loc('Deductions','الخصومات')];
 host.innerHTML=`<div class="op-totals">${[total,bank,short,discount].map((n,i)=>`<div>${labels[i]}<strong>${sar(n)} SAR</strong></div>`).join('')}</div>
 ${pid?`<p>${loc('Payment progress','مراحل الدفع')} · ${loc('Invoice','فاتورة')} → ${loc('Advice','إشعار')} → ${loc('Bank','البنك')} <progress max="${total||1}" value="${bank}"></progress></p>`:''}
 <div class="op-actions"><input type="search" placeholder="${loc('PO or invoice','الأمر أو الفاتورة')}"><label><input type="checkbox"> ${loc('Discrepancies','الفروقات')}</label><a class="secondary" href="/api/payment-advice/reports/collections.xlsx${pid?'?po_id='+pid:''}">Excel</a></div>
 <div class="op-scroll"><table><thead><tr>${[tr('po'),tr('invoice'),loc('Payable','المستحق'),labels[0],loc('Gap','الفرق'),tr('status'),loc('Age in days','العمر بالأيام')].map(k=>'<th>'+k+'</th>').join('')}</tr></thead>
 <tbody>${records.map(g=>`<tr><td>${orderLink(g.po_id)}</td><td><details><summary>${g.invoice_no}</summary>
 ${g.rows.map(x=>`<p>${esc(x.reference||'')} · ${x.payment_doc} · ${sar(x.cents)} · ${esc(x.posting||'')}
 ${x.review?`<a href="/api/payment-advice/source/${x.review}">${tr('download')}</a> ${x.bank_date||`<button class="secondary" onclick="confirmDeposit(${x.batch_id})">${loc('Confirm batch','تأكيد الدفعة')}</button>`}`:''}</p>`).join('')}
 ${g.adjustment?sar(g.adjustment)+' '+esc(g.reason):''}
 ${user.is_admin&&g.due?`<button class="secondary" onclick="deduction(${g.po_id},'${g.invoice_no}')">${loc('Deduction','خصم')}</button>`:''}</details></td>
 <td>${g.due?sar(g.due-g.adjustment):'—'}</td><td>${sar(g.paid)}</td><td>${g.gap==null?'—':sar(g.gap)}</td><td><span class="pill ${g.gap?'warn':''}">${g.state}</span></td><td>${g.gap>0?g.days??'—':'—'}</td></tr>`).join('')}</tbody></table></div>
 <div class="op-actions">${[...months].sort().map(([m,n])=>`<span>${m} · ${sar(n)} SAR</span>`).join('')}</div>`;
 const [search,only]=host.querySelectorAll('input');
 host.oninput=()=>host.querySelectorAll('tbody tr').forEach((row,i)=>{const g=records[i];row.hidden=!!((only.checked&&!g.gap)||![g.number,g.invoice_no].some(k=>k.includes(search.value)))});
 }catch(e){host.textContent=e.message}
}

loadUploadHistory=async function(){
 const host=document.querySelector('#upload-history');
 if(!host)return;
 try{
  const list=(await api('uploads?pending=true')).filter(r=>r.state!=='completed'&&!follow.activeIds().includes(r.id));
  host.closest('details').hidden=!list.length;
  host.innerHTML=list.map(r=>`<div class="op-actions"><bdi>${esc(r.filename)}</bdi><span class="pill">${esc(r.kind)}</span>${orderLink(r.po_id)}
   <button class="secondary" onclick="reopenUpload(${r.id})">${loc('Review','مراجعة')}</button>
   <button class="secondary" onclick="removeUpload(${r.id})">${loc('Remove','إزالة')}</button></div>`).join('');
 }catch(e){host.textContent=e.message}
};
function documentArchive(){
 const docs=data.documents||[];
 const orders=new Map(data.pos.map(p=>[p.id,p.number]));
 return `<section class="card op-library"><input type="search" aria-label="${tr('search')}" placeholder="${loc('Search by PO, file or type','بحث بالأمر أو الملف أو النوع')}" oninput="filterDocs(this)">
 ${docs.map(d=>`<div class="op-actions" data-search="${esc([orders.get(d.po_id),d.filename,d.document_type].join(' ').toLowerCase())}">
 ${orderLink(d.po_id)}<span class="pill">${esc(d.document_type)}</span><bdi>${esc(d.filename)}</bdi>
 <a class="button secondary" href="/api/documents/${d.id}/view" target="_blank" rel="noopener">${loc('View','عرض')}</a>
 <a class="button secondary" href="/api/documents/${d.id}">${tr('download')}</a></div>`).join('')||tr('noRows')}</section>`;
}
function filterDocs(el){
 for(const row of el.parentNode.querySelectorAll('[data-search]'))row.hidden=!row.dataset.search.includes(el.value.trim().toLowerCase())
}
function uploadTabs(){
 const entries=[];
 if(['imports_apply','pos_edit','invoice_edit','accounting_edit'].some(can))entries.push(['imports',loc('Inbox','الوارد')]);
 if(['pos_view','pos_edit','invoice_edit','reports_view'].some(can))entries.push(['shipments',loc('Shipments','الشحنات')]);
 if(can('pos_edit'))entries.push(['library',loc('Archive','الأرشيف')]);
 entries.push(['runs',loc('Upload reports','تقارير الرفع')]);
 return tabs(entries,view,'go')
}
let reportSection='library';
function switchReport(k){if(k==='outstanding')return go(k);travel(()=>{reportSection=k;reportView();scrollTo(0,0)})}
const previousReports=reportView;
reportView=function(){
 if(reportSection==='weekly'&&!policy().weekly)reportSection='library';
 if(reportSection==='library'){
  const entries=[
    ['weekly','file-text','Weekly summary','الملخص الأسبوعي','Problems, next steps and highlights','المشكلات والخطوات القادمة والإنجازات'],
    ['outstanding','clock','Outstanding quantities','الكميات المتبقية','By due date and region','حسب التاريخ والمنطقة'],
    ['orders','files','Purchase orders','أوامر الشراء','New orders, values and master list','الأوامر الجديدة والقيم والقائمة الكاملة'],
    ['deliveries','truck','Deliveries','التسليم','Booking and delivery schedules','الحجز وجداول التسليم'],
    ['overview','chart-column','Demand','الطلب','Items and regions','الأصناف والمناطق'],
    ['inventory','warehouse','Inventory','المخزون','Stock by item and batch','المخزون حسب الصنف والدفعة'],
    ['payments','wallet','Payments','المدفوعات','Invoices and collections','الفواتير والتحصيل'],
    ['team','users','Performance','الأداء','Daily operations','العمليات اليومية']
  ];
  return shell('<div class="library4">'+entries.filter(([k])=>k!=='weekly'||policy().weekly).filter(([k])=>!['weekly','payments'].includes(k)||can('accounting_edit')).map(([k,icon,en,ar,desc,description])=>`<button onclick="switchReport('${k}')"><i data-lucide="${icon}"></i><strong>${loc(en,ar)}</strong><span>${loc(desc,description)}</span></button>`).join('')+'</div>',tr('reports'))
 }
 previousReports();
 const tools=document.querySelector('.report-tools');
 if(!tools)return;
 const main=tools.closest('main'),received=tools.previousElementSibling;
 const entries=[['outstanding',loc('Outstanding','المتبقي')],['overview',loc('Overview','نظرة عامة')],['deliveries',loc('Deliveries','التسليم')],...(policy().weekly&&can('accounting_edit')?[['weekly',loc('Weekly','الأسبوعي')]]:[]),['orders',loc('Orders','الأوامر')],['inventory',tr('inventory')],['payments',loc('Payments','المدفوعات')],['team',loc('Performance','الأداء')]];
 main.querySelector('.page-title').insertAdjacentHTML('afterend',tabs([['library',loc('All reports','كل التقارير')],...entries.filter(([k])=>k===reportSection)],reportSection,'switchReport'));
 for(const el of main.children){
  if(el.matches('.page-title,.workspace-tabs,.op-nav'))continue;
  let tab=el.matches('.studio,.schedule-builder')?'deliveries':(el===received||el===tools)?'orders':el.matches('.daily-report')?'team':el.matches('.report-finance')?'payments':el.matches('.report-items')?'overview':'overview';
  el.hidden=tab!==reportSection;
  if(!el.hidden&&el.matches('.report-items,.report-finance'))el.open=true;
 }
 if(['inventory','weekly'].includes(reportSection))releaseReport(main,reportSection);
 if(reportSection==='payments'&&can('accounting_edit')){
  main.insertAdjacentHTML('beforeend','<section id="cash" class="card"></section>');ledgerPanel(main.querySelector('#cash'))
 }
};
const baseOperationsShell=shell;
shell=function(content,title,subtitle){
 const uploads=['imports','library','shipments','runs'].includes(view);
 if(uploads&&view!=='imports')content=uploadTabs()+content;
 if(view==='inventory')content=pickPanel()+content;
 if(view==='open'&&selectedPO&&can('accounting_edit'))content+=`<details class="card" id="ledger"><summary>${loc('Payment history','سجل الدفعات')}</summary><section></section></details>`;
 if(view==='control'&&user.role!=='warehouse'){
  const open=problemData.problems.filter(p=>p.status!=='resolved');
  const reminders=open.filter(p=>p.followup&&p.followup<=data.today);
  const cases=can('issue_edit')?`<details id="cases" class="card" ${problemFilter?'open':''}><summary>${loc('Problems','المشكلات')} · ${open.length} <span class="pill">${loc('Follow up','للمتابعة')} ${reminders.length}</span></summary>
  <div class="op-actions"><button class="primary" onclick="ticketDialog()">${loc('Add ticket','إضافة تذكرة')}</button></div>${casePanel()}</details>`:'';
  const financial=can('accounting_edit')?`<details id="ledger" class="card"><summary>${loc('Collections','التحصيل')}</summary><section></section></details>`:'';
  content=cases+financial+content;
 }
 baseOperationsShell(content,title,subtitle);
 if(uploads)document.querySelector('[data-nav=imports]')?.classList.add('active');
 const ledger=document.querySelector('#ledger');
 if(ledger)ledger.ontoggle=()=>{if(ledger.open)ledgerPanel(ledger.querySelector('section'),selectedPO)};
 const main=document.querySelector('main.main');
 if(main&&user&&user.role!=='warehouse'){
  main.querySelector('.page-title')?.insertAdjacentHTML('beforeend',`<div class="op-nav">
  <button class="secondary" aria-label="${loc('Back','رجوع')}" onclick="history.back()" ${!history.state?.depth?'disabled':''}>${lang==='ar'?'→':'←'}</button>
  <button class="secondary" onclick="go('control')">${loc('Home','الرئيسية')}</button>
  <button class="secondary" aria-label="${loc('Forward','التالي')}" onclick="history.forward()">${lang==='ar'?'←':'→'}</button></div>`);
 }
};
const baseOpRender=render;
render=function(){
 if(user&&view==='library'&&can('pos_edit'))return shell(documentArchive(),tr('imports'));
 return baseOpRender();
};
const route=()=>({view,selectedPO,regionFilter,poFilter,poSearch,searchAll,openProblemsOnly,priorityTab,priorityRegion,reportSection,inventoryPage,inventorySelected,filter:follow.currentFilter(),y:scrollY});
function routeUrl(){return selectedPO?'#po/'+selectedPO:'#'+view}
function snapshot(){
 if(user&&history.state?.sial)history.replaceState({...history.state,...route()},'');
}
let navigating=false;
function travel(fn){
 if(navigating)return fn();
 snapshot();const depth=(history.state?.depth||0)+1;
 navigating=true;
 try{
  history.pushState({sial:true,depth},'');
  fn();history.replaceState({sial:true,depth,...route(),y:0},'',routeUrl());
 }finally{navigating=false}
}
const opGo=go,opOpen=openPO;
go=k=>travel(()=>{if(k==='reports')reportSection='library';opGo(k)});
openPO=id=>travel(()=>opOpen(id));
returnFromPO=()=>history.state?.depth?history.back():go(poReturnView||'open');
window.addEventListener('popstate',e=>{
 const s=e.state;
 if(!s?.sial||!user)return;
 ({view,selectedPO,regionFilter,poFilter,poSearch,searchAll,openProblemsOnly,priorityTab,priorityRegion,reportSection,inventoryPage,inventorySelected}=s);
 follow.restoreFilter(s.filter);render();
 requestAnimationFrame(()=>scrollTo(0,s.y||0))
});
let firstPage=true;
const opRefresh=refresh;
refresh=async function(){
 await opRefresh();
 if(!user||!firstPage)return;
 firstPage=false;
 const id=Number(location.hash.match(/^#po\/(\d+)$/)?.[1]);
 if(id&&data.pos?.some(p=>p.id===id)&&user.role!=='warehouse')opOpen(id);
 history.replaceState({sial:true,depth:0,...route()},'',routeUrl());
};
let dirtyForm;
document.addEventListener('input',e=>{
 if(e.target.form&&e.target.type!=='search')dirtyForm=e.target.form;
});
window.addEventListener('beforeunload',e=>{
 if(dirtyForm?.isConnected){e.preventDefault();e.returnValue=''}
});
