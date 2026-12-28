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
  if(!need)continue;
  let gap=need;
  for(const batch of pools.get(item)||[]){
   if(batch.expiry<data.today||batch.expiry<l.due_date)continue;
   const take=Math.min(batch.free,gap);gap-=take;batch.free-=take;if(!gap)break
  }
  result.push({item,need,gap,month:l.due_date?.slice(0,7)||'—',po:l.po_id})
 }
 return result
}
function shortageGrid(period){
 const rows=stockNeeds().filter(x=>x.month.startsWith(period));
 const months=[...new Set(rows.map(x=>x.month))].sort(),items=new Map();
 for(const x of rows){
  if(!items.has(x.item))items.set(x.item,{need:0,gap:0,months:{}});
  const item=items.get(x.item);item.need+=x.need;item.gap+=x.gap;item.months[x.month]=(item.months[x.month]||0)+x.gap
 }
 const values=[...items].filter(([,x])=>x.gap).sort((a,b)=>b[1].gap-a[1].gap).map(([sku,x])=>[sku,x.need,x.need-x.gap,...months.map(m=>x.months[m]||0),x.gap]);
 const heads=[tr('item'),loc('Needed','المطلوب'),loc('Covered','المغطى'),...months,loc('Shortage','النقص')];
 return [heads,...values,[loc('Total','الإجمالي'),...heads.slice(1).map((_,i)=>values.reduce((n,r)=>n+r[i+1],0))]]
}
function inventoryLayout(main){
 const overview=main.querySelector('#overview4'),batch=main.querySelector('#batches4');
 if(!overview)return;
 if(inventorySelected)inventoryPage='batches';
 const title=main.querySelector('.page-title');
 const entries=[['overview',tr('overview')==='overview'?loc('Overview','نظرة عامة'):tr('overview')],['batches',loc('Batches','الدفعات')],['short',loc('Shortages','النقص')],...(isOwner()?[['odoo',loc('Odoo comparison','مقارنة أودو')]]:[])];
 const odoo=main.querySelector('#s-compare')?.closest('section');
 for(const el of main.children)if(el!==title){
  el.hidden=el===overview?inventoryPage!=='overview':el===batch?inventoryPage!=='batches':el===odoo?inventoryPage!=='odoo':inventoryPage!=='overview'&&!inventorySelected;
 }
 title.insertAdjacentHTML('afterend',tabs(entries,inventoryPage,'inventoryTab'));
 if(inventoryPage!=='odoo')title.insertAdjacentHTML('beforeend',stockLink());
 if(inventoryPage!=='short')return;
 const months=[...new Set(stockNeeds().map(x=>x.month))].sort();
 const host=document.createElement('section');main.append(host);host.className='s-panel';
 host.innerHTML=`<div class="bar4"><h3>${loc('Shortages by item','النقص حسب الصنف')}</h3><select aria-label="${loc('Period','الفترة')}"><option value="">${loc('All open POs','كل الأوامر المفتوحة')}</option>${[...new Set(months.map(m=>m.slice(0,4))),...months].map(x=>'<option>'+esc(x)+'</option>').join('')}</select>
 <button class="primary">${loc('Image','صورة')}</button><button class="secondary">Excel</button><button class="secondary">PDF</button></div>
 <p>${loc('Pieces still to book. Monthly columns show shortages after allocating free stock by due date.','الكميات غير المحجوزة. أعمدة الأشهر توضح النقص بعد تخصيص المخزون حسب الاستحقاق.')}</p><div id="needs"></div>`;
 const period=host.querySelector('select'),[png,xls,pdf]=host.querySelectorAll('button');
 period.onchange=()=>{
  const grid=shortageGrid(period.value),title=loc('Stock shortages','نقص المخزون')+' · '+period.selectedOptions[0].textContent;
  const area=host.querySelector('#needs');
  area.innerHTML=grid.length>2?releaseTable(grid[0],grid.slice(1)):loc('No shortages for this period','لا يوجد نقص لهذه الفترة');
  for(const btn of [png,xls,pdf])btn.disabled=grid.length<=2;
  xls.onclick=()=>workbook('Sial-stock',[[title],...grid]);
  const images=()=>gridImages(title,grid);
  pdf.onclick=()=>pdfPages(images(),'Sial-stock');
  png.onclick=()=>{
   const parts=images(),canvas=document.createElement('canvas');canvas.width=parts[0].width;canvas.height=parts.reduce((n,p)=>n+p.height,0);
   let top=0;for(const c of parts){canvas.getContext('2d').drawImage(c,0,top);top+=c.height}
   canvas.toBlob(b=>b?saveFile(b,'Sial-stock.png'):toast(loc('Choose a shorter period','اختر فترة أقصر')))
  };
  area.querySelectorAll('tbody tr:not(:last-child) td:first-child').forEach((cell,i)=>{
   const sku=grid[i+1][0],b=document.createElement('button');b.textContent=sku;b.className='po-link';cell.replaceChildren(b);
   b.onclick=()=>workspaceDialog(sku,stockNeeds().filter(x=>x.item===sku&&x.gap&&x.month.startsWith(period.value)).map(x=>'<p>'+orderLink(x.po)+' · '+esc(x.month)+' · '+fmt(x.gap)+'</p>').join(''))
  })
 };period.onchange()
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
 const session=user;
 try{
  const r=await api('daily?'+(day?'day='+day:''));if(user!==session)return;
  const me=r.people.find(p=>p.username===user.username)||{};
  const d=workspaceDialog(loc('Daily update','التحديث اليومي'),`<input type="date" value="${r.day}" max="${r.today}" onchange="dailyUpdate(this.value)">
  ${r.required?`<form id="daily4" class="form one">${[['done','What did you accomplish?','ماذا أنجزت؟'],['blockers','Problems','المشكلات'],['plans','Next steps','الخطوات القادمة']].map(([key,en,ar])=>`<label>${loc(en,ar)}<textarea name="${key}" ${key==='done'?'required maxlength="1200"':'maxlength="800"'}>${esc(me[key]||'')}</textarea></label>`).join('')}<button class="primary">${tr('save')}</button></form>
  ${isOwner()?'<h3>'+loc('Team updates','تحديثات الفريق')+' · '+r.people.filter(x=>x.done).length+' / '+r.people.length+'</h3>'+r.people.map(x=>'<details><summary>'+esc(x.username)+' · '+(x.done?loc('Submitted','تم الإرسال'):loc('Pending','معلق'))+'</summary><p>'+[x.done,x.blockers,x.plans].filter(Boolean).map(esc).join('<br>')+'</p></details>').join(''):''}`:loc('Friday off','الجمعة عطلة')}`);
  const form=d.querySelector('form');
  if(form)form.onsubmit=async e=>{e.preventDefault();try{await api('daily','POST',{day:r.day,...Object.fromEntries(new FormData(form))});d.close();updateReminder();toast(loc('Update saved','تم حفظ التحديث'))}catch(err){toast(err.message)}}
 }catch(err){toast(err.message)}
}
async function updateReminder(){
 const button=document.querySelector('#checkin4');if(!button)return;
 try{const r=await api('daily');button.classList.toggle('due4',r.required&&!r.people.find(x=>x.username===user?.username)?.done);
 button.textContent=button.classList.contains('due4')?loc('Daily update due','التحديث اليومي مطلوب'):loc('Daily update','التحديث اليومي')
 }catch{}
}
function flagOrders(root){
 if(!data?.pos||!user||!root.querySelectorAll)return;
 const active=can('issue_edit')?problemData.problems.filter(x=>x.status!=='resolved'):[];
 const byNumber=new Map(data.pos.map(p=>[String(p.number),p]));
 const mark=(el,p)=>{
  if(!p||el.dataset.flagged||el.closest('.week-tools,.builder,dialog,.page-title'))return;
  const issues=active.filter(x=>x.po_id===p.id),late=p.is_pending&&p.urgent;
  if(!late&&!issues.length)return;
  el.dataset.flagged='1';
  const panel=el.closest('article,tr,.po-row,.proof,.connected-journey,.asn-row,.pq-order')||el;
  panel.classList.add(issues.length?'problem4':'late4');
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
 header?.insertAdjacentHTML('beforeend','<button class="secondary" id="checkin4" onclick="dailyUpdate()">'+loc('Daily update','التحديث اليومي')+'</button>');updateReminder();
 if(view==='inventory')inventoryLayout(main);
 flagOrders(main)
};
new MutationObserver(records=>{
 for(const {target,addedNodes} of records)if([...addedNodes].some(n=>n.nodeType===1&&!n.classList.contains('badge4'))&&target.closest?.('main'))flagOrders(target)
}).observe(document.querySelector('#app'),{childList:true,subtree:true});
