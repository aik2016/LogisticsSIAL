'use strict';
function priorityLabels(){
 return {urgent:bilingual('Overdue POs','أوامر متأخرة'),today:bilingual('Due today','مستحق اليوم'),
 reminders:bilingual('Next 14 days','خلال ١٤ يومًا'),partial:bilingual('Partially delivered','مسلّم جزئياً'),
 all:bilingual('All pending','كل المعلّق')}
}
function liveLines(key,region=''){
 const orders=new Map(data.pos.filter(p=>p.is_pending&&(!region||p.region===region)).map(p=>[p.id,p]));
 return data.lines.filter(l=>{
   const p=orders.get(l.po_id);
   if(!p||!l.outstanding_qty)return false;
   const days=(Date.parse(l.due_date)-Date.parse(data.today))/86400000;
   return key==='all'||(key==='urgent'&&days<0)||(key==='today'&&days===0)||
     (key==='reminders'&&days>0&&days<=14)||(key==='partial'&&p.delivered_qty>0);
 }).map(l=>({...l,region:orders.get(l.po_id).region}));
}
function priorityCount(key){return new Set(liveLines(key).map(l=>l.po_id)).size}
function showPriority(key,reset=false){
 priorityTab=key;
 if(reset)priorityRegion='';
 controlView();
 document.getElementById('live-priorities')?.scrollIntoView({block:'start'});
}
function priorityPanel(pos){
 const lines=liveLines(priorityTab,priorityRegion), items=new Map(), orders=new Map();
 let open=0,booked=0;
 for(const l of lines){
   const row=items.get(l.item_code)||{open:0,booked:0};
   row.open+=l.outstanding_qty;row.booked+=l.reserved_qty;
   open+=l.outstanding_qty;booked+=l.reserved_qty;
   items.set(l.item_code,row);
   if(!orders.has(l.po_id))orders.set(l.po_id,[]);
   orders.get(l.po_id).push(l);
 }
 const regions=[...new Set(pos.map(p=>p.region).filter(Boolean))].sort();
 const t=bilingual;
 const stats=[[t('Purchase orders','أوامر الشراء'),orders.size],[t('Open pieces','الكمية المتبقية'),open],[t('Booked','المحجوز'),booked],[t('To book','المطلوب حجزه'),Math.max(0,open-booked)]];
 return `<section class="card lp" id="live-priorities">
 <div class="queue-head"><h3>${t('Delivery priorities','أولويات التسليم')}</h3>
 ${select('priority-region',tr('region'),choices([['',tr('allRegions')],...regions.map(r=>[r,r])],priorityRegion),'onchange="priorityRegion=this.value;showPriority(priorityTab)"')}</div>
 <div class="lp-tabs">${Object.entries(priorityLabels()).map(([key,name])=>`<button class="${priorityTab===key?'primary':'secondary'}" aria-pressed="${priorityTab===key}" onclick="showPriority('${key}')">${name}</button>`).join('')}</div>
 <div class="lp-stats">${stats.map(([key,n])=>`<div>${key}<strong>${fmt(n)}</strong></div>`).join('')}</div>
 <div class="lp-grid"><aside><h3>${t('Quantity needed by item','المطلوب حسب الصنف')}</h3>
 ${[...items].sort((a,b)=>b[1].open-a[1].open).map(([sku,r])=>`<div class="lp-item"><div><bdi>${esc(sku)}</bdi><strong>${fmt(r.open)}</strong></div>
 <progress max="${open}" value="${r.open}"></progress><small>${t('Booked','محجوز')} ${fmt(r.booked)} · ${t('To book','للحجز')} ${fmt(Math.max(0,r.open-r.booked))}</small></div>`).join('')}
 <details open><summary>${t('All pending by region','كل المعلّق حسب المنطقة')}</summary>${regionalChart(pos)}</details></aside>
 <div class="lp-list">${[...orders.values()].map(group=>`<article>
 <header><button class="po-link" onclick="openPO(${group[0].po_id})"><bdi>${esc(group[0].po_number)}</bdi> ↗</button>
 <span>${esc(group[0].region)}</span><strong>${fmt(group.reduce((n,l)=>n+l.outstanding_qty,0))} ${t('pcs','قطعة')}</strong></header>
 ${group.map(l=>`<div class="lp-line"><bdi>${esc(l.item_code)}</bdi><b>${fmt(l.outstanding_qty)}</b><small>${t('Booked','محجوز')} ${fmt(l.reserved_qty)}</small><time dir="ltr">${esc(l.due_date)}</time></div>`).join('')}</article>`).join('')||`<p>${t('No open lines for this selection','لا توجد بنود معلقة لهذا الاختيار')}</p>`}</div></div></section>`;
}
function balanceEditor(w){
 if(!user.is_admin)return '';
 const t=bilingual;
 return `<section class="lp-edit"><h3>${t('Open quantities','الكميات المتبقية')}</h3>
 ${w.balances.map(l=>`<details><summary><bdi>${esc(l.item_code)} · #${esc(l.line_no)}</bdi> · ${esc(l.due_date)} · ${fmt(l.remaining)} ${t('open','متبقي')} <b>${t('Edit open qty','تعديل المتبقي')} ✎</b></summary>
 <form onsubmit="saveOpenQty(event,${w.po_id},${l.id},${l.remaining})" data-sku="${esc(l.item_code)}">
 <p>${t('Ordered','المطلوب')} ${fmt(l.quantity)} · ${t('Received','المستلم')} ${fmt(l.received)} · ${t('Booked','المحجوز')} ${fmt(l.reserved)} · ${t('Cancelled','الملغى')} ${fmt(l.cancelled_qty||0)}</p>
 <label>${t('New open quantity','الكمية المتبقية الجديدة')} (${l.reserved}–${l.ceiling})<input required name="quantity" type="number" min="${l.reserved}" max="${l.ceiling}" value="${l.remaining}"></label>
 <label>${t('Reason','سبب التعديل')}<input required name="reason" maxlength="500"></label>
 <button class="primary">${t('Save correction','حفظ التصحيح')}</button><span role="alert"></span></form></details>`).join('')}
 ${w.edits?.length?`<details><summary>${t('Correction history','سجل التصحيحات')}</summary>${w.edits.map(x=>`<p><bdi>${esc(x.sku)} #${esc(w.balances.find(l=>l.id===x.line_id)?.line_no||x.line_id)} · ${x.previous} → ${x.target}</bdi> · ${esc(x.actor)} · ${esc(x.created)} UTC · ${esc(x.reason)}</p>`).join('')}</details>`:''}</section>`;
}
async function saveOpenQty(e,id,line,previous){
 e.preventDefault();
 const f=e.target,button=f.querySelector('button');
 button.disabled=true;
 try{
   await api('pos/'+id+'/lines/'+line+'/open-quantity','POST',{previous,quantity:Number(f.quantity.value),reason:f.reason.value,sku:f.dataset.sku});
   scheduleRows=null;
   await refresh();
   toast(bilingual('Open quantity updated','تم تحديث الكمية المتبقية'));
 }catch(error){button.disabled=false;f.querySelector('[role=alert]').textContent=error.message}
}
