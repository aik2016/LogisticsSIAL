'use strict';
async function workbook(name,values){
 const r=await fetch('/api/studio/excel',{method:'POST',headers:{'Content-Type':'application/json','X-Logistics-Request':'1'},body:JSON.stringify(values)});
 if(!r.ok)return toast(r.statusText);
 const a=document.createElement('a');a.href=URL.createObjectURL(await r.blob());a.download=name+'.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
async function paymentGrid(target,r,body={}){
 const {rows,lines}=await api('payment-advice/rows/'+r.id,'POST',body);
 target.innerHTML=`<div class="studio-split"><div><img style="width:100%" src="/api/uploads/${r.id}/source" alt=""></div><div>
 <p>${loc('Check each row against the original. Select verified rows only.','طابق كل صف مع الأصل وحدد الصفوف المتحقق منها فقط.')}</p>
 <small dir="ltr">Year · Payment · Document · Invoice · Posting · Date · Ref · SAR amount · SAR · PO · Text</small>
 <div id="payrows">${rows.map((x,i)=>`<section class="payline ${x.error?'flag':''}">
 ${x.error?`<strong>${esc(x.error)}</strong>`:`<label><input type="checkbox"> PO ${x.po} · ${x.invoice} · ${esc(x.reference)} · <b>${sar(x.amount)} SAR</b></label>
 <label>${loc('Invoice total','قيمة الفاتورة')}<input type="number" step=".01" min=".01" value="${x.due?x.due/100:''}" ${x.due?'readonly':''}></label>`}
 <textarea dir="ltr" rows="2">${esc(lines[i])}</textarea></section>`).join('')}</div>
 <div class="op-actions"><button class="secondary" id="appendRow">${loc('Add row','إضافة صف')}</button><button class="secondary" id="reRead">${loc('Recheck','إعادة الفحص')}</button><button class="primary" id="postRows">${loc('Approve selected','اعتماد المحدد')}</button></div><p role="alert"></p></div></div>`;
 const q=s=>target.querySelector(s),error=e=>q('[role=alert]').textContent=e.message;
 target.oninput=e=>{if(e.target.tagName==='TEXTAREA')q('#postRows').disabled=true};
 q('#appendRow').onclick=()=>{q('#payrows').insertAdjacentHTML('beforeend','<textarea dir="ltr"></textarea>');q('#postRows').disabled=true};
 q('#reRead').onclick=()=>paymentGrid(target,r,{prior:lines,lines:[...target.querySelectorAll('textarea')].map(x=>x.value.trim().replace(/\s+/g,' '))}).catch(error);
 q('#postRows').onclick=async()=>{
  const picked=[...target.querySelectorAll('.payline')].flatMap((el,index)=>el.querySelector(':checked')?[{index,row:rows[index],due:el.querySelector('[type=number]').value}]:[]);
  if(!picked.length)return error(new Error(loc('Select rows','حدد الصفوف')));
  try{
   const result=await api('payment-advice/review/'+r.id,'POST',picked);
   if(result.remaining){await paymentGrid(target,r);toast(loc('Remaining rows','الصفوف المتبقية')+' '+result.remaining)}
   else{follow.completeUpload(r.id);uploadCurrent=null;await refresh();showLedger()}
  }catch(e){error(e)}
 }
}
let wordingState={labels:{},history:[]},editingWords=false;
const phrases=new Map([...Object.keys(AR).map(k=>[AR[k],EN[k]]),...Object.keys(STATUS_AR).map(k=>[STATUS_AR[k],STATUS_EN[k]])]);
const originalsText=new WeakMap();
const priorStudioLogout=logout;
logout=function(){editingWords=false;document.querySelector('#stopWords')?.remove();document.querySelector('#wordEditor')?.remove();wordingState={labels:{},history:[]};studioData=[];return priorStudioLogout()};
function translateTree(root){
 if(lang!=='ar'||!root?.isConnected)return;
 const walk=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
 let n;
 while(n=walk.nextNode()){
  if(!n.parentElement.closest('button,label,th,h1,h2,h3,h4,summary,option,.pill,.hint,.nav-label,.alert,small,.page-title')||n.parentElement.closest('dialog,pre,textarea,[contenteditable]'))continue;
  const key=originalsText.get(n)||n.data.trim();
  if(!/[ء-ي]/.test(key)||key.length>500||/\d{5}/.test(key))continue;
  if(!phrases.has(key))phrases.set(key,'');
  originalsText.set(n,key);
  const value=wordingState.labels[key]||key;
  if(n.data.trim()!==value)n.data=n.data.replace(n.data.trim(),()=>value)
 }
}
new MutationObserver(changes=>{for(const c of changes)for(const el of c.addedNodes)if(el.nodeType===1)translateTree(el)}).observe(document.querySelector('#app'),{childList:true,subtree:true});
const beforeStudioRefresh=refresh;
refresh=async function(){
 await beforeStudioRefresh();
 if(user&&user.role!=='warehouse'&&(user.is_admin||user.permissions.join(',')!=='ngh_reschedule')){
  wordingState=await api('wording');translateTree(document.querySelector('#app'))
 }
};
document.addEventListener('click',e=>{
 if(!editingWords||!user?.is_admin||e.target.closest('dialog,#stopWords'))return;
 const el=e.target.closest('button,label,th,h1,h2,h3,summary,.pill,.nav-label,small');
 if(!el)return;
 const key=[...el.childNodes,...[...el.querySelectorAll('*')].flatMap(x=>[...x.childNodes])].map(n=>originalsText.get(n)).find(Boolean);
 if(key){e.preventDefault();e.stopImmediatePropagation();editWords(key)}
},true);
function editWords(key=''){
 document.querySelector('#wordEditor')?.remove();
 const d=document.createElement('dialog');d.id='wordEditor';document.body.append(d);
 d.innerHTML=`<h2>إدارة الترجمة</h2><div class="op-actions"><input type="search" placeholder="بحث"><button>تصدير</button><label>استيراد<input type="file" accept=".xlsx"></label><button>تعديل مباشر</button><button>إغلاق</button></div><div id="wordRows"></div><details><summary>السجل</summary></details><div class="op-actions"><button class="primary">حفظ</button><span role="alert"></span></div>`;
 const [exportBtn,mode,closeBtn,save]=d.querySelectorAll('button'),search=d.querySelector('input'),host=d.querySelector('#wordRows');
 const draft={...wordingState.labels};
 function list(){return [...new Set([...phrases.keys(),...Object.keys(draft)])].filter(k=>typeof k==='string'&&/[ء-ي]/.test(k))}
 function paint(){
 host.replaceChildren();
 for(const k of list().filter(k=>[k,phrases.get(k),draft[k]].join(' ').toLowerCase().includes(search.value.toLowerCase()))){
 const row=document.createElement('div');row.className='wordRow';
 row.innerHTML=`<label>${esc(k)}<small> ${esc(phrases.get(k)||'')}</small></label><input maxlength="500"><button>الأصل</button>`;
 const input=row.querySelector('input');input.value=draft[k]||k;
 const preview=document.createElement('strong');row.firstChild.append(preview);preview.textContent=input.value;input.addEventListener('input',()=>preview.textContent=input.value);
 input.oninput=()=>draft[k]=input.value;row.querySelector('button').onclick=()=>draft[k]=preview.textContent=input.value=k;host.append(row)
 }}
 search.value=key;search.oninput=paint;paint();
 for(const x of wordingState.history){
 const b=document.createElement('button');b.textContent=x.stamp+' · '+x.actor+' · '+x.current+' ← '+x.prior;b.onclick=()=>{draft[x.label]=x.prior;search.value=x.label;paint()};d.querySelector('details').append(b)
 }
 exportBtn.onclick=()=>workbook('Arabic',[['Original','Translation'],...list().map(k=>[k,draft[k]||k])]);
 d.querySelector('[type=file]').onchange=async e=>{const fd=new FormData();fd.set('file',e.target.files[0]);try{Object.assign(draft,await api('wording/import','POST',fd));search.value='';paint()}catch(x){toast(x.message)}};
 closeBtn.onclick=()=>d.close();
 mode.onclick=()=>{lang='ar';editingWords=true;d.close();render();translateTree(document.querySelector('#app'));if(!document.querySelector('#stopWords'))document.body.insertAdjacentHTML('beforeend','<button class="primary" id="stopWords" onclick="editingWords=false;this.remove()">إنهاء التعديل</button>')};
 save.onclick=async()=>{try{wordingState=await api('wording','POST',draft);d.close();render();translateTree(document.querySelector('#app'))}catch(x){d.querySelector('[role=alert]').textContent=x.message}};
 d.showModal()
}
const studioShell=shell;
shell=function(content,...args){
 if(view==='admin'&&user.is_admin)content='<div class="op-actions"><button class="primary" onclick="editWords()">إدارة الترجمة</button></div>'+content;
 studioShell(content,...args)
};
let studioData=[],studioTable=[],studioTitle='';
const sf={region:[],address:[],kind:'pending',item:'',from:'',to:''};
loadScheduleRows=async function(){
 try{
 const [a,b]=await Promise.all([api('reports/schedule-images'),api('reports/activity')]);
 scheduleRows=a.rows;studioData=[...scheduleRows,...b].map(r=>({...r,date:(r.date||'').slice(0,10),address:r.address||'—'}));if(view==='reports')render()
 }catch(e){scheduleRows=[];toast(e.message)}
};
narrowScheduleChoices=()=>{};
function choicesReport(k,title){
 const values=[...new Set(studioData.map(r=>r[k]).filter(Boolean))].sort();
 return `<details class="multi"><summary>${title} · ${sf[k].length||loc('All','الكل')}</summary><div><input type="search" placeholder="${title}" oninput="for(const x of this.parentNode.querySelectorAll('label'))x.hidden=!x.textContent.toLowerCase().includes(this.value.toLowerCase())"><button type="button" onclick="sf['${k}']=[];reportView()">${title}</button>
 ${values.map(v=>`<label><input type="checkbox" name="${k}" value="${esc(v)}" ${sf[k].includes(v)?'checked':''}>${esc(v)}</label>`).join('')}</div></details>`
}
function periodStudio(p){
 const d=new Date(data.today+'T12:00Z'),end=new Date(d);
 if(p.includes('month')){d.setUTCDate(1);if(p==='lastmonth')d.setUTCMonth(d.getUTCMonth()-1);end.setTime(d.getTime());end.setUTCMonth(d.getUTCMonth()+1,0)}
 else{d.setUTCDate(d.getUTCDate()-d.getUTCDay()-(p==='lastweek'?7:0));end.setTime(d.getTime());end.setUTCDate(d.getUTCDate()+6)}
 sf.from=d.toISOString().slice(0,10);sf.to=end.toISOString().slice(0,10);reportView()
}
scheduleImageBuilder=function(){
 if(!scheduleRows){loadScheduleRows();return '<section class="card">…</section>'}
 const kinds=[['pending','Pending to book','للحجز'],['booked','Booked','المحجوز'],['overdue','Overdue pending','المتأخر'],['changes','Status changes','تغيرات الحالة'],['delivered','Delivered value','قيمة المسلّم']];
 return `<section class="card studio"><h2>${loc('Delivery reports','تقارير التسليم')}</h2>
 <div class="op-actions">${[['week','This week','هذا الأسبوع'],['lastweek','Last week','الأسبوع الماضي'],['month','This month','هذا الشهر'],['lastmonth','Last month','الشهر الماضي']].map(([k,e,a])=>`<button class="secondary" onclick="periodStudio('${k}')">${loc(e,a)}</button>`).join('')}<button class="secondary" onclick="sf.from=sf.to='';reportView()">${loc('All dates','كل التواريخ')}</button></div>
 <form id="studioFilters" onchange="readStudio(this)">
 <select name="kind">${kinds.map(([k,e,a])=>`<option value="${k}" ${sf.kind===k?'selected':''}>${loc(e,a)}</option>`).join('')}</select>
 ${choicesReport('region',loc('All regions','كل المناطق'))}${choicesReport('address',loc('All destinations','كل الوجهات'))}
 <select name="item" ${sf.kind==='changes'?'disabled':''}><option value="">${loc('All items','كل الأصناف')}</option>${[...new Set(studioData.map(x=>x.item).filter(Boolean))].sort().map(v=>`<option ${sf.item===v?'selected':''}>${esc(v)}</option>`).join('')}</select>
 <label>${loc('From','من')}<input type="date" name="from" value="${sf.from}"></label><label>${loc('To','إلى')}<input type="date" name="to" value="${sf.to}"></label></form>
 <div id="studioResult"></div></section>`
};
function readStudio(f){
 const fd=new FormData(f);
 for(const k of ['region','address'])sf[k]=fd.getAll(k);
 for(const k of ['kind','item','from','to'])sf[k]=fd.get(k)||'';
 if(sf.kind==='changes')sf.item='';
 f.elements.item.disabled=sf.kind==='changes';
 for(const el of f.querySelectorAll('details'))el.querySelector('summary').textContent=el.querySelector('button').textContent+' · '+(el.querySelectorAll(':checked').length||loc('All','الكل'));
 paintScheduleImages()
}
async function priceStudio(line){
 const v=prompt(loc('Verified PO line unit price in SAR','سعر الوحدة المؤكد للبند بالريال'));
 if(!v?.trim())return;
 try{await api('reports/price','POST',{line,price:v});await loadScheduleRows()}catch(e){toast(e.message)}
}
paintScheduleImages=function(){
 const host=document.querySelector('#studioResult');if(!host)return;
 const change=sf.kind==='changes',money=sf.kind==='delivered';
 const selected=studioData.filter(r=>(sf.kind==='overdue'?r.kind==='pending'&&r.date&&r.date<data.today:r.kind===sf.kind)&&['region','address'].every(k=>!sf[k].length||sf[k].includes(r[k]))&&(!sf.item||change||sf.item===r.item)&&(!sf.from||r.date>=sf.from)&&(!sf.to||r.date&&r.date<=sf.to)).sort((a,b)=>a.region.localeCompare(b.region)||a.date.localeCompare(b.date));
 studioTitle=document.querySelector('#studioFilters select').selectedOptions[0].textContent+' '+sf.from+' – '+sf.to+(money?' · '+loc('Unpriced lines excluded','باستثناء البنود بلا سعر'):'');
 const heads=[loc('Region','المنطقة'),loc('Destination','الوجهة'),'PO',loc('Date','التاريخ'),...(change?[loc('Source','المصدر'),loc('Previous','السابق'),loc('Current','الحالي')]:[loc('Item','الصنف'),loc('Qty','الكمية'),...(money?[loc('Price','السعر'),'SAR']:[loc('Boxes','كراتين'),loc('Pallets','منصات')])])];
 const summary=new Map(),missing=loc('Unpriced','بلا سعر');
 studioTable=[heads];const ids={};
 for(const x of selected){
 const q=x.quantity,boxes=x.pcs_per_box?Math.ceil(q/x.pcs_per_box):null,amount=x.price==null?null:Math.round(q*x.price*100);
 if(money)ids[studioTable.length]=x.line;
 studioTable.push([x.region,x.address,x.po_number,x.date||'—',...(change?[x.source,st(x.prior),st(x.current)]:[x.item,q,...(money?[x.price??missing,amount==null?'—':amount/100]:[boxes??'—',boxes&&x.boxes_per_pallet?Math.ceil(boxes/x.boxes_per_pallet):'—'])])]);
 if(!change)for(const k of [x.region+' · '+x.item,x.region,loc('Total','الإجمالي')]){
 const t=summary.get(k)||[0,0,0];t[0]+=q;t[1]+=amount||0;if(amount==null)t[2]++;summary.set(k,t)
 }}
 const subtotal=studioTable.length;
 for(const [k,[q,a,m]] of [...summary].sort((a,b)=>a[0].localeCompare(b[0])))studioTable.push([k,'','','','',q,money&&m?missing+' '+m:'',money?a/100:'']);
 host.innerHTML=`<div class="op-actions"><strong>${selected.length} · ${esc(studioTitle)}</strong><button class="primary" onclick="imageStudio()">${loc('Image','صورة')}</button><button class="secondary" onclick="workbook('Report',[[studioTitle],...studioTable])">Excel</button><button class="secondary" onclick="window.print()">PDF</button></div>
 ${change?loc('Recorded changes since tracking began. Earlier history may be incomplete.','التغييرات منذ بدء التتبع. قد يكون السجل السابق ناقصاً.'):money?loc('Totals exclude unpriced lines. Select a price to verify it.','الإجماليات تستثني البنود بلا سعر. اختر السعر للتحقق منه.') :''}
 <div class="op-scroll"><table>${studioTable.map((row,i)=>'<tr class="'+(!i||i>=subtotal?'sum':'')+'">'+row.map((v,j)=>'<td>'+(ids[i]&&j===6&&user.is_admin?`<button class="secondary" onclick="priceStudio(${ids[i]})">${esc(String(v))}</button>`:esc(String(v)))+'</td>').join('')+'</tr>').join('')}</table></div>`
};
function imageStudio(){
 const sizes=[325,560,200,180,225,175,200,175];
 for(let i=1;i<studioTable.length;i+=70){
 const lines=[studioTable[0],...studioTable.slice(i,i+70)],c=document.createElement('canvas');c.width=sizes.reduce((a,b)=>a+b);c.height=78+lines.length*50;
 const g=c.getContext('2d');g.fillStyle='#133667';g.fillRect(0,0,c.width,c.height);g.font='bold 26px Arial';g.fillStyle='white';g.fillText(studioTitle,20,48);
 lines.forEach((row,k)=>{let x=lang==='ar'?c.width:0;const y=78+50*k;g.fillStyle=!k?'#096f83':k%2?'white':'#edf4ff';g.fillRect(0,y,c.width,50);g.font='22px Arial';g.fillStyle=k?'#183653':'white';row.forEach((v,j)=>{if(lang==='ar')x-=sizes[j];g.fillText(String(v),x+12,y+33,sizes[j]-24);if(lang!=='ar')x+=sizes[j]})});
 const a=document.createElement('a');a.download='Schedule-'+i+'.png';a.href=c.toDataURL();a.click()
 }
}
loadUploadHistory=async function(){
 const h=document.querySelector('#upload-history');if(!h)return;
 try{
 const records=(await api('uploads?pending=true')).filter(x=>!follow.activeIds().includes(x.id));
 h.closest('details').hidden=!records.length;
 const seen=new Set();
 h.innerHTML=`<div class="op-actions"><input type="search" placeholder="${loc('File or PO','ملف أو أمر')}"><select><option value="">${loc('All types','كل الأنواع')}</option>${[...new Set(records.map(x=>x.kind).filter(Boolean))].map(k=>'<option>'+esc(k)+'</option>').join('')}</select><button class="secondary">${loc('Remove selected','إزالة المحدد')}</button></div>
 <div class="op-scroll"><table><tr class="sum"><th></th>${['File','Type','PO','Uploaded','Review reason','Actions'].map((x,i)=>'<th>'+loc(x,['الملف','النوع','الأمر','تاريخ الرفع','سبب المراجعة','الإجراءات'][i])+'</th>').join('')}</tr>
 ${records.map(r=>{
 const key=r.filename+'|'+r.po_id,dup=seen.has(key);seen.add(key);
 return `<tr><td><input type="checkbox" value="${r.id}"></td><td>${esc(r.filename)}</td><td>${esc(r.kind||'—')}</td><td>${orderLink(r.po_id)||'—'}</td><td>${esc(r.created_at.slice(0,10))}</td><td>${dup?loc('Repeated name','اسم مكرر'):r.kind?loc('Awaiting approval','بانتظار الاعتماد'):loc('Select type','اختر النوع')}</td><td><div class="op-actions"><button class="secondary" onclick="reopenUpload(${r.id})">${loc('Review','مراجعة')}</button><button class="secondary" onclick="removeUpload(${r.id})">${loc('Remove','إزالة')}</button></div></td></tr>`
 }).join('')}</table></div>`;
 const search=h.querySelector('input'),type=h.querySelector('select');
 h.oninput=()=>[...h.querySelectorAll('tr')].slice(1).forEach((tr,i)=>tr.hidden=!!((type.value&&type.value!==records[i].kind)||!tr.textContent.toLowerCase().includes(search.value.toLowerCase())));
 h.querySelector('button').onclick=async()=>{
 const boxes=[...h.querySelectorAll('tr:not([hidden]) input:checked')];
 if(!boxes.length||!confirm(loc('Remove selected uploads and linked attachments?','إزالة الملفات المحددة ومرفقاتها المرتبطة؟')))return;
 try{for(const box of boxes)await api('uploads/'+box.value,'DELETE')}catch(e){toast(e.message)}finally{await refresh()}
 }
 }catch(e){h.textContent=e.message}
}
