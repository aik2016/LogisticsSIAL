function bookRegion(region=''){
 const pending=(data.pos||[]).filter(p=>p.is_outstanding);
 const regions=[...new Set(pending.map(p=>p.region).filter(Boolean))].sort();
 const orders=pending.filter(p=>p.region===region).sort(poDateOrder);
 const fields=orders.map(p=>{
   const lines=data.lines.filter(l=>l.po_id===p.id&&l.outstanding_qty>l.reserved_qty);
   const asn=!!p.asn_number||!p.number.startsWith('300')||/nupco|نوبكو/i.test([p.address,p.address_ar].join(' '));
   return `<details class="regional-order" data-po="${p.id}"><summary>${user.is_admin?'<input type="checkbox" aria-label="Select for assignment" class="region-pick">':''}<strong>${esc(p.number)}</strong><span>${esc(p.address_ar||p.address||p.customer)}</span><small>${esc(p.due_date||'')} · ${fmt(p.unbooked_qty)} pcs</small></summary>
   ${lines.map(l=>`<section><b>${esc(l.item_code)}</b> · ${fmt(l.outstanding_qty)} remaining · ${fmt(l.reserved_qty)} booked
   ${(data.batches||[]).filter(b=>b.item_code===l.item_code&&b.free_quantity>0).map(b=>`<label class="lot-entry"><span>${esc(b.batch_no)} · ${esc(b.mfg_date||'')} → ${esc(b.expiry_date||'')}</span><small data-free-for="${b.id}">${fmt(b.free_quantity)} free</small><input aria-label="Book pieces" type="number" min="0" max="${Math.min(b.free_quantity,l.outstanding_qty-l.reserved_qty)}" placeholder="0" data-line="${l.id}" data-batch="${b.id}"></label>`).join('')||'<p>Free stock: 0</p>'}</section>`).join('')}
   <div class="form">${asn?field('asn_number','ASN ID')+field('asn_date','ASN date','date'):field('shipment_date','Shipment date','date')}</div></details>`;
 }).join('');
 shell(`<button class="secondary" onclick="go('open')">← ${tr('open')}</button><div class="region-toolbar">${select('region',tr('region'),choices([['','Choose region'],...regions.map(r=>[r,r])],region),'onchange="bookRegion(this.value)"')}<small>Any due date</small></div><form onsubmit="submitRegional(event)" oninput="regionStock(this)">${fields}${orders.length?`<button class="primary">Book selected quantities</button>${user.is_admin?`<div class="region-toolbar">${select('to',tr('assignTo'),choices([['','Select user'],...users.filter(u=>u.active&&u.role!=='warehouse').map(u=>[u.username,u.username])]))}<button type="button" class="secondary" onclick="assignRegional(this.form)">Assign selected POs</button></div>`:''}`:''}</form>`,bilingual('Book by region','الحجز حسب المنطقة'));
}
function regionStock(form){
 const used=new Map();
 for(const i of form.querySelectorAll('[data-batch]'))used.set(i.dataset.batch,(used.get(i.dataset.batch)||0)+Number(i.value||0));
 for(const el of form.querySelectorAll('[data-free-for]')){
 const id=el.dataset.freeFor,free=data.batches.find(b=>String(b.id)===id).free_quantity-(used.get(id)||0);
 el.textContent=fmt(free)+' free';el.classList.toggle('late-date',free<0);
 }
}
async function submitRegional(e){
 e.preventDefault();const orders=[];
 for(const el of e.target.querySelectorAll('[data-po]')){
 const lines=[...el.querySelectorAll('[data-line]')].filter(i=>Number(i.value)>0).map(i=>({po_line_id:Number(i.dataset.line),batch_id:Number(i.dataset.batch),quantity:Number(i.value)}));
 if(lines.length)orders.push({po_id:Number(el.dataset.po),lines,...Object.fromEntries([...el.querySelectorAll('[name]')].filter(i=>i.value).map(i=>[i.name,i.value]))});
 }
 if(!orders.length)return toast('Enter quantities to book');
 try{await api('pos/regional-booking','POST',{region:document.querySelector('.region-toolbar select').value,orders});await refresh();toast('Booked')}catch(err){toast(err.message)}
}
function poDateOrder(a,b){
 const today=new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Riyadh'});
 function rank(d){return !d?2:d<today?1:0}
 const x=a.due_date||'',y=b.due_date||'';
 return rank(x)-rank(y)||(rank(x)===1?y.localeCompare(x):x.localeCompare(y))||String(a.number).localeCompare(String(b.number));
}
function evidencePanel(p,docs){
 return docs.filter(d=>d.evidence).map(d=>{
 const r=JSON.parse(d.evidence);
 return `<details class="card"><summary>${esc(d.document_type)} · ${esc(r.asn||r.invoice||d.filename)} · ${esc(r.result)}</summary>
 <p>${[r.status,r.delivery,r.time,r.destination,r.pallets&&r.pallets+' pallets',r.created&&'Created '+r.created].filter(Boolean).map(esc).join(' · ')}</p>
 ${(r.lines||[]).map(l=>`<p><b>${esc(l.number)} · ${esc(l.item)}</b> · ${fmt(l.booked)} booked<br>${l.batches.map(b=>[b.batch,fmt(b.quantity)+' '+b.unit,b.manufactured,b.expires,b.shelf_life].map(esc).join(' · ')).join('<br>')}</p>`).join('')}</details>`;
 }).join('');
}
function printShortages(){
 const source=document.querySelector('.shortage-strip table');
 const popup=window.open('','_blank');
 if(!popup||!source)return;
 const doc=popup.document;
 doc.title='Monthly inventory shortages';
 doc.documentElement.dir=document.documentElement.dir;
 const heading=doc.createElement('h1');heading.textContent=bilingual('Monthly inventory shortages','نقص المخزون الشهري');
 const style=doc.createElement('style');style.textContent='body{font:12pt Arial;color:#162d50}table{width:100%;border-collapse:collapse}th,td{text-align:start;padding:8px;border-bottom:1px solid #ccc}thead{display:table-header-group}';
 doc.head.append(style);doc.body.append(heading);
 const copy=source.cloneNode(true);copy.querySelectorAll('tr').forEach(row=>{row.hidden=false;row.style.display='';});doc.body.append(copy);popup.focus();popup.print();
}
async function saveRemarks(e,id){
 e.preventDefault();
 try{await api('pos/'+id+'/remarks','POST',{text:e.target.remarks.value,previous:e.target.remarks.defaultValue});await refresh()}catch(err){toast(err.message)}
}

async function assignRegional(form){
 const ids=[...form.querySelectorAll('.region-pick:checked')].map(i=>Number(i.closest('[data-po]').dataset.po));
 if(!ids.length||!form.to.value)return toast('Select orders and an assignee');
 try{await api('asn-assignments','POST',{po_ids:ids,requested_pdf:'auto',assigned_to:form.to.value});await refresh();toast('Assignments sent')}catch(err){toast(err.message)}
}
