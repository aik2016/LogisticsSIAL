'use strict';
Object.assign(EN,{nup:'NUPCO Uploads',mail:'Email Center',runs:'Upload reports',outstanding:'Outstanding quantities'});
Object.assign(AR,{nup:'ملفات نوبكو',mail:'مركز البريد',runs:'تقارير الرفع',outstanding:'الكميات المتبقية'});
Object.assign(NAV_ICONS,{nup:'files',mail:'mail'});
const hub=(()=>{
const t=loc, e=x=>esc(String(x??'')), num=x=>Number(x).toLocaleString('en-US',{maximumFractionDigits:4});
const arabic={Orders:'الأوامر',Invoices:'الفواتير',Receipts:'الاستلام',Inventory:'المخزون',Accounts:'كشف الحساب',MGR:'تفاصيل الفوترة',Mail:'البريد',All:'الكل',Ready:'جاهز',Review:'مراجعة',Reference:'مرجع',Match:'مطابق',Difference:'فرق',Recorded:'مسجل','Missing line':'بند غير موجود',Changed:'تغير',New:'جديد',Same:'ثابت',Baseline:'أول تقرير',Ambiguous:'غير واضح',Approve:'اعتماد',Reject:'رفض',Later:'لاحقًا',Investigate:'تحقيق',Ignore:'تجاهل',Verified:'تم التحقق',PO:'أمر الشراء',Region:'المنطقة',Destination:'الوجهة',Line:'البند',SKU:'الصنف',Due:'الاستحقاق',Outstanding:'المتبقي',Ordered:'المطلوب',Reserved:'المحجوز',Price:'السعر',Amount:'القيمة',Available:'المتوفر',Incoming:'الوارد',Shortage:'العجز',Event:'العملية',Change:'التغيير',Before:'السابق',After:'الحالي',Invoice:'الفاتورة',Quantity:'الكمية',Batch:'الدفعة',Expiry:'الصلاحية',Delivery:'التسليم',Boxes:'الكراتين',Pallets:'الطبليات',Mfg:'الإنتاج',Posting:'القيد',Applied:'الكمية المسجلة',Balance:'قيمة المتبقي',File:'الملف',State:'الحالة',Reason:'السبب',Approved:'معتمد',Failed:'تعذر التنفيذ',Duplicate:'مكرر',Evidence:'إثبات فقط',Revision:'تعديل',Payment:'دفعة',Actor:'المستخدم',Time:'الوقت',Source:'المصدر',Decision:'القرار',Pending:'معلق',Previous:'السابق',Current:'الحالي',Details:'التفاصيل',Note:'ملاحظة',Submitted:'تم التقديم',Rejected:'مرفوض',Subject:'الموضوع',Sender:'المرسل',Suggestion:'الإجراء المقترح',Body:'النص',Date:'التاريخ',Attachments:'المرفقات',Count:'العدد',Status:'الحالة',Value:'القيمة',Total:'المجموع',Day:'اليوم'};
Object.assign(arabic,{'Missing PO':'أمر غير موجود','Completed':'مكتمل','Rejected by SAP':'مرفوض في ساب','Invalid quantity':'كمية غير صالحة','Closed in Sial':'مغلق في سيال','Below reserved quantity':'أقل من المحجوز','Split schedule':'عدة مواعيد تسليم','Check single unit':'تحقق من الكمية المفردة','Duplicate SAP line':'بند مكرر في ساب','Incomplete reference':'مرجع ناقص','Needs attention':'يتطلب المتابعة'});
const label=x=>x==='MGR'?t('Invoice details','تفاصيل الفوترة'):lang==='ar'&&Object.hasOwn(arabic,x)?arabic[x]:x;
let sheets=[],lib,items=[],key=0,kind='All',filter='All',lines=[],focusId=0;
const root=()=>document.getElementById('hub');
const btn=(title,fn,cls='secondary')=>`<button type="button" class="${cls}" onclick="hub.${e(fn)}">${e(title)}</button>`;
const tools=()=>`<div class="hbar">${btn('Excel','excel()','primary')}${btn('PDF','print()')}${btn(t('Image','صورة'),'image()')}</div>`;
const section=(title,body,actions='')=>`<section class="hpanel"><header><h3>${e(title)}</h3>${actions}</header>${body}</section>`;
const stats=pairs=>`<div class="hstats">${pairs.map(([a,b])=>`<div><span>${e(label(a))}</span><strong dir="auto">${e(b)}</strong></div>`).join('')}</div>`;
const table=(headers,rows)=>`<div class="hscroll"><table><thead><tr>${headers.map(x=>'<th>'+e(label(x))+'</th>').join('')}</tr></thead><tbody>${rows.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')}</tbody></table>${rows.length?'':'<p>'+t('No matching records','لا توجد نتائج')+'</p>'}</div>`;
const cell=x=>`<bdi>${e(typeof x==='number'?num(x):x??'—')}</bdi>`;
function sheet(name,rows,preview=true){
 if(!rows.length)return '';
 const keys=[...new Set(rows.flatMap(Object.keys))],values=rows.map(r=>keys.map(k=>r[k]??''));
 sheets.push({name,headers:[2],tables:[[[name],keys.map(label),...values]],rtl:lang==='ar'});
 if(!preview)return;
 return section(name,table(keys,values.map(r=>r.map(cell))))
}
function options(list){return list.map(x=>`<option value="${e(x)}">${e(x)}</option>`).join('')}
const base=render;
render=function(){
 if(!user||!['runs','outstanding','nup','mail'].includes(view))return base();
 sheets=[];shell('<div id="hub"><progress></progress></div>',tr(view));
 start(root()).catch(err=>{if(root())root().textContent=err.message})
};
async function start(host){
 if(view==='outstanding'){
   const orders=new Map(data.pos.filter(p=>p.is_pending).map(p=>[p.id,p]));
   lines=data.lines.filter(l=>orders.has(l.po_id)&&l.outstanding_qty>0).map(l=>({
     region:orders.get(l.po_id).region||t('Unassigned','غير محدد'),sku:l.item_code,qty:l.outstanding_qty,due:l.due_date||''
   }));
   const months=[...new Set(lines.map(x=>x.due.slice(0,7)).filter(Boolean))].sort();
   const month=m=>new Date(m+'-01T12:00:00').toLocaleDateString(lang==='ar'?'ar-SA-u-ca-gregory':'en-US',{month:'long',year:'numeric'});
   const regions=[...new Set(lines.map(x=>x.region))].sort();
   host.innerHTML=`<form class="hpanel" id="quantities"><div class="hbar">
    <label>${t('Due period','فترة الاستحقاق')}<select name="period">
    <option value="soon">${t('Due within 14 days','خلال ١٤ يوماً')}</option>
    <option value="late">${t('Overdue','متأخر')}</option>
    ${months.map(m=>'<option value="'+m+'">'+month(m)+'</option>').join('')}
    <option value="custom">${t('Custom range','فترة مخصصة')}</option></select></label>
    <label hidden>${t('From','من')}<input type="date" name="start"></label><label hidden>${t('To','إلى')}<input type="date" name="end"></label>
    ${tools()}</div><div class="regions12"><label><input type="checkbox" name="all" checked>${t('All regions','كل المناطق')}</label>
    ${regions.map(x=>'<label><input type="checkbox" name="region" value="'+e(x)+'">'+e(x)+'</label>').join('')}</div></form><div id="output"></div>`;
   host.querySelector('form').onchange=quantities;quantities();return
 }
 if(view==='runs'){
   const list=await api('uploads/runs/list');
   host.innerHTML=section(t('Session archive','أرشيف عمليات الرفع'),`<div class="hbar"><input type="search" placeholder="${t('Session, date or user','الرقم أو التاريخ أو المستخدم')}" oninput="hub.search(this)"><input type="date" value="${data.today}" id="rday">${btn(t('Daily report','تقرير يومي'),'run(0)')}</div>`+
   table(['#','Time','Actor','File',t('Files','الملفات'),''],list.map(x=>[x.id,cell(x.created+' UTC'),cell(x.actor),cell(x.names),x.count,btn(t('View','عرض'),'run('+x.id+')')])))+'<div id="output"></div>';
   if(list.length)await run(list[0].id,false);return
 }
 lib=await api('reference');
 if(host!==root())return;
 if(view==='mail')kind='Mail';else if(kind==='Mail')kind='All';
 const selected=lib.files.find(x=>x.id===focusId&&((x.kind==='Mail')===(view==='mail')));
 focusId=0;library(selected)
}
function quantities(event){
 const form=root().querySelector('#quantities'),f=form.elements,period=f.period.value;
 const boxes=[...form.querySelectorAll('[name=region]')];
 if(event?.target===f.all)boxes.forEach(b=>b.checked=false);
 const picked=boxes.filter(b=>b.checked).map(b=>b.value);
 f.all.checked=!picked.length;
 for(const x of [f.start,f.end])x.parentNode.hidden=period!=='custom';
 const today=data.today,cutoff=new Date(Date.parse(today)+14*86400000).toISOString().slice(0,10);
 const range=period==='custom'?[f.start.value,f.end.value]:period==='soon'?[today,cutoff]:null;
 const grouped=new Map();
 for(const {region,sku,qty,due} of lines){
  if(!due||picked.length&&!picked.includes(region))continue;
  if(range?(!range[0]||!range[1]||due<range[0]||due>range[1]):period==='late'?due>=today:due.slice(0,7)!==period)continue;
  if(!grouped.has(region))grouped.set(region,new Map());
  const items=grouped.get(region);items.set(sku,(items.get(sku)||0)+qty)
 }
 const title=f.period.selectedOptions[0].textContent+(range?' · '+range.join(' – '):'');
 const rows=[...grouped].sort().flatMap(([r,m])=>[...m].sort().map(([sku,n])=>[r,sku,n]));
 const heads=[t('Region','المنطقة'),t('Item','الصنف'),t('Required qty (pcs)','الكمية المطلوبة (قطعة)')];
 sheets=rows.length?[{name:'Requirements',headers:[2],tables:[[[title],heads,...rows]],rtl:lang==='ar'}]:[];
 form.querySelectorAll('button').forEach(b=>b.disabled=!rows.length);
 root().querySelector('#output').innerHTML=section(title,rows.length?table(heads,rows.map(r=>r.map(cell))):t('No matching quantities','لا توجد كميات مطابقة'))
}
async function log(files,target,originals,cursor,reason){
 const list=[];
 for(const file of files){
  const rr=target.filter(x=>originals.get(x)===file||!originals.has(x)&&x.name===file.name);
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await file.arrayBuffer())),n=>n.toString(16).padStart(2,'0')).join('');
  list.push({cursor,digest,name:file.name,type:rr[0]?.type||(rr[0]?.asn?'ASN':''),state:rr.every(x=>x.duplicate||x.result?.kind==='duplicate')?'Duplicate':rr.some(x=>x.error)?'Failed':rr.some(x=>x.ref)?'Reference':rr.some(x=>x.result?.excluded?.length===x.lots?.length&&x.lots?.length)?'Rejected':'Pending',reason:rr.flatMap(x=>x.error||x.result?.issues?.map(reason)||[]).join(' · ')})
 }
 await api('uploads/runs/log','POST',list)
}
async function run(id,scroll=true){
 const runs=await api('uploads/runs/list?'+(id?'key='+id:'day='+document.querySelector('#rday').value));
 const files=runs.flatMap(r=>r.files.map(f=>({'#':r.id,Actor:r.actor,Time:r.created,File:f.name,State:label(f.state),Reason:f.reason,Source:f.type})));
 const details=runs.flatMap(r=>r.files.flatMap(f=>f.details.map(d=>({...d,File:f.name}))));
 const prep=new Map();
 for(const d of details.filter(d=>d.ASN)){
  const {Delivery,Region,Destination,SKU,Batch,Quantity}=d,k=JSON.stringify([Delivery,Region,Destination,SKU,Batch]);
  prep.set(k,{Delivery,Region,Destination,SKU,Batch,Quantity:(prep.get(k)?.Quantity||0)+Quantity})
 }
 sheets=[];
 const el=document.querySelector('#output');if(!el)return;
 sheet(t('Summary','الملخص'),['Approved','Pending','Duplicate','Failed','Rejected','Reference'].map(s=>({State:label(s),Count:files.filter(f=>f.State===label(s)).length})),false);
 el.innerHTML=section(id?'#'+id:t('Daily report','تقرير يومي'),stats(['Approved','Pending','Duplicate','Failed','Rejected','Reference'].map(s=>[s,files.filter(f=>f.State===label(s)).length])),tools())+sheet(t('Files','المستندات'),files)+[...new Set(details.map(d=>d.Event))].map(k=>sheet(label(k),details.filter(d=>d.Event===k))).join('')+sheet(t('Preparation','التحضير'),[...prep.values()]);
 desk6.exports(el,details,id?'Sial-'+id:document.querySelector('#rday').value);
 if(scroll)el.scrollIntoView({block:'start'})
}
function library(selected){
 const mail=view==='mail',files=lib.files.filter(x=>(x.kind==='Mail')===mail);
 const filtered=files.filter(x=>kind==='All'||x.kind===kind||kind==='Invoices'&&x.kind==='MGR');
 const nav=mail?`<form class="card hbar" id="titan"><strong>Titan</strong><span>${t('Read only · Review before applying','للقراءة فقط · راجع قبل الاعتماد')}</span><button class="primary">${t('Check mail','فحص البريد')}</button></form>`:
 `<div class="hbar">${['All','Orders','Invoices','Receipts','Accounts','Inventory'].map(k=>btn(label(k),"choose('"+k+"')",kind===k?'primary':'secondary')).join('')}${btn(t('Upload','رفع'),'upload()')}</div>`;
 root().innerHTML=nav+stats([[mail?label('Mail'):t('Reports','التقارير'),filtered.length],[t('Last import','آخر رفع'),filtered[0]?.stamp.slice(0,10)||'—'],[t('GRs awaiting submission','بانتظار الفوترة'),lib.waiting.length]])+
 '<div id="output"></div>'+section(t('Archive','الأرشيف'),`<input type="search" placeholder="${t('Search files','بحث في الملفات')}" oninput="hub.search(this)">`+
 table(['Source','File','Count','Time',''],filtered.map(x=>[cell(label(x.kind)),cell(x.name),x.n,cell(x.stamp+' UTC'),`<div class="hbar"><a href="/api/reference/${x.id}/file">${t('Original','الأصل')}</a>${btn(t('Review','مراجعة'),'inspect('+x.id+')')}</div>`])))+
 '<details class="hpanel"><summary>'+t('Decision history','سجل القرارات')+'</summary>'+table(['Source','#','Decision','Note','Actor','Time'],lib.history.map(x=>[x.source,x.idx+1,label(x.outcome),x.note,x.actor,x.stamp].map(cell)))+'</details>';
 if(!filtered.length){key=0;sheets=[]}
 if(mail){
  const placeholder=document.createElement('div');root().prepend(placeholder);
  api('mail/matches').then(list=>{
    if(!placeholder.isConnected)return;
    matches=list;
    if(list.length)placeholder.innerHTML=section(t('Matched confirmations','تأكيدات متطابقة'),table(['PO','GR','Invoice','NUPCO','Sial'],list.map(x=>[x.po,x.row.GR,x.row.Supplier_invoice_number,x.row.Invoice_number,x.local].map(cell))),btn(t('Approve matched ','اعتماد المطابق ')+list.length,'batchMail()','primary'))
  }).catch(err=>placeholder.textContent=err.message)
 }
 if(mail)document.querySelector('#titan').onsubmit=async ev=>{
  ev.preventDefault();const f=ev.target,values=Object.fromEntries(new FormData(f));f.querySelector('button').disabled=true;
  try{const r=await api('mail/sync','POST',values);toast(t('Imported ','تم استيراد ')+r.imported+' · '+label('Duplicate')+' '+r.duplicates+' · '+label('Failed')+' '+r.failed);if(view==='mail')render()}catch(ex){toast(ex.message)}finally{f.querySelector('button').disabled=false}
 };
 if(filtered.length)inspect(selected?.id||filtered[0].id,false).catch(err=>toast(err.message))
}
let last,shown=[],matches=[],limit=80;
async function inspect(id,scroll=true){
 key=id;const r=await api('reference/'+id);
 if(key!==id||!root()||!['nup','mail'].includes(view))return;
 limit=80;last=r;items=r.items;filter='All';
 const file=lib.files.find(x=>x.id===id);
 const host=document.querySelector('#output');
 if(file.kind==='Orders'){
  const states=[...new Set(items.map(x=>x.state))];
  host.innerHTML=section(file.name,`<p>${t('Compare remaining pieces by PO line. Only “Use SAP quantity” changes stock demand.','قارن المتبقي لكل بند. لا تتغير الكمية إلا عند اختيار اعتماد كمية ساب.')}</p>
  <div class="hbar"><input id="hq" type="search" placeholder="${t('PO or item','الأمر أو الصنف')}" oninput="hub.filterRows()"><select id="hf" onchange="hub.filterRows()">${['Needs attention','All',...states,...new Set(items.map(x=>x.decision).filter(Boolean))].map(k=>`<option value="${e(k)}">${e(label(k))} (${items.filter(x=>sapMatch(x,k)).length})</option>`).join('')}</select></div><div id="hr"></div>`,tools());
  filterRows();if(scroll)host.scrollIntoView({block:'start'});return
 }
 host.innerHTML=section(file.name,`<p>${t('Reference only. Approval marks matched invoices as submitted.','مرجع للمقارنة. الاعتماد يسجل تقديم الفواتير المطابقة.')} ${r.previous?' · '+label('Previous')+' #'+r.previous:''}</p>`+
 stats([...new Set(items.map(x=>x.state))].map(k=>[k,items.filter(x=>x.state===k).length]).concat(r.previous?[[label('Changed'),items.filter(x=>x.change==='Changed').length]]:[]))+
 `<div class="hbar"><input type="search" id="hq" oninput="hub.filterRows()" placeholder="${t('Search all fields','بحث في كل الحقول')}"><select id="hf" onchange="hub.filterRows()">${[...new Set(['All',...items.flatMap(x=>[x.state,x.change,x.decision]).filter(Boolean)])].map(x=>`<option value="${x}">${e(label(x))}</option>`).join('')}</select><div id="bulk"></div></div><div id="hr"></div>`,tools());
 filterRows();if(scroll)host.scrollIntoView({block:'start'})
}
function sapMatch(x,k){
 return k==='Needs attention'?!['Completed','Match'].includes(x.state)&&!['Ignore','Verified','Reject'].includes(x.decision):k==='All'||x.state===k||x.decision===k
}
async function useSAP(i){
 const x=items[i],p=data.pos.find(p=>p.number===x.po);
 if(!p||!x.line_id||x.state!=='Difference')return;
 const quantity=Number(x.row.Remaining_Qty);
 if(!confirm(t('Change remaining pieces for ','تغيير الكمية المتبقية للبند ')+x.po+' · '+x.sku+'   '+x.local+' → '+quantity+'?'))return;
 try{
  await api('pos/'+p.id+'/lines/'+x.line_id+'/open-quantity','POST',{quantity,previous:x.local,sku:x.sku,reason:'SAP upload #'+key+' row '+(i+1)});
  focusId=key;await refresh()
 }catch(err){toast(err.message)}
}
function sapReason(x){
 if(x.state!=='Difference')return label(x.state);
 const gap=Number(x.row.Remaining_Qty)-x.local;
 return t('SAP shows ','ساب يعرض ')+num(Math.abs(gap))+(gap>0?t(' more pieces',' قطعة إضافية'):t(' fewer pieces',' قطعة أقل'))
}
function sapRows(q){
 shown=items.filter(x=>sapMatch(x,filter)&&JSON.stringify(x).toLowerCase().includes(q));
 sheets=[];
 sheet(t('SAP comparison','مقارنة ساب'),shown.map(x=>({PO:x.po,Line:x.row.Po_Item,SKU:x.sku,SAP:x.row.Remaining_Qty,Sial:x.local,Reason:sapReason(x),Decision:label(x.decision)})),false);
 const rows=shown.slice(0,limit).map(x=>{
  const p=data.pos.find(p=>p.number===x.po),r=x.row;
  const buttons=btn(t('Keep Sial','إبقاء سيال'),'decide('+x.idx+',"Ignore")')+btn(label('Investigate'),'decide('+x.idx+',"Investigate")')+
    (x.state==='Difference'&&isOwner()&&p&&x.line_id?btn(t('Use SAP quantity','اعتماد كمية ساب'),'useSAP('+x.idx+')','primary'):'');
  return [p?orderLink(p.id):cell(x.po),cell(r.Po_Item),cell(x.sku),cell(r.Remaining_Qty&&Number.isFinite(+r.Remaining_Qty)?+r.Remaining_Qty:r.Remaining_Qty),cell(x.local),
   '<strong>'+e(sapReason(x))+'</strong>'+(x.decision?' · '+e(label(x.decision)):''),
   `<details><summary>${label('Details')}</summary>${label('Ordered')} ${cell(r.Ordered_Quantity)} · GR ${cell(r.Gr_Qty)} · ${e(r.Procstate_name)}<div class="hbar">${buttons}</div></details>`]
 });
 document.querySelector('#hr').innerHTML=table(['PO','Line','SKU','SAP','Sial','Reason',''],rows)+(shown.length>limit?btn(t('More rows','المزيد'),'more()'):'')+(last.absent.length?'<details><summary>'+t('Missing from latest file','غير موجود في آخر ملف')+' · '+last.absent.length+'</summary>'+table(['PO','Line'],last.absent.map(x=>[cell(x.Purchasing_Document),cell(x.Po_Item)]))+'</details>':'')
}
function filterRows(){
 const q=document.querySelector('#hq').value.toLowerCase();filter=document.querySelector('#hf').value;
 if(lib.files.find(f=>f.id===key)?.kind==='Orders')return sapRows(q);
 shown=items.filter(x=>(filter==='All'||[x.decision,x.state,x.change].includes(filter))&&JSON.stringify(x).toLowerCase().includes(q));
 const eligible=shown.filter(x=>x.state==='Ready'&&!x.decision);
 document.querySelector('#bulk').innerHTML=eligible.length?btn(t('Approve matched ','اعتماد المطابق ')+eligible.length,'decide(-1,"Approve")','primary'):'';
 const rows=shown.slice(0,limit).map(x=>{
   const r=x.row,ref=r.Invoice_number||r.Gr_number||r.Purchasing_Document||r.Document_number||r['SAP Number']||r.Trade||r.Subject;
   const current=[r.Supplier_invoice_number,r.Status,r.Invoice_Amount,r.Po_Item,r.Remaining_Qty,r.Po_line_item,r.Quantity,r.Clearing_status,r.Amount_in_local_currency,r['Invoice Status'],r.Supplier_batch_number,r.Suggestion].filter(Boolean).join(' · ');
   const links=r.Attachments?r.Attachments.split(', ').map((name,n)=>'<a href="/api/reference/'+key+'/attachment/'+n+'">'+e(name)+'</a> ').join(''):'';
   const details=Object.entries(r).map(([k,v])=>`<dt>${e(label(k))}</dt><dd><bdi>${x.prior[k]!=null&&x.prior[k]!==v?'<del>'+e(x.prior[k])+'</del> ':''}${e(v)}</bdi></dd>`).join('');
   const acts=x.decision==='Approve'?[]:[...(x.state==='Ready'&&!['Reject','Ignore'].includes(x.decision)?['Approve']:['Verified']),'Investigate','Later','Reject','Ignore'];
   const p=data.pos.find(p=>p.number===x.po);
   return [x.idx+1,cell(ref),p?orderLink(p.id):cell(x.po),cell(current),cell(x.local),cell(label(x.change)),`<span class="htag" data-state="${x.state}">${e(label(x.decision||x.state))}</span>`,`<details><summary>${label('Details')}</summary><div class="hdetail"><dl>${details}</dl>${links}<div class="hbar">${acts.map(a=>btn(label(a),'decide('+x.idx+',"'+a+'")',a==='Approve'?'primary':'secondary')).join('')}${p&&can('issue_edit')?btn('SADA','issue('+x.idx+',true)')+btn(t('Problem','مشكلة'),'issue('+x.idx+',false)'):''}</div></div></details>`]
 });
 sheets=[];
 const exportRows=shown.map(x=>({...x.row,SIAL:x.local,Change:label(x.change),State:label(x.state),Decision:label(x.decision),Previous:Object.keys(x.prior).length?JSON.stringify(x.prior):''}));
 sheet(t('Comparison','المقارنة'),exportRows,false);
 document.querySelector('#hr').innerHTML=table(['#','Source','PO','Current','Sial','Change','State',''],rows)+(shown.length>limit?btn(t('More rows','المزيد')+' · '+shown.length,'more()'):'')+(last.absent.length?'<details><summary>'+t('Absent from this export. Check coverage','غائب عن التقرير. راجع نطاق البيانات')+' · '+last.absent.length+'</summary>'+sheet(label('Previous'),last.absent)+'</details>':'')
}
async function decide(i,outcome){
 const choices=(i<0?shown.filter(x=>x.state==='Ready'&&!x.decision):[items[i]]).map(({idx,sig,decision})=>({idx,sig,decision}));
 const note=prompt(label(outcome)+' · '+choices.length+' — '+t('Optional note','ملاحظة اختيارية'));
 if(note===null)return;
 try{await api('reference/'+key,'POST',{choices,outcome,note});focusId=key;await refresh()}catch(err){toast(err.message)}
}
const download=(blob,name)=>{const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)};
async function excel(){
 if(!sheets.length)return toast(t('No rows','لا توجد بيانات'));
 const r=await fetch('/api/uploads/runs/xlsx',{method:'POST',headers:{'Content-Type':'application/json','X-Logistics-Request':'1'},body:JSON.stringify(sheets)});
 if(!r.ok)return toast(t('Export failed','تعذر التصدير'));
 download(await r.blob(),'Sial-'+view+'.xlsx')
}
function* pages(){
 for(const s of sheets){
  const parts=s.tables,header=Math.max(...s.headers);
  const n=Math.max(...parts.map(p=>p.length));
  const cols=Math.max(...parts.map(p=>Math.max(...p.map(r=>r.length))));
  for(let col=0;col<cols;col+=(col?5:6))for(let offset=header;offset<n;offset+=28){
   const c=document.createElement('canvas');c.width=1760;c.height=70+(header+Math.min(28,n-offset))*68;
   const ctx=c.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,c.width,c.height);
   ctx.direction=s.rtl?'rtl':'ltr';
   parts.forEach((part,j)=>{
    const width=parts.length===2?830:1700,left=30+(s.rtl?parts.length-1-j:j)*870;
    [...part.slice(0,header),...part.slice(offset,offset+28)].forEach((row,y)=>{
     const dark=s.headers.includes(y+1),total=s.total&&row===part.at(-1),top=30+y*68;
     const values=row.length===1?row:col?[row[0],...row.slice(col,col+5)]:row.slice(0,6);
     values.forEach((v,x)=>{
      const w=width/values.length,l=left+w*(s.rtl?values.length-1-x:x);
      ctx.fillStyle=dark?'#103462':total?'#dcdfe5':y%2?'#f3f7fb':'white';ctx.fillRect(l,top,w,67);
      ctx.fillStyle=dark?'white':'#102840';ctx.font=(dark||total||!y?'bold ':'')+(!y?37:s.total?29:22)+'px'+face;
      ctx.textAlign=s.rtl||typeof v==='number'?'right':'left';
      ctx.fillText(typeof v==='number'?num(v):String(v??''),l+(ctx.textAlign==='right'?w-14:14),top+43,w-28)
     })
    })
   });yield c
  }
 }
}
function show(print){if(!permitted('export'))return;
 if(print)return pdfPages(pages(),'Sial-'+view);
 const d=document.createElement('dialog');d.className='hpreview';document.body.append(d);
 d.innerHTML='<div class="hbar"><button class="secondary" onclick="this.closest(\'dialog\').close()">'+t('Close','إغلاق')+'</button><button class="primary" onclick="hub.print()">PDF</button></div>';
 d.onclose=()=>d.remove();
 let i=0;for(const c of pages()){const img=document.createElement('img'),name='Sial-'+(++i)+'.png';img.src=c.toDataURL();img.onclick=()=>{const a=document.createElement('a');a.href=img.src;a.download=name;a.click()};d.append(img);c.width=1}
 d.showModal();toast(t('Tap a page to save it','اضغط على الصفحة لحفظها'))
}
return {useSAP,async batchMail(){
 const choices=matches.map(({idx,sig,decision,source})=>({idx,sig,decision,source}));
 if(!choices.length||!confirm(t('Mark invoices submitted? ','تأكيد تقديم الفواتير؟ ')+choices.length))return;
 try{await api('reference/'+choices[0].source,'POST',{outcome:'Approve',choices});await refresh()}catch(ex){toast(ex.message)}
},more:()=>{limit+=80;filterRows()},issue:(idx,ticket)=>{
 const x=items[idx],note=lib.files.find(f=>f.id===key).name+' #'+(idx+1);
 workspaceDialog(ticket?'SADA':label('Investigate'),ticket?ticketForm({po:x.po,gr:x.row.Gr_number||x.row.GR,remarks:note}):problemForm({po_number:x.po,remarks:note}))
},mail:id=>{focusId=id;go('mail')},log,run,inspect,filterRows,decide,excel,print:()=>show(true),image:()=>show(false),choose:k=>{kind=k;library()},upload:()=>go('imports'),open:id=>{focusId=id;kind='All';go('nup')},search:el=>el.closest('section').querySelectorAll('tbody tr').forEach(r=>r.hidden=!r.textContent.toLowerCase().includes(el.value.toLowerCase()))}
})();

const reviewShell=shell;
shell=function(content,...args){
 const po=view==='open'&&selectedPO?data.pos.find(x=>x.id===Number(selectedPO)):null;
 const enabled=user?.is_admin&&(view==='control'||po);
 reviewShell(enabled?(po?content:'')+'<div id="reviewBoard"></div>'+(po?'':content):content,...args);
 if(!enabled)return;
 const host=document.querySelector('#reviewBoard');
 api('review-board?po='+encodeURIComponent(po?.number||'')).then(r=>{
  if(!host?.isConnected)return;
  const lines=r.waiting.filter(x=>!po||x.PO===po.number);
  const value=lines.every(x=>x.Amount!=null)?money(lines.reduce((s,x)=>s+x.Amount,0))+' SAR':loc('Incomplete values','قيم ناقصة');
  if(lines.length)host.innerHTML=`<details class="card"><summary>${loc('GRs awaiting submission','استلامات بانتظار تقديم الفواتير')} · ${lines.length} · ${value}</summary><div class="hscroll"><table><thead><tr><th>PO</th><th>GR</th><th>${tr('invoice')}</th><th>${loc('Days','الأيام')}</th><th>SAR</th></tr></thead><tbody>${lines.map(x=>`<tr><td>${esc(x.PO)}</td><td>${esc(x.GR||'—')}</td><td>${esc(x.Invoice)}</td><td>${x.Day?Math.floor((Date.parse(data.today)-Date.parse(x.Day))/86400000):'—'}</td><td>${x.Amount==null?'—':money(x.Amount)}</td></tr>`).join('')}</tbody></table></div></details>`;
  if(r.mail.length)host.insertAdjacentHTML('beforeend',`<details class="card"><summary>${tr('mail')} · ${r.mail.length}</summary>${r.mail.map(x=>`<p><button class="po-link" onclick="hub.mail(${x.id})">${esc(x.name)}</button> · ${esc(x.action)}</p>`).join('')}</details>`)
 }).catch(error=>{if(host)host.textContent=error.message})
};
