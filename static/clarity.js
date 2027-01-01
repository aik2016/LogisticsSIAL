'use strict';
let inventoryPage='overview';
function openShortages(){inventoryPage='short';inventorySelected='';go('inventory')}
function inventoryTab(k){
 travel(()=>{inventoryPage=k;inventorySelected='';inventoryView()})
}
function stockNeeds(){
 const open=new Set(data.pos.filter(p=>p.is_pending).map(p=>p.id));
 const pools=new Map(),result=[];
 for(const b of [...(data.batches||[])].sort((a,b)=>(a.expiry_date||'9999').localeCompare(b.expiry_date||'9999'))){
  if(!pools.has(b.item_code))pools.set(b.item_code,[]);
  pools.get(b.item_code).push({free:Math.max(0,b.free_quantity),expiry:b.expiry_date||'9999'})
 }
 // Apply earlier commitments before filtering the requested reporting window.
 for(const l of [...data.lines].filter(l=>open.has(l.po_id)).sort((a,b)=>(a.due_date||'9999').localeCompare(b.due_date||'9999'))){
  const item=l.item_code,need=Math.max(0,l.outstanding_qty-(l.reserved_qty||0));
  if(!l.outstanding_qty)continue;
  let gap=need;
  for(const batch of pools.get(item)||[]){
   if(batch.expiry<data.today||batch.expiry<l.due_date)continue;
   const take=Math.min(batch.free,gap);gap-=take;batch.free-=take;if(!gap)break
  }
  result.push({item,need:l.outstanding_qty,reserved:l.outstanding_qty-need,gap,month:l.due_date?.slice(0,7)||'—',po:l.po_id})
 }
 return result
}
// Allocate once by due date. Filtering must never free up stock used by an earlier order.
function inStockWindow(month,period,cumulative){
 if(!period)return true;
 if(month==='—')return false;
 const key=month.slice(0,period.length);
 return cumulative?key<=period:key===period
}
function shortageGrid(period='',mode=policy().shortageMode,needs=stockNeeds()){
 const cumulative=mode==='cumulative';
 const rows=needs.filter(x=>inStockWindow(x.month,period,cumulative));
 const months=[...new Set(rows.map(x=>x.month).filter(m=>m.startsWith(period)))].sort();
 if(period.length===7&&!months.length)months.push(period);
 const opening=cumulative&&rows.some(x=>!x.month.startsWith(period)&&x.gap>0);
 const items=new Map();
 for(const x of rows){
  if(!items.has(x.item))items.set(x.item,{need:0,gap:0,prior:0,months:{}});
  const item=items.get(x.item);
  item.need+=x.need;item.gap+=x.gap;
  if(x.month.startsWith(period))item.months[x.month]=(item.months[x.month]||0)+x.gap;
  else item.prior+=x.gap
 }
 const values=[...items].sort((a,b)=>b[1].gap-a[1].gap||a[0].localeCompare(b[0])).map(([sku,x])=>{
  let running=x.prior;
  const cells=months.map(m=>{
   const add=x.months[m]||0;
   running+=add;
   return cumulative?running:add
  });
  // The closing shortage is the sum of uncovered order lines, never a sum of running balances.
  return [sku,x.need,x.need-x.gap,...(opening?[x.prior]:[]),...cells,x.gap]
 });
 const heads=[tr('item'),loc('Outstanding','المتبقي'),loc('Covered','المغطى'),...(opening?[loc('Prior gap','النقص السابق')]:[]),
  ...months.map(m=>m==='—'?loc('Undated','بلا تاريخ'):m),
  cumulative?loc('Closing gap','النقص النهائي'):loc('Total shortage','إجمالي النقص')];
 return [heads,...values,[loc('Total','الإجمالي'),...heads.slice(1).map((_,i)=>values.reduce((n,r)=>n+r[i+1],0))]]
}
function belowMinimum(){
 const available=new Map();
 for(const b of data.batches||[]){
  if(b.expiry_date&&b.expiry_date<data.today)continue;
  available.set(b.item_code,(available.get(b.item_code)||0)+Math.max(0,b.free_quantity))
 }
 return Object.entries(policy().minimumStock||{}).map(([item,min])=>({item,min,free:available.get(item)||0}))
  .filter(x=>x.free<x.min).sort((a,b)=>(b.min-b.free)-(a.min-a.free))
}
function inventoryLayout(main){
 const overview=main.querySelector('#overview4'),batch=main.querySelector('#batches4');
 if(!overview)return;
 if(inventorySelected)inventoryPage='batches';
 const title=main.querySelector('.page-title');
 const entries=[['overview',loc('Overview','نظرة عامة')],['batches',loc('Batches','الدفعات')],['short',loc('Shortages','النقص')],...(canOdoo()?[['odoo',loc('Odoo comparison','مقارنة أودو')]]:[])];
 if(!entries.some(([k])=>k===inventoryPage))inventoryPage='overview';
 const odoo=main.querySelector('#s-compare')?.closest('section');
 for(const el of main.children)if(el!==title){
  el.hidden=el===overview?inventoryPage!=='overview':el===batch?inventoryPage!=='batches':el===odoo?inventoryPage!=='odoo':inventoryPage!=='overview'&&!inventorySelected;
 }
 title.insertAdjacentHTML('afterend',tabs(entries,inventoryPage,'inventoryTab'));
 if(['overview','batches'].includes(inventoryPage)&&permitted('export'))title.insertAdjacentHTML('beforeend',stockLink());
 if(inventoryPage==='overview')desk6.stock(overview);
 if(inventoryPage==='overview'||inventoryPage==='short'){
  const alerts=belowMinimum();
  if(alerts.length){
   const notice=document.createElement('details');notice.className='minimum5';
   notice.open=inventoryPage==='overview'&&alerts.length<=5;
   notice.innerHTML='<summary>'+loc('Below minimum stock','أقل من الحد الأدنى للمخزون')+' · '+alerts.length+'</summary>'+
    '<p>'+loc('These alerts compare free, unexpired stock with your minimums. They do not add to PO shortages.','تقارن هذه التنبيهات الكميات المتاحة غير المنتهية بحدودك الدنيا ولا تضاف إلى نقص أوامر الشراء.')+'</p>'+
    releaseTable([tr('item'),loc('Free','المتاح'),loc('Minimum','الحد الأدنى'),loc('Below by','الفرق')],alerts.map(x=>[x.item,x.free,x.min,x.min-x.free]));
   overview.before(notice)
  }
 }
 if(inventoryPage!=='short')return;
 drawShortages(main)
}
function drawShortages(main){
 const needs=stockNeeds();
 const months=[...new Set(needs.map(x=>x.month).filter(m=>m!=='—'))].sort();
 let mode=policy().shortageMode==='monthly'?'monthly':'cumulative';
 const labels={cumulative:loc('Cumulative','تراكمي'),monthly:loc('Monthly','شهري')};
 const host=document.createElement('section');main.append(host);host.className='s-panel shortages5';
 const options=list=>list.map(x=>'<option>'+esc(x)+'</option>').join('');
 host.innerHTML=`<header><h3>${loc('Shortages by item','النقص حسب الصنف')}</h3>
 <div class="gap-exports" ${permitted('export')?'':'hidden'}>
 <button class="primary" data-gap="image">${loc('Image','صورة')}</button><button class="secondary" data-gap="excel">Excel</button><button class="secondary" data-gap="pdf">PDF</button></div></header>
 <div class="gap-controls"><select aria-label="${loc('Period','الفترة')}"><option value="">${loc('All open POs','كل الأوامر المفتوحة')}</option>
 <optgroup label="${loc('Year','السنة')}">${options([...new Set(months.map(m=>m.slice(0,4)))])}</optgroup><optgroup label="${loc('Month','الشهر')}">${options(months)}</optgroup></select>
 <div role="group" aria-label="${loc('Calculation','طريقة الحساب')}">${Object.entries(labels).map(([k,v])=>'<button data-mode="'+k+'">'+v+'</button>').join('')}</div></div>
 <div class="gap-balance" aria-live="polite"></div><div id="needs"></div>`;
 const period=host.querySelector('select'),area=host.querySelector('#needs');
 const png=host.querySelector('[data-gap=image]'),xls=host.querySelector('[data-gap=excel]'),pdf=host.querySelector('[data-gap=pdf]');
 function paint(){
  const cumulative=mode==='cumulative',periodKey=period.value;
  host.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',String(mode===b.dataset.mode)));
  const grid=shortageGrid(periodKey,mode,needs);
  const periodText=(cumulative&&periodKey?loc('Through ','حتى '):'')+period.selectedOptions[0].textContent;
  const selected=needs.filter(x=>inStockWindow(x.month,periodKey,cumulative));
  const reserved=selected.reduce((n,x)=>n+x.reserved,0);
  const [_,left,covered]=grid.at(-1);
  const pending=new Set(data.pos.filter(p=>p.is_pending).map(p=>p.id));
  const demand=data.lines.filter(l=>pending.has(l.po_id)&&l.outstanding_qty);
  const issues=[];
  const byOrder=new Map();
  for(const x of needs)byOrder.set(x.po,(byOrder.get(x.po)||0)+x.need);
  const mismatch=data.pos.filter(p=>p.is_pending&&(byOrder.get(p.id)||0)!==p.remaining_qty);
  if(mismatch.length)issues.push(loc('Check workbook balances','راجع أرصدة السجل')+' · '+mismatch.map(p=>p.number).join(', '));
  const linesWithIssues=demand.filter(l=>l.reservation_issue||!l.due_date||l.reserved_qty>l.outstanding_qty);
  const stockIssues=(data.batches||[]).filter(b=>b.free_quantity<0||b.quantity>0&&(!b.expiry_date||b.date_review));
  if(linesWithIssues.length)issues.push(loc('Check dates or excess reservations','تحقق من التواريخ والحجوزات')+' · '+linesWithIssues.map(l=>l.po_number+' '+l.item_code).join(', '));
  if(stockIssues.length)issues.push(loc('Check batch dates or balance','تحقق من تواريخ وأرصدة التشغيلات')+' · '+stockIssues.map(x=>x.batch_no).join(', '));
  if(!periodKey&&left!==demand.reduce((n,l)=>n+l.outstanding_qty,0))issues.push(loc('Workbook mismatch','اختلاف مع السجل'));
  const title=[issues.length?loc('Review required','للمراجعة'):'',data.today,loc('Shortages (pcs)','النقص (قطعة)'),labels[mode],periodText].filter(Boolean).join(' · ');
  const filename='Sial-shortages-'+mode+(periodKey?'-'+periodKey:'');
  const count=grid.length-2,closing=grid.at(-1).at(-1);
  const explanation=cumulative
   ?loc('Each month includes earlier shortages. Use the closing gap for purchasing.','يشمل كل شهر نقص الأشهر السابقة. استخدم النقص النهائي لتخطيط الشراء.')
   :loc('Each month shows only its additional shortage. The total adds those amounts once.','يعرض كل شهر النقص الإضافي فقط ويُجمع مرة واحدة في الإجمالي.');
  host.querySelector('.gap-balance').innerHTML=`<div><span>${esc(grid[0].at(-1))}</span><strong>${fmt(closing)} <small>${loc('pcs','قطعة')}</small></strong></div>
    <p>${esc(explanation)}<br>${loc('Free stock is allocated to the earliest due dates first.','يُخصّص المخزون المتاح حسب أقدم موعد استحقاق أولاً.')}</p>`;
  host.querySelector('.gap-balance').insertAdjacentHTML('beforeend','<div class="align11">'+
    [[loc('Workbook left','المتبقي'),left],[loc('Reserved','محجوز'),reserved],[loc('Free stock applied','المتاح المخصص'),covered-reserved],[loc('Shortage','النقص'),closing]].map(([k,v])=>'<span>'+k+'<b>'+fmt(v)+'</b></span>').join('')+'</div>');
  if(issues.length)host.querySelector('.gap-balance').insertAdjacentHTML('beforeend','<details class="warn11"><summary>'+loc('Review before reporting','راجع قبل التصدير')+'</summary>'+esc(issues.join(' · '))+'</details>');
  area.innerHTML=count?releaseTable(grid[0],grid.slice(1)):'<p class="gap-empty">'+loc('No shortages for this period','لا يوجد نقص لهذه الفترة')+'</p>';
  for(const btn of [png,xls,pdf])btn.disabled=!count;
  if(!count||!permitted('export')){png.onclick=xls.onclick=pdf.onclick=null}
  else{
   xls.onclick=async()=>{
    try{
     const r=await fetch('/api/shortages/export.xlsx',{method:'POST',headers:{'Content-Type':'application/json','X-Logistics-Request':'1'},body:JSON.stringify({ar:lang==='ar',title,grid})});
     if(!r.ok)throw Error(r.statusText);
     saveFile(await r.blob(),filename+'.xlsx')
    }catch{toast(loc('Excel export failed. Check your access and selected period.','تعذر تصدير إكسل. تحقق من صلاحياتك والفترة المحددة.'))}
   };
   pdf.onclick=()=>pdfPages(shortageImages(title,grid),filename);
   png.onclick=()=>{
    const parts=shortageImages(title,grid),canvas=document.createElement('canvas');
    canvas.width=Math.max(...parts.map(p=>p.width));canvas.height=parts.reduce((n,p)=>n+p.height,0);
    const warn=()=>toast(loc('Choose a shorter period or download the PDF','اختر فترة أقصر أو نزّل ملف PDF'));
    if(canvas.height>16000||canvas.width*canvas.height>16000000)return warn();
    const c=canvas.getContext('2d');c.fillStyle='white';c.fillRect(0,0,canvas.width,canvas.height);
    let top=0;
    for(const part of parts){c.drawImage(part,0,top,canvas.width,part.height);top+=part.height}
    canvas.toBlob(b=>b?saveFile(b,filename+'.png'):warn())
   }
  }
  area.querySelectorAll('tbody tr:not(:last-child) td:first-child').forEach((cell,i)=>{
   const sku=grid[i+1][0],b=document.createElement('button');b.textContent=sku;b.className='po-link';cell.replaceChildren(b);
   b.onclick=()=>{
    const gaps=needs.filter(x=>x.item===sku&&inStockWindow(x.month,periodKey,cumulative));
    const dialog=workspaceDialog(sku+' · '+periodText,gaps.map(x=>'<p>'+orderLink(x.po)+' · '+esc(x.month)+' · '+loc('Outstanding','المتبقي')+' '+fmt(x.need)+' · '+loc('Reserved','محجوز')+' '+fmt(x.reserved)+' · '+loc('Shortage','نقص')+' '+fmt(x.gap)+' '+loc('pcs','قطعة')+'</p>').join(''));
    dialog.addEventListener('click',e=>{if(e.target.closest('.po-link'))dialog.close()},true)
   }
  })
 }
 period.onchange=paint;
 host.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{mode=b.dataset.mode;paint()});
 paint()
}
function shortageImages(title,grid){
 // Keep each landscape page legible and repeat the item and final balance on wider reports.
 const pages=[],n=grid[0].length-4,pieces=Math.max(1,Math.ceil(n/8)),step=Math.ceil(n/pieces);
 for(let page=0;page<pieces;page++){
  const end=3+Math.min(n,(page+1)*step);
  const columns=grid.map(row=>[...row.slice(0,3),...row.slice(3+page*step,end),row.at(-1)]);
  pages.push(...gridImages(title+(pieces>1?'    ·    '+(page+1)+' / '+pieces:''),columns))
 }
 return pages
}

function gridImages(title,grid,summary=true){
 const pages=[],rtl=lang==='ar';
 for(let start=1;start<grid.length;start+=20){
  const rows=[grid[0],...grid.slice(start,start+20)],c=document.createElement('canvas');
  c.width=Math.max(1350,grid[0].length*165+80);c.height=160+rows.length*60;
  const g=c.getContext('2d');g.direction=rtl?'rtl':'ltr';g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);
  g.fillStyle='#064832';g.font='bold 35px'+face;g.fillText('SIAL MEDICAL    /    '+title,rtl?c.width-40:40,77,c.width-80);
  rows.forEach((row,j)=>{const y=120+j*60,total=summary&&j>0&&start+j===grid.length;
   g.fillStyle=!j?'#074732':total?'#bbf3d7':j%2?'#f0f6f3':'white';g.fillRect(40,y,c.width-80,60);
   row.forEach((v,i)=>{const w=(c.width-80)/row.length;g.textAlign='center';g.fillStyle=!j?'white':summary&&i===row.length-1?'#952f14':'#153e36';g.font=(!i||!j||total||i===row.length-1?'bold ':'')+'24px'+face;g.fillText(typeof v==='number'?fmt(v):v,40+(rtl?row.length-i-.5:i+.5)*w,y+39,w-14)})
  });pages.push(c)
 }
 return pages
}
async function dailyUpdate(day=''){
 if(!policy().daily)return;
 const session=user;
 try{
  const r=await api('daily?'+(day?'day='+day:''));if(user!==session)return;
  const me=r.people.find(p=>p.username===user.username)||{};
  const d=workspaceDialog(loc('Daily update','التحديث اليومي'),`<input type="date" value="${r.day}" max="${r.today}" onchange="dailyUpdate(this.value)">
  ${r.required?`<form id="daily4" class="form one">${[['done','What did you accomplish?','ماذا أنجزت؟'],['blockers','Problems','المشكلات'],['plans','Next steps','الخطوات القادمة']].map(([key,en,ar])=>`<label>${loc(en,ar)}<textarea name="${key}" ${key==='done'?'required maxlength="1200"':'maxlength="800"'}>${esc(me[key]||'')}</textarea></label>`).join('')}<button class="primary">${tr('save')}</button></form>
  ${isOwner()?'<h3>'+loc('Team updates','تحديثات الفريق')+' · '+r.people.filter(x=>x.done).length+' / '+r.people.length+'</h3>'+r.people.map(x=>'<details><summary>'+esc(x.username)+' · '+(x.done?loc('Submitted','تم الإرسال'):x.overdue?loc('Overdue','متأخر'):loc('Pending','معلق'))+'</summary><p>'+[x.done,x.blockers,x.plans].filter(Boolean).map(esc).join('<br>')+'</p></details>').join(''):''}`:loc('Non-working day','يوم عطلة')}`);
  const form=d.querySelector('form');
  if(form)form.onsubmit=async e=>{e.preventDefault();try{await api('daily','POST',{day:r.day,...Object.fromEntries(new FormData(form))});d.close();updateReminder();toast(loc('Update saved','تم حفظ التحديث'))}catch(err){toast(err.message)}}
 }catch(err){toast(err.message)}
}
async function updateReminder(){
 const button=document.querySelector('#checkin4');if(!button)return;
 try{const r=await api('daily');button.classList.toggle('due4',r.required&&!r.people.find(x=>x.username===user?.username)?.done);
 button.textContent=button.classList.contains('due4')?(r.pastDeadline?loc('Daily update overdue','تأخر التحديث اليومي'):loc('Daily update by ','التحديث اليومي قبل ')+r.deadline):loc('Daily update','التحديث اليومي')
 }catch{}
}
function flagOrders(root){
 if(!data?.pos||!user||!root.querySelectorAll)return;
 const active=can('issue_edit')?problemData.problems.filter(x=>x.status!=='resolved'):[];
 const byNumber=new Map(data.pos.map(p=>[String(p.number),p]));
 const mark=(el,p)=>{
  if(!p||el.dataset.flagged||el.closest('#ledger9,.week-tools,.builder,dialog,.page-title'))return;
  const issues=active.filter(x=>x.po_id===p.id),late=p.is_pending&&p.urgent;
  if(!late&&!issues.length)return;
  el.dataset.flagged='1';
  const panel=el.closest('article,tr,.po-row,.proof,.connected-journey,.asn-row,.pq-order')||el;
  if(!panel.matches(".asn-row"))panel.classList.add(issues.length?'problem4':'late4');
  const badge=document.createElement('span');badge.className='badge4';
  badge.textContent=[late?loc('Overdue','متأخر'):'',issues.length?loc('Issues','مشكلات')+' '+issues.length:''].filter(Boolean).join(' · ');
  if(issues.length){
   badge.tabIndex=0;badge.role='button';
   badge.onclick=e=>{e.preventDefault();e.stopPropagation();workspaceDialog(p.number,issues.map(x=>'<p>'+esc(x.remarks)+'</p><bdi>'+esc(x.ticket||'')+'</bdi>').join(''))};
   badge.onkeydown=e=>{if(e.key==='Enter')badge.click()}
  }
  el.after(badge)
 };
 root.querySelectorAll('[onclick*="openPO("],.po-link,.asn-meta,.journey-heading h3,.detail-top h2,.studio-po-head strong,.page-title h2,.studio-history strong').forEach(el=>{
  if(el.dataset.flagged)return;
  const number=el.textContent.match(/\d{10}/)?.[0];mark(el,byNumber.get(number))
 })
}
const shellBeforeClarity=shell;
shell=function(...args){
 shellBeforeClarity(...args);
 const main=document.querySelector('main.main');if(!main||!user)return;
 const header=main.querySelector('.page-title');
 applyWorkspacePolicy();
 if(policy().daily)header?.insertAdjacentHTML('beforeend','<button class="secondary" id="checkin4" onclick="dailyUpdate()">'+loc('Daily update','التحديث اليومي')+'</button>');updateReminder();
 if(view==='inventory')inventoryLayout(main);
 flagOrders(main)
};
new MutationObserver(records=>{
 for(const {target,addedNodes} of records)if([...addedNodes].some(n=>n.nodeType===1&&!n.classList.contains('badge4'))&&target.closest?.('main'))flagOrders(target)
}).observe(document.querySelector('#app'),{childList:true,subtree:true});
