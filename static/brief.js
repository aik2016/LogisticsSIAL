'use strict';
function saveFile(blob,name){
 const link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download=name;
 document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),60000);
}
// Embed the same canvas pages shown in the preview so Arabic shaping is preserved.
function pdfPages(pages,name){
 if(!permitted('export'))return toast(loc('Export access required','تحتاج إلى صلاحية التصدير'));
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
const face=' Inter, Cairo, "Avenir Next", "Segoe UI", Tahoma, sans-serif';

function briefDates(start,end,locale){
 const date=new Intl.DateTimeFormat(locale==='ar'?'ar-SA-u-ca-gregory-nu-latn':'en-GB',
  {day:'numeric',month:'short',year:'numeric',timeZone:'UTC'});
 return date.formatRange(new Date(start),new Date(end))
}
function executive(r,groups,hidden,mode,locale){
 const list=id=>{const g=groups.find(g=>g.id===id);return !g||hidden.has(id)?[]:g.rows.filter((_,i)=>!g.omit.has(i))};
 const rtl=locale==='ar',t=(en,ar)=>locale===lang?loc(en,ar):rtl?ar:en;
 const number=new Intl.NumberFormat(rtl?'ar-SA-u-nu-latn':'en-US').format;
 const labels=new Map(weekModel(r,t,number).map(g=>[g.id,g]));
 const pages=[],ink='#0d302c',green='#00654d',red='#913626';
 let c,y;
 function box(x,top,w,h,color,radius=0){
  c.fillStyle=color;c.beginPath();c.roundRect(rtl?900-x-w:x,top,w,h,radius);c.fill()
 }
 function text(s,x,top,size=20,color=ink,max=800,weight=600){
  c.fillStyle=color;c.font=weight+' '+size+'px'+face;c.textAlign=rtl?'right':'left';c.fillText(String(s),rtl?900-x:x,top,max)
 }
 function page(){
  const canvas=document.createElement('canvas');canvas.width=1800;canvas.height=2548;pages.push(canvas);
  c=canvas.getContext('2d');c.scale(2,2);c.direction=rtl?'rtl':'ltr';
  box(0,0,900,1274,'white');box(0,0,900,138,'#073e34');
  box(48,34,10,10,'#b1f465',5);
  text('SIAL MEDICAL',68,46,17,'#def5e6',260);
  text(briefDates(r.start,r.end,locale),550,46,18,'#def5e6',300);
  text(t('Weekly operations','التقرير الأسبوعي'),48,104,42,'white');
  box(48,1210,804,2,'#dae9e4');text('Sial Logistics',48,1245,17,green);y=162
 }
 function need(h){if(!c||y+h>1190)page()}
 function heading(s,n='',color=green){
  need(88);text(s,48,y+26,24,ink,530);text(n,602,y+25,19,color,248);y+=44
 }
 function line(s,accent=green){
  const parts=String(s).split(/\s+/);let part='';
  function draw(){need(36);box(48,y,4,28,accent,2);text(part,68,y+21,18,ink,780,500);y+=34}
  for(const word of parts){need(36);c.font='500 18px'+face;if(part&&c.measureText(part+' '+word).width>770){draw();part=''}part+=(part?' ':'')+word}
  if(part)draw()
 }
 const del=list('del'),orders=list('orders'),proof=list('proof'),issues=list('issues');
 const sum=(a,k)=>a.reduce((s,x)=>s+Number(x[k]||0),0);
 const incomplete=(a,k)=>a.some(x=>x[k]==null||x[k]===''||(k==='value'&&!Number(x[k])));
 const cash=(a,k)=>'SAR '+sum(a,k).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})+(incomplete(a,k)?' *':'');
 const ids=new Set(orders.map(x=>x.po)),ordered=r.details.filter(d=>ids.has(d.po));
 const cards=[
  [new Set(list('added').map(x=>x.PO)).size,t('POs added','أوامر مضافة')],
  [new Set(del.map(x=>x.po)).size,t('POs delivered','أوامر مسلمة')],
  [new Set(list('asns').map(x=>x.ASN)).size,t('ASNs accepted','إشعارات معتمدة')],
  [list('gr').length,t('GRs issued','إشعارات استلام صادرة')],
  [list('created').length,t('New issues','مشكلات جديدة')],
  [issues.length,t('Unresolved','غير محلولة'),true]
 ].filter(x=>x[0]);
 if(!hidden.has('summary')&&cards.length){
  need(180);const cols=cards.length>4?3:cards.length;
  cards.forEach(([v,k,warn],i)=>{
   const row=Math.floor(i/cols),w=814/Math.min(cards.length-row*cols,cols),x=48+(i%cols)*w,top=y+row*90;
   box(x,top,w-10,80,warn?'#ffe9df':i?'#e9f5ef':'#d2f7ca',12);
   text(number(v),x+16,top+36,30,warn?red:ink,w-40);text(k,x+16,top+64,16,warn?red:green,w-36)
  });
  y+=Math.ceil(cards.length/cols)*90+8
 }
 function section(id,color=green){
  const g=labels.get(id),a=list(id);if(!a.length||!g)return;
  heading(g.title,a.length,color);
  for(const row of a)line(g.cells(row).filter(v=>v!=null&&v!=='').join('   ·   '),color);
  y+=12
 }
 const checks=list('uploads');
 if(checks.length){
  heading(t('GR invoices · current answers','فواتير الاستلام · الإجابات الحالية'),number(checks.length));
  line(['yes','no',''].map(a=>invoiceAnswerLabel(a,t)+'  '+number(checks.filter(x=>x.answer===a).length)).join('     /     '));
  y+=12
 }
 section('issues',red);section('plans');section('stock',red);section('notes');
 if(proof.length){
  heading(t('Documents needed','المستندات المطلوبة'),data.today);
  line(['MRR','RCV'].map(k=>[k,proof.filter(x=>x.kind===k).length]).filter(([,n])=>n).map(([k,n])=>k+'   '+number(n)).join('      /      '));
  y+=12
 }
 function bars(a,title,values,k,subtitle){
  if(!a.length)return;
  heading(title,subtitle??cash(values,k));const items=new Map();
  for(const x of a)items.set(x.item,(items.get(x.item)||0)+Number(x.qty));
  const max=Math.max(...items.values(),1);
  for(const [item,n] of [...items].sort((a,b)=>b[1]-a[1])){
   if(y+38>1190){page();heading(title,t('Continued','تابع'))}
   text(item,48,y+20,18,ink,170);box(235,y+6,448,13,'#e8f3ed',6);box(235,y+6,448*n/max,13,green,6);text(number(n),710,y+21,19,ink,140);y+=35
  }
  line(number(sum(a,'qty'))+' '+t('pieces','قطعة'));
  if(!subtitle&&incomplete(values,k))line(t('* Unpriced lines excluded','* لا تشمل القيمة البنود غير المسعّرة'),red);
  y+=12
 }
 bars(del,t('Delivered items','الأصناف المسلمة'),del,'amount');
 const added=list('added'),asns=list('asns'),changes=list('amended'),stock=list('adjustments');
 bars(added.map(x=>({item:x.SKU,qty:x.Ordered})),t('POs added this week','الأوامر المضافة هذا الأسبوع'),added,'Amount');
 const moves=new Set(asns.filter(x=>x.Event==='rescheduled').map(x=>x.ASN)).size;
 if(moves)heading(t('Rescheduled shipments','الشحنات المؤجلة'),number(moves)+' ASN');
 const booked=asns.filter(x=>x.BookedInPeriod);
 bars(booked.map(x=>({item:x.SKU,qty:x.Quantity})),t('New bookings','الحجوزات الجديدة'),[],null,number(new Set(booked.map(x=>x.ASN)).size)+' ASN');
 if(changes.length){
  heading(t('Amended orders','الأوامر المعدّلة'),number(new Set(changes.map(x=>x.PO)).size));
  line(t('Net change in pieces','صافي التغيير بالقطع')+'  '+number(sum(changes,'New')-sum(changes,'Old')))
 }
 if(stock.length)line(t('Stock to verify today','مخزون للتحقق اليوم')+'  ·  '+number(sum(stock,'quantity'))+' '+t('pieces','قطعة'),red);
 bars(ordered,t('POs by issue date','حسب تاريخ الإصدار'),orders,'value');
 section('team');
 if(mode==='detail')for(const id of ['del','orders','gr','uploads','asns','added','amended','adjustments','created','proof'])section(id);
 else if(hidden.has('summary')){
  for(const id of ['gr','created'])if(list(id).length)heading(labels.get(id).title,list(id).length)
 }
 for(let i=0;i<pages.length;i++){c=pages[i].getContext('2d');text((i+1)+' / '+pages.length,776,1245,16)}
 return pages
}

async function drawWeek(week='',live=false,rolling=false){
 const host=document.querySelector('#s-report');if(!host)return;
 const config=policy();
 if(!config.weekly){host.textContent=loc('Weekly reports are off','التقارير الأسبوعية متوقفة');return}
 const reportLang=config.reportLanguage==='auto'?lang:config.reportLanguage;
 const q=new URLSearchParams({ar:reportLang==='ar',live,rolling});if(week)q.set('week',week);
 const wait=document.createElement('progress');host.replaceChildren(wait);
 try{
  const r=await api('reports/weekly?'+q);await document.fonts.ready;if(!wait.isConnected)return;
  const groups=weekModel(r),team=groups.find(g=>g.id==='team');
  // Private staff entries require an explicit selection for each report.
  team?.rows.forEach((x,i)=>team.omit.add(i));
  const optionsList=[{title:loc('Summary','الملخص'),id:'summary',rows:[]},...groups];
  const defaults=()=>new Set(optionsList.filter(g=>!config.sections.includes(g.id)||g.id==='orders'&&config.sections.includes('added')&&r.accepted?.some(x=>x.Event==='PO')).map(g=>g.id));
  const key='sial-brief:'+user.username;
  let hidden=defaults(),pages=[];
  try{
   const saved=JSON.parse(localStorage.getItem(key));
   if(saved?.defaults===config.sections.join()&&Array.isArray(saved.hidden))hidden=new Set(saved.hidden)
  }catch{}
  const exportable=permitted('export');
  host.innerHTML=`<section class="week-tools s-panel">
   <header><div><h3>${briefDates(r.start,r.end,lang)}</h3>
    <small>${r.saved?loc('Archived week','أسبوع مؤرشف'):loc('Live data','بيانات مباشرة')} · ${loc('Problems and document requests are current','المشكلات والمستندات المطلوبة حسب الوضع الحالي')}</small></div>
    <div class="s-tools" ${exportable?'':'hidden'}>
     <a class="button secondary" id="week-excel">${loc('Full Excel','إكسل كامل')}</a>
     <button class="primary" id="pdf">${loc('Download PDF','تنزيل PDF')}</button>
    </div>
   </header>
   <div class="brief-filters">
    <label>${loc('Period','الفترة')}<select id="weeks">
     <option value="current">${week?loc('Selected week','الأسبوع المحدد'):loc('Last completed week','آخر أسبوع مكتمل')}</option>
     ${week?'<option value="default">'+loc('Last completed week','آخر أسبوع مكتمل')+'</option>':''}
     <option value="recent">${loc('Last 7 days','آخر ٧ أيام')}</option>
     ${r.archive.length?'<optgroup label="'+loc('Archive','الأرشيف')+'">'+r.archive.map(w=>'<option value="'+w+'">'+w+'</option>').join('')+'</optgroup>':''}
    </select></label>
    <label>${loc('Week starting','بداية الأسبوع')}<input type="date" max="${data.today}" id="week-start" value="${r.start}"></label>
    <label>${loc('Format','التنسيق')}<select id="format"><option value="brief">${loc('Executive summary','ملخص الإدارة')}</option><option value="detail">${loc('Detailed','تفصيلي')}</option></select></label>
    <label>${loc('Export language','لغة التصدير')}<select id="brief-language"><option value="ar">العربية</option><option value="en">English</option></select></label>
   </div>
  </section>
  <div id="check-invoices"></div>
  <div class="builder brief-week"><section class="s-panel">
   <header><h3>${loc('Include in PDF','محتويات التقرير')}</h3></header><div id="sections"></div>
   <div class="brief-options"><button class="secondary" id="pref">${loc('Save choices','حفظ الاختيارات')}</button><button class="secondary" id="defaults">${loc('Use defaults','الإعدادات الافتراضية')}</button></div>
   <form id="add-line"><label>${loc('Add to report','إضافة إلى التقرير')}<select name="section">${groups.filter(g=>['plans','notes','stock'].includes(g.id)).reverse().map(g=>'<option value="'+g.id+'">'+esc(g.title)+'</option>').join('')}</select></label>
   <textarea required name="detail" maxlength="1600" dir="auto" placeholder="${loc('Add your text','أضف النص')}"></textarea>
   <div id="stock-inputs" hidden><label>${loc('Shortage qty','كمية النقص')}<input type="number" name="qty" min="1"></label>
   <label>${loc('Expected date','التاريخ المتوقع')}<input type="date" name="eta"></label></div>
   <button class="primary">${loc('Add','إضافة')}</button></form>
   </section><div class="brief-preview"><div id="page-count" role="status"></div><div id="preview4"></div></div></div>`;
  const get=s=>host.querySelector(s);
  renderInvoiceChecks(get('#check-invoices'),r,preview);
  get('#brief-language').value=reportLang;
  function preview(){
   const locale=get('#brief-language').value;
   q.set('week',r.start);q.set('ar',locale==='ar');
   if(exportable)get('#week-excel').href='/api/reports/weekly.xlsx?'+q;
   pages=executive(r,groups,hidden,get('#format').value,locale);
   get('#preview4').replaceChildren(...pages);
   get('#page-count').textContent=pages.length?loc('Preview · pages ','معاينة · صفحات ')+pages.length:loc('No activity selected. Add a next step or choose a different week.','لا يوجد نشاط محدد. أضف خطوة قادمة أو اختر أسبوعاً آخر.');
   get('#pdf').disabled=!exportable||!pages.length
  }
  function options(){
   get('#sections').innerHTML=optionsList.map(g=>`<div class="choice4">
    <label><input type="checkbox" data-id="${g.id}" ${hidden.has(g.id)?'':'checked'}>${esc(g.title)}</label>
    ${g.rows.length?'<button title="'+loc('Select rows','تحديد الصفوف')+'" '+(hidden.has(g.id)?'disabled':'')+' class="secondary" data-edit="'+g.id+'">'+(g.id==='team'&&g.omit.size===g.rows.length?loc('Choose','اختيار'):(g.rows.length-g.omit.size)+' / '+g.rows.length)+'</button>':''}</div>`).join('');
   preview()
  }
  get('#sections').onchange=e=>{
   const id=e.target.dataset.id;
   hidden[e.target.checked?'delete':'add'](id);
   options()
  };
  get('#sections').onclick=e=>{
   const g=groups.find(g=>g.id===e.target.dataset.edit);if(!g)return;
   const dialog=workspaceDialog(g.title,`<div class="bar4"><input type="search" placeholder="${loc('Search','بحث')}"><button class="secondary" data-all="1">${loc('All','الكل')}</button><button class="secondary" data-all="0">${loc('None','إلغاء الكل')}</button></div><div class="choices4">${g.rows.map((x,i)=>'<label><input type="checkbox" value="'+i+'" '+(g.omit.has(i)?'':'checked')+'><bdi>'+esc(g.cells(x).filter(v=>v!=null&&v!=='').join(' · '))+'</bdi></label>').join('')}</div><button class="primary">${loc('Apply selection','اعتماد التحديد')}</button>`);
   const rows=[...dialog.querySelectorAll('label')];
   dialog.querySelector('input').oninput=e=>rows.forEach(l=>l.hidden=!l.textContent.toLowerCase().includes(e.target.value.toLowerCase()));
   dialog.querySelectorAll('[data-all]').forEach(b=>b.onclick=()=>rows.forEach(l=>{if(!l.hidden)l.firstChild.checked=b.dataset.all==='1'}));
   dialog.querySelector('.primary').onclick=()=>{g.omit=new Set(rows.filter(l=>!l.firstChild.checked).map(l=>+l.firstChild.value));dialog.close();options()}
  };
  get('#pdf').onclick=()=>pdfPages(pages,'Sial-'+r.start);
  get('#week-start').onchange=e=>{if(e.target.value&&e.target.validity.valid)drawWeek(e.target.value,true,true)};
  get('#weeks').onchange=e=>{
   const v=e.target.value;
   if(v==='recent')drawWeek(new Date(Date.parse(data.today)-518400000).toISOString().slice(0,10),true,true);
   else if(v!=='current')drawWeek(v==='default'?'':v)
  };
  get('#format').onchange=get('#brief-language').onchange=preview;
  get('#pref').onclick=()=>{
   try{localStorage.setItem(key,JSON.stringify({defaults:config.sections.join(),hidden:[...hidden]}));toast(loc('Section choices saved on this device','تم حفظ اختيار الأقسام على هذا الجهاز'))}
   catch{toast(loc('Storage unavailable','التخزين غير متاح'))}
  };
  get('#defaults').onclick=()=>{try{localStorage.removeItem(key)}catch{}hidden=defaults();options()};
  const f=get('#add-line');
  f.section.onchange=()=>{
   const stock=f.section.value==='stock';
   get('#stock-inputs').hidden=!stock;
   f.qty.required=stock;
   f.qty.disabled=f.eta.disabled=!stock;
   f.detail.placeholder=stock?loc('Item code','رمز الصنف'):loc('Add your text','أضف النص')
  };
  f.section.onchange();
  f.onsubmit=e=>{e.preventDefault();const id=f.section.value;if(!f.detail.value.trim())return;
   groups.find(g=>g.id===id).rows.push([f.detail.value.trim(),...(id==='stock'?[Number(f.qty.value),f.eta.value]:[])]);hidden.delete(id);f.reset();f.section.onchange();options()};
  options()
 }catch(e){host.textContent=e.message}
}


function invoiceAnswerLabel(value,t=loc){
 return value==='yes'?t('Uploaded','تم الرفع'):value==='no'?t('Not uploaded','لم يتم الرفع'):t('Unanswered','دون إجابة')
}
function renderInvoiceChecks(host,r,preview){
 const rows=r.invoiceChecks||[];
 if(!rows.length)return;
 host.innerHTML=`<details class="s-panel invoice5"><summary></summary>
 <p>${loc('Were these invoices uploaded to NUPCO? Answers save immediately and only affect reporting. Matched NUPCO numbers are shown separately.','هل رُفعت هذه الفواتير إلى نوبكو؟ تحفظ الإجابات فوراً للتقارير فقط. تظهر أرقام فواتير نوبكو المطابقة بشكل منفصل.')}</p>
 <div>${rows.map((x,i)=>`<label><span><bdi>${esc(x.invoice||'GR '+x.gr)}</bdi><small>PO ${esc(x.po)}${x.gr?' · GR '+esc(x.gr):''} ${x.sap?' · NUPCO #'+esc(x.sap):''}</small></span>
 <select data-i="${i}" ${isOwner()?'':'disabled'}>${choices(['','yes','no'].map(a=>[a,invoiceAnswerLabel(a)]),x.answer)}</select></label>`).join('')}</div></details>`;
 function count(){
  host.querySelector('summary').textContent=loc('NUPCO invoice uploads','رفع الفواتير إلى نوبكو')+' · '+rows.filter(x=>x.answer).length+' / '+rows.length+' '+loc('answered','مجاب عنها')
 }
 count();
 host.onchange=async({target:s})=>{
  const x=rows[s.dataset.i];s.disabled=true;
  try{
   const saved=await api('reports/weekly/invoice','PUT',{week:r.start,live:!r.saved,gr:x.gr,invoice:x.invoice,po:x.po,revision:x.revision,answer:s.value});
   Object.assign(x,saved);count();preview()
  }catch(e){s.value=x.answer;toast(e.message)}finally{s.disabled=false}
 }
}
