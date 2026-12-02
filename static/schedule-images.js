'use strict';
let scheduleRows=null;
const scheduleFilters={region:'',item:'',kind:'pending',from:'',to:''};
let schedulePreviewVisible=false;
const scheduleRegionNames={East:'Eastern',West:'Western',South:'Southern',North:'Northern',Madinah:'Madinah',Qassim:'Qassim',Riyadh:'Riyadh'};

async function loadScheduleRows(){
  try{scheduleRows=(await api('reports/schedule-images')).rows||[];if(view==='reports')render()}
  catch(error){scheduleRows=[];toast(error.message)}
}
function scheduleImageBuilder(){
  if(!scheduleRows){loadScheduleRows();return '<section class="schedule-builder card"><h2>Shareable schedule images</h2><p class="hint">Loading current PO and booking quantities…</p></section>'}
  const regions=[...new Set(scheduleRows.map(r=>r.region))].sort(),items=[...new Set(scheduleRows.map(r=>r.item))].sort();
  const options=(values,selected)=>values.map(([value,label])=>`<option value="${esc(value)}" ${value===selected?'selected':''}>${esc(label)}</option>`).join('');
  return `<section class="schedule-builder card"><div class="schedule-heading"><div><span class="schedule-eyebrow">OPERATIONS REPORT STUDIO</span><h2>Shareable schedule images</h2><p>Choose your criteria, then generate one image ready to share.</p></div><span class="schedule-live">● Live quantities</span></div><div class="schedule-controls"><label>Show<select id="schedule-kind" onchange="updateScheduleImages()">${options([['pending','Pending to book'],['booked','Booked for delivery'],['overdue','Overdue pending']],scheduleFilters.kind)}</select></label><label>Region<select id="schedule-region" onchange="updateScheduleImages()">${options([['','Choose a region'],...regions.map(r=>[r,scheduleRegionNames[r]||r])],scheduleFilters.region)}</select></label><label>Item<select id="schedule-item" onchange="updateScheduleImages()">${options([['','All items'],...items.map(r=>[r,r])],scheduleFilters.item)}</select></label><label>From<input id="schedule-from" type="date" value="${esc(scheduleFilters.from)}" onchange="updateScheduleImages()"></label><label>To<input id="schedule-to" type="date" value="${esc(scheduleFilters.to)}" onchange="updateScheduleImages()"></label></div><div class="schedule-actions"><button class="primary" id="schedule-generate" type="button" onclick="generateScheduleImage()">Generate image</button><span class="schedule-note" id="schedule-note"></span></div><div id="schedule-previews"></div></section>`;
}
function updateScheduleImages(){
  for(const [key,id] of [['kind','schedule-kind'],['region','schedule-region'],['item','schedule-item'],['from','schedule-from'],['to','schedule-to']])scheduleFilters[key]=document.getElementById(id)?.value||'';
  if(document.activeElement?.id==='schedule-region')scheduleFilters.item='';
  schedulePreviewVisible=false;
  narrowScheduleChoices();
  paintScheduleImages();
}
function narrowScheduleChoices(){
  const eligible=(scheduleRows||[]).filter(r=>{
    const date=String(r.date||'');
    return (scheduleFilters.kind==='overdue'?r.kind==='pending'&&date&&date<new Date().toLocaleDateString('en-CA',{timeZone:'Asia/Riyadh'}):r.kind===scheduleFilters.kind)
      &&(!scheduleFilters.from||date>=scheduleFilters.from)&&(!scheduleFilters.to||date<=scheduleFilters.to);
  });
  const regionSelect=document.getElementById('schedule-region'),itemSelect=document.getElementById('schedule-item');
  if(!regionSelect||!itemSelect)return;
  const regions=[...new Set(eligible.filter(r=>!scheduleFilters.item||r.item===scheduleFilters.item).map(r=>r.region))].sort();
  const items=[...new Set(eligible.filter(r=>!scheduleFilters.region||r.region===scheduleFilters.region).map(r=>r.item))].sort();
  const fill=(select,values,selected,placeholder)=>{select.replaceChildren(new Option(placeholder,''),...values.map(value=>new Option(select===regionSelect?scheduleRegionNames[value]||value:value,value)));select.value=values.includes(selected)?selected:'';return select.value};
  scheduleFilters.region=fill(regionSelect,regions,scheduleFilters.region,'Choose a region');
  scheduleFilters.item=fill(itemSelect,items,scheduleFilters.item,'All items');
}
function generateScheduleImage(){
  if(!scheduleFilters.region){toast('Choose one region to generate its image');return}
  schedulePreviewVisible=true;paintScheduleImages();
}
function selectedScheduleRows(){
  const today=new Date().toLocaleDateString('en-CA',{timeZone:'Asia/Riyadh'});
  return (scheduleRows||[]).filter(r=>{
    const date=String(r.date||'');
    return (scheduleFilters.kind==='overdue'?r.kind==='pending'&&date&&date<today:r.kind===scheduleFilters.kind)
      &&(!scheduleFilters.region||r.region===scheduleFilters.region)
      &&(!scheduleFilters.item||r.item===scheduleFilters.item)
      &&(!scheduleFilters.from||date>=scheduleFilters.from)
      &&(!scheduleFilters.to||date<=scheduleFilters.to);
  });
}
function scheduleGroups(){
  const groups=new Map();
  for(const row of selectedScheduleRows()){
    const region=row.region||'Unassigned',date=row.date||'No date',item=row.item;
    if(!groups.has(region))groups.set(region,new Map());
    const dates=groups.get(region);if(!dates.has(date))dates.set(date,new Map());
    const items=dates.get(date);
    if(!items.has(item))items.set(item,{item,quantity:0,pcs_per_box:Number(row.pcs_per_box)||1,boxes_per_pallet:Number(row.boxes_per_pallet)||0,po_count:0,planned:false});
    const entry=items.get(item);entry.quantity+=Number(row.quantity)||0;entry.po_count++;entry.planned ||= row.date_source==='ASN planned delivery';
  }
  return [...groups].sort(([a],[b])=>a.localeCompare(b)).map(([region,dates])=>({region,dates:[...dates].sort(([a],[b])=>a.localeCompare(b)).map(([date,items])=>({date,items:[...items.values()].sort((a,b)=>a.item.localeCompare(b.item)).map(x=>({...x,boxes:Math.ceil(x.quantity/x.pcs_per_box),pallets:x.boxes_per_pallet?Math.ceil(Math.ceil(x.quantity/x.pcs_per_box)/x.boxes_per_pallet):null}))}))}));
}
function scheduleDate(date){if(date==='No date')return date;const d=new Date(`${date}T12:00:00Z`);return Number.isNaN(d.getTime())?date:d.toLocaleDateString('en-US',{day:'numeric',month:'long',year:'numeric',timeZone:'UTC'}).toUpperCase()}
function paintScheduleImages(){
  const target=document.getElementById('schedule-previews');if(!target)return;
  const groups=scheduleGroups(),count=selectedScheduleRows().length;
  const note=document.getElementById('schedule-note');
  note.textContent=scheduleFilters.region?`${count.toLocaleString()} matching PO line${count===1?'':'s'}`:'Choose a region to make one image';
  document.getElementById('schedule-generate').disabled=!scheduleFilters.region||!count;
  if(!schedulePreviewVisible){target.innerHTML='';return}
  target.innerHTML=groups.length?groups.slice(0,1).map((group,index)=>`<div class="schedule-preview-wrap"><div class="schedule-preview-top"><strong>${esc(scheduleRegionNames[group.region]||group.region)}</strong><button class="primary" onclick="downloadScheduleImage(${index})">Download PNG</button></div><div class="schedule-preview"><div class="schedule-preview-title"><strong>${esc((scheduleRegionNames[group.region]||group.region).toUpperCase())}</strong><span>${esc(scheduleFilters.kind==='booked'?'BOOKED FOR DELIVERY':scheduleFilters.kind==='overdue'?'OVERDUE PENDING':'PENDING TO BOOK')}</span></div>${group.dates.map(date=>`<div class="schedule-date">${esc(scheduleDate(date.date))}</div><table><thead><tr><th>ITEM</th><th>QTY (PCS)</th><th>BOXES</th><th>PALLETS</th></tr></thead><tbody>${date.items.map(item=>`<tr><td>${esc(item.item)}</td><td>${fmt(item.quantity)}</td><td>${fmt(item.boxes)}</td><td>${item.pallets===null?'—':fmt(item.pallets)}</td></tr>`).join('')}</tbody></table>`).join('')}<div class="schedule-preview-foot">SIAL LOGISTICS · ${esc(group.region)} · ${esc(scheduleFilters.kind==='booked'?'Planned ASN dates where available':'Current PO due dates')}</div></div></div>`).join(''):'<div class="schedule-empty">No matching quantities. Adjust the dates, region, item, or report type.</div>';
}
function downloadScheduleImage(index){
  const group=scheduleGroups()[index];if(!group)return;
  const width=1260,pad=34,rowHeight=84,headHeight=70,dateHeight=78,titleHeight=136,footHeight=68;
  const height=titleHeight+group.dates.reduce((sum,date)=>sum+dateHeight+headHeight+date.items.length*rowHeight,0)+footHeight;
  const canvas=document.createElement('canvas');canvas.width=width*2;canvas.height=height*2;
  const ctx=canvas.getContext('2d');ctx.scale(2,2);ctx.fillStyle='#ffffff';ctx.fillRect(0,0,width,height);
  ctx.fillStyle='#143b36';ctx.fillRect(0,0,width,titleHeight);ctx.fillStyle='#4cc4a6';ctx.fillRect(0,0,12,titleHeight);
  ctx.textBaseline='middle';ctx.fillStyle='#fff';ctx.font='bold 54px Arial, sans-serif';ctx.textAlign='left';ctx.fillText((scheduleRegionNames[group.region]||group.region).toUpperCase(),pad,titleHeight/2);
  ctx.font='27px Arial, sans-serif';ctx.textAlign='right';ctx.fillStyle='#d4e7e0';ctx.fillText((scheduleFilters.kind==='booked'?'BOOKED FOR DELIVERY':scheduleFilters.kind==='overdue'?'OVERDUE PENDING':'PENDING TO BOOK'),width-pad,titleHeight/2);
  let y=titleHeight;const columns=[0,440,730,1000,1260],headers=['ITEM','QTY (PCS)','BOXES','PALLETS'];
  for(const date of group.dates){
    ctx.fillStyle='#236755';ctx.fillRect(0,y,width,dateHeight);ctx.fillStyle='#fff';ctx.textAlign='center';ctx.font='bold 37px Arial, sans-serif';ctx.fillText(scheduleDate(date.date),width/2,y+dateHeight/2);y+=dateHeight;
    ctx.fillStyle='#dcefe9';ctx.fillRect(0,y,width,headHeight);ctx.fillStyle='#173a34';ctx.font='bold 30px Arial, sans-serif';headers.forEach((h,i)=>ctx.fillText(h,(columns[i]+columns[i+1])/2,y+headHeight/2));y+=headHeight;
    date.items.forEach((item,i)=>{ctx.fillStyle=i%2?'#eaf3f0':'#fff';ctx.fillRect(0,y,width,rowHeight);ctx.strokeStyle='#b7cfc6';ctx.lineWidth=1;for(const x of columns.slice(1,-1)){ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x,y+rowHeight);ctx.stroke()}ctx.fillStyle='#173a34';ctx.font='bold 36px Arial, sans-serif';ctx.fillText(item.item,(columns[0]+columns[1])/2,y+rowHeight/2);ctx.font='36px Arial, sans-serif';[fmt(item.quantity),fmt(item.boxes),item.pallets===null?'—':fmt(item.pallets)].forEach((v,j)=>ctx.fillText(v,(columns[j+1]+columns[j+2])/2,y+rowHeight/2));y+=rowHeight});
  }
  ctx.fillStyle='#143b36';ctx.fillRect(0,y,width,footHeight);ctx.fillStyle='#d4e7e0';ctx.font='23px Arial, sans-serif';ctx.textAlign='left';ctx.fillText('SIAL LOGISTICS  ·  '+(scheduleFilters.kind==='booked'?'Planned ASN delivery where available':'Current PO due dates'),pad,y+footHeight/2);ctx.textAlign='right';ctx.fillText(new Date().toLocaleDateString('en-CA',{timeZone:'Asia/Riyadh'}),width-pad,y+footHeight/2);
  const link=document.createElement('a');link.href=canvas.toDataURL('image/png');link.download=`sial-${group.region.toLowerCase().replace(/[^a-z0-9]+/g,'-')}-${scheduleFilters.kind}.png`;link.click();
}
