'use strict';
function saveFile(blob,name){
 const link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download=name;
 document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),60000);
}
// Embed the same canvas pages shown in the preview so Arabic shaping is preserved.
function pdfPages(pages,name){
 const chunks=[],offsets=[0];let length=0;
 function write(s){const bytes=typeof s==='string'?new TextEncoder().encode(s):s;chunks.push(bytes);length+=bytes.length}
 function obj(id,s){offsets[id]=length;write(id+' 0 obj\n'+s)}
 write('%PDF-1.4\n');
 obj(1,'<< /Type /Catalog /Pages 2 0 R >>\nendobj\n');
 const kids=[];
 for(const c of pages){
  const i=kids.length;kids.push((3+i*3)+' 0 R');
  const id=3+i*3,w=c.width>c.height?842:595,h=c.width>c.height?595:842;
  const scale=Math.min(w/c.width,h/c.height),a=c.width*scale,b=c.height*scale;
  const stream='q '+a+' 0 0 '+b+' '+(w-a)/2+' '+(h-b)+' cm /Im Do Q\n';
  obj(id,'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 '+w+' '+h+'] /Resources << /XObject << /Im '+(id+2)+' 0 R >> >> /Contents '+(id+1)+' 0 R >>\nendobj\n');
  obj(id+1,'<< /Length '+stream.length+' >>\nstream\n'+stream+'endstream\nendobj\n');
  const bytes=Uint8Array.from(atob(c.toDataURL('image/jpeg',.95).split(',')[1]),x=>x.charCodeAt(0));
  obj(id+2,'<< /Type /XObject /Subtype /Image /Width '+c.width+' /Height '+c.height+' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length '+bytes.length+' >>\nstream\n');
  write(bytes);write('\nendstream\nendobj\n')
 }
 if(!kids.length)return toast(loc('No records to export','لا توجد بيانات للتصدير'));
 obj(2,'<< /Type /Pages /Count '+kids.length+' /Kids ['+kids.join(' ')+'] >>\nendobj\n');
 const xref=length;write('xref\n0 '+offsets.length+'\n0000000000 65535 f \n');
 offsets.slice(1).forEach(n=>write(String(n).padStart(10,'0')+' 00000 n \n'));
 write('trailer\n<< /Size '+offsets.length+' /Root 1 0 R >>\nstartxref\n'+xref+'\n%%EOF\n');
 saveFile(new Blob(chunks,{type:'application/pdf'}),name+'.pdf')
}
const face=' "Avenir Next", "Segoe UI", Tahoma, sans-serif';
function executive(r,groups,hidden,mode){
 const list=id=>{const g=groups.find(g=>g.id===id);return !g||hidden.has(id)?[]:g.rows.filter((_,i)=>!g.omit.has(i))};
 const rtl=lang==='ar',pages=[],ink='#0d302c',green='#00654d',red='#913626';
 let c,y;
 function box(x,top,w,h,color){c.fillStyle=color;c.fillRect(rtl?900-x-w:x,top,w,h)}
 function text(s,x,top,size=20,color=ink,max=800,weight=600){
  c.fillStyle=color;c.font=weight+' '+size+'px'+face;c.textAlign=rtl?'right':'left';c.fillText(String(s),rtl?900-x:x,top,max)
 }
 function page(){
  const canvas=document.createElement('canvas');canvas.width=1800;canvas.height=2548;pages.push(canvas);
  c=canvas.getContext('2d');c.scale(2,2);c.direction=rtl?'rtl':'ltr';
  box(0,0,900,1274,'white');box(0,0,900,9,green);
  text('SIAL MEDICAL',48,56,19,green);text(r.start+'   —   '+r.end,555,56,18,green,300);
  text(loc('Weekly operations','التقرير الأسبوعي'),48,116,42);
  box(48,1210,804,2,'#dae9e4');text('Sial Logistics',48,1245,17,green);y=155
 }
 function need(h){if(!c||y+h>1190)page()}
 function heading(s,n=''){need(100);text(s,48,y+26,25,ink,570);text(n,640,y+25,18,green,212);y+=48}
 function line(s,accent=green){
  const parts=String(s).split(/\s+/);let part='';
  function draw(){need(36);box(48,y,4,29,accent);text(part,68,y+21,18,ink,780,500);y+=34}
  for(const word of parts){need(36);c.font='500 18px'+face;if(part&&c.measureText(part+' '+word).width>770){draw();part=''}part+=(part?' ':'')+word}
  if(part)draw()
 }
 const del=list('del'),orders=list('orders'),proof=list('proof'),issues=list('issues');
 const sum=(a,k)=>a.reduce((s,x)=>s+Number(x[k]||0),0);
 const cash=(a,k)=>'SAR '+sum(a,k).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})+(a.some(x=>x[k]==null||x[k]==='')?' *':'');
 const ids=new Set(orders.map(x=>x.po)),ordered=r.details.filter(d=>ids.has(d.po));
 const cards=[[orders.length,loc('New POs','أوامر جديدة')],[new Set(del.map(x=>x.po)).size,loc('POs delivered','أوامر مسلمة')],[list('asns').length,loc('ASNs updated','إشعارات شحن محدثة')],[list('gr').length,loc('GRs issued','استلامات صادرة')],[list('created').length,loc('New issues','مشكلات جديدة')],[issues.length,loc('Unresolved','غير محلولة')]].filter(x=>x[0]);
 if(!hidden.has('summary')&&cards.length){
  need(180);const cols=cards.length>4?3:cards.length,w=814/cols;
  cards.forEach(([v,k],i)=>{const x=48+(i%cols)*w,top=y+Math.floor(i/cols)*90;box(x,top,w-10,80,i===0?green:'#e6f3ed');text(fmt(v),x+16,top+36,30,i?'#14503c':'white',w-40);text(k,x+16,top+64,16,i?ink:'white',w-36)});
  y+=Math.ceil(cards.length/cols)*90+8
 }
 function section(id,color=green){
  const g=groups.find(x=>x.id===id),a=list(id);if(!a.length)return;
  heading(g.title,a.length);
  for(const row of a)line(g.cells(row).filter(Boolean).join('   ·   '),color);y+=12
 }
 section('issues',red);section('plans');section('stock',red);section('notes');
 if(proof.length){heading(loc('Documents needed','المستندات المطلوبة'),data.today);line(['MRR','RCV'].map(k=>k+'   '+fmt(proof.filter(x=>x.kind===k).length)).join('      /      '))}
 function bars(a,title,values,k){
  if(!a.length)return;
  heading(title,cash(values,k));const items=new Map();
  for(const x of a)items.set(x.item,(items.get(x.item)||0)+Number(x.qty));
  const max=Math.max(...items.values(),1);
  for(const [item,n] of [...items].sort((a,b)=>b[1]-a[1])){
   need(38);text(item,48,y+20,18,ink,170);box(235,y+6,448,13,'#e8f3ed');box(235,y+6,448*n/max,13,green);text(fmt(n),710,y+21,19,ink,140);y+=35
  }
  line(fmt(sum(a,'qty'))+' '+loc('pieces','قطعة'));
  if(values.some(x=>x[k]==null||x[k]===''))line(loc('* Unpriced lines excluded','* لا تشمل القيمة البنود غير المسعّرة'),red);
  y+=12
 }
 bars(del,loc('Delivered items','الأصناف المسلمة'),del,'amount');
 bars(ordered,loc('New orders','الأوامر الجديدة'),orders,'value');
 section('team');
 if(mode==='detail')for(const id of ['del','orders','gr','asns','created','proof'])section(id);
 for(let i=0;i<pages.length;i++){c=pages[i].getContext('2d');text((i+1)+' / '+pages.length,776,1245,16)}
 return pages
}
async function drawWeek(week='',live=false,rolling=false){
 const host=document.querySelector('#s-report');if(!host)return;
 const q=new URLSearchParams({ar:lang==='ar',live,rolling});if(week)q.set('week',week);
 const wait=document.createElement('progress');host.replaceChildren(wait);
 try{
  const r=await api('reports/weekly?'+q);if(!wait.isConnected)return;
  const groups=weekModel(r),key='sial-brief:'+user.username;
  for(const [id,title,rows,cells] of [
   ['plans',loc('Next steps','الخطوات القادمة'),[],x=>x],
   ['asns',loc('ASNs updated','إشعارات الشحن المحدثة'),r.activity.asns,x=>[x.asn,x.po]],
   ['created',loc('New issues','المشكلات الجديدة'),r.activity.created||[],x=>[x.po,x.remarks]],
   ['team',loc('Team highlights','إنجازات الفريق'),r.activity.team||[],x=>[x.username,x.day,x.done,x.blockers&&loc('Problem — ','مشكلة — ')+x.blockers,x.plans&&loc('Next — ','التالي — ')+x.plans]]
  ])groups.push({id,title,rows,cells,omit:new Set()});
  groups.find(g=>g.id==='team').rows.forEach((x,i)=>groups.at(-1).omit.add(i));
  let hidden=new Set(),pages=[];
  try{hidden=new Set(JSON.parse(localStorage.getItem(key)||'[]'))}catch{}
  host.innerHTML=`<div class="week-tools s-panel"><div class="bar4">
   <label>${loc('Week starting','بداية الأسبوع')}<input type="date" id="week-start" value="${r.start}"></label>
   <button class="secondary" id="recent">${loc('Last 7 days','آخر ٧ أيام')}</button>
   <label>${loc('Format','التنسيق')}<select id="format"><option value="brief">${loc('Executive summary','ملخص الإدارة')}</option><option value="detail">${loc('Detailed','تفصيلي')}</option></select></label>
   <button class="primary" id="pdf">${loc('Download PDF','تنزيل PDF')}</button></div>
   <div class="bar4"><details><summary>${loc('Previous weeks','الأسابيع السابقة')}</summary>${r.archive.map(w=>'<button class="secondary" onclick="drawWeek(\''+w+'\')">'+w+'</button>').join('')}</details>
   <a href="/api/reports/weekly.xlsx?week=${r.start}&live=${live}&ar=${lang==='ar'}&rolling=${rolling}">${loc('All transactions · Excel','كل العمليات · Excel')}</a></div></div>
   <div class="builder"><section class="s-panel"><h3>${loc('Include in PDF','محتويات التقرير')}</h3><div id="sections"></div>
   <button class="secondary" id="pref">${loc('Save preferences','حفظ التفضيلات')}</button>
   <form id="add-line"><select name="section">${groups.filter(g=>['plans','notes','stock'].includes(g.id)).reverse().map(g=>'<option value="'+g.id+'">'+esc(g.title)+'</option>').join('')}</select>
   <textarea required name="detail" placeholder="${loc('Add your text','أضف النص')}"></textarea><input type="number" name="qty" min="1" placeholder="${loc('Shortage qty','كمية النقص')}" hidden><input type="date" name="eta" hidden><button class="primary">${loc('Add','إضافة')}</button></form>
   </section><div><div id="page-count"></div><div id="preview4"></div></div></div>`;
  const get=s=>host.querySelector(s);
  function preview(){
   pages=executive(r,groups,hidden,get('#format').value);
   get('#preview4').replaceChildren(...pages);
   get('#page-count').textContent=pages.length?loc('Preview · pages ','معاينة · صفحات ')+pages.length:loc('No activity selected. Add a next step or choose a different week.','لا يوجد نشاط محدد. أضف خطوة قادمة أو اختر أسبوعاً آخر.');
   get('#pdf').disabled=!pages.length
  }
  function options(){
   get('#sections').innerHTML=[{title:loc('Summary','الملخص'),id:'summary',rows:[]},...groups].map(g=>`<div class="choice4"><label><input type="checkbox" data-id="${g.id}" ${hidden.has(g.id)?'':'checked'}>${esc(g.title)}</label>${g.rows.length?'<button title="'+loc('Select rows','تحديد الصفوف')+'" '+(hidden.has(g.id)?'disabled':'')+' class="secondary" data-edit="'+g.id+'">'+(g.rows.length-g.omit.size)+' / '+g.rows.length+'</button>':''}</div>`).join('');
   preview()
  }
  get('#sections').onchange=e=>{
   const id=e.target.dataset.id;
   hidden[e.target.checked?'delete':'add'](id);
   options()
  };
  get('#sections').onclick=e=>{
   const g=groups.find(g=>g.id===e.target.dataset.edit);if(!g)return;
   workspaceDialog(g.title,`<div class="bar4"><input type="search" placeholder="${loc('Search','بحث')}"><button class="secondary" data-all="1">${loc('All','الكل')}</button><button class="secondary" data-all="0">${loc('None','إلغاء الكل')}</button></div><div class="choices4">${g.rows.map((x,i)=>'<label><input type="checkbox" value="'+i+'" '+(g.omit.has(i)?'':'checked')+'><bdi>'+esc(g.cells(x).filter(Boolean).join(' · '))+'</bdi></label>').join('')}</div><button class="primary" onclick="this.closest('dialog').close()">${loc('Done','تم')}</button>`);
   const dialog=document.querySelector('#workspace-dialog'),rows=[...dialog.querySelectorAll('label')];
   dialog.querySelector('input').oninput=e=>rows.forEach(l=>l.hidden=!l.textContent.toLowerCase().includes(e.target.value.toLowerCase()));
   dialog.querySelectorAll('[data-all]').forEach(b=>b.onclick=()=>rows.forEach(l=>{if(!l.hidden)l.firstChild.checked=b.dataset.all==='1'}));
   dialog.onclose=()=>{g.omit=new Set(rows.filter(l=>!l.firstChild.checked).map(l=>+l.firstChild.value));options()}
  };
  get('#pdf').onclick=()=>pdfPages(pages,'Sial-'+r.start);
  get('#week-start').onchange=e=>drawWeek(e.target.value,true,true);
  get('#recent').onclick=()=>drawWeek(new Date(Date.parse(data.today)-518400000).toISOString().slice(0,10),true,true);
  get('#format').onchange=preview;
  get('#pref').onclick=()=>{localStorage.setItem(key,JSON.stringify([...hidden]));toast(loc('Saved','تم الحفظ'))};
  const f=get('#add-line');
  f.section.onchange=()=>{f.qty.hidden=f.eta.hidden=f.section.value!=='stock';f.qty.required=!f.qty.hidden};
  f.onsubmit=e=>{e.preventDefault();const id=f.section.value;if(!f.detail.value.trim())return;
   groups.find(g=>g.id===id).rows.push([f.detail.value.trim(),...(id==='stock'?[fmt(f.qty.value),f.eta.value]:[])]);hidden.delete(id);f.reset();f.section.onchange();options()};
  options()
 }catch(e){host.textContent=e.message}
}
