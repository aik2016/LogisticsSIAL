'use strict';
const desk6=(()=>{
 const t=(en,ar)=>loc(en,ar);
 function decorate(el,kind,queue,busy){
  const cards=[
   ['PO','files',t('Purchase orders','أوامر الشراء'),t('New orders & amendments','أوامر جديدة وتعديلات')],
   ['ASN','truck',t('Shipping notices','إشعارات الشحن'),t('ASN review & booking','مراجعة الإشعار والحجز')],
   ['GR','clipboard-check',t('Goods receipts','إشعارات الاستلام'),t('GR acknowledgements','مستندات الاستلام GR')],
   ['payment','banknote',t('Payments','المدفوعات'),t('NUPCO payment file','ملف مدفوعات نوبكو')],
   ['odoo','boxes',tr('inventory'),t('Compare Odoo stock','مقارنة رصيد أودو')],
   ['','folder-open',t('Other documents','مستندات أخرى'),t('Invoices, MRR, RCV & mixed files','فواتير وملفات متنوعة')]
  ].filter(([k])=>k==='odoo'?canOdoo():k==='ASN'?can('invoice_edit'):k==='payment'?can('accounting_edit'):true);
  const choices=el.querySelector('.dc-choice'),banner=el.querySelector('.asn-banner');
  if(kind)banner.querySelector('h3').textContent=el.querySelector('#dc-kind').selectedOptions[0]?.textContent||tr('imports');
  choices.querySelector('span').hidden=!!kind&&kind!=='ASN';
  el.insertAdjacentHTML('afterbegin',`<div class="desk6"><div class="links6 workspace-tabs">
   <button class="primary" onclick="desk6.activity()">${t("Today's uploads","مرفوعات اليوم")}</button>
   ${['pos_view','pos_edit','invoice_edit','reports_view'].some(can)?`<button class="secondary" onclick="go('shipments')">${t('Shipments','الشحنات')}</button>`:''}
   <button class="secondary" data-attention>${t('Needs attention','تحتاج مراجعة')}</button>
   <button class="secondary" onclick="go('runs')">${tr('runs')}</button>
   ${can('pos_edit')?`<button class="secondary" onclick="go('library')">${t('Archive','الأرشيف')}</button>`:''}
</div>
   <div class="cards6">${cards.map(([k,ico,title,subtitle])=>`<button data-kind="${k}" ${busy?'disabled':''} aria-pressed="${!!kind&&kind===k}"><i data-lucide="${ico}"></i><span>${title}<small>${subtitle}</small></span><b><i data-lucide="arrow-up-right"></i></b></button>`).join('')}</div></div>`);
  el.querySelector('[data-attention]').onclick=()=>{
   const h=document.querySelector('.upload-history-panel');
   if(h){h.open=true;h.scrollIntoView({block:'start'})}
  };
  el.querySelectorAll('[data-kind]').forEach(b=>b.onclick=()=>{
   follow.choose(b.dataset.kind);
   document.querySelector('#fq input[type=file]').click()
  });
  const tools=el.querySelector('.dc-tools');
  if(tools&&kind&&kind!=='ASN'&&!queue.some(s=>s.asn))tools.hidden=true;
  if(queue.length)el.querySelector('.cards6').classList.add('small6');
  window.lucide?.createIcons()
 }
 function receipt(numbers){
  const host=document.querySelector('#fq');
  if(!host)return;
  const links=[...new Set(numbers)].map(n=>data.pos.find(p=>p.number===n)).filter(Boolean);
  const panel=document.createElement('div');panel.className='receipt6';
  panel.innerHTML=`<strong>✓ ${t('Review complete','اكتملت المراجعة')}</strong>${links.map(p=>orderLink(p.id)).join('')}
   <button class="secondary" onclick="desk6.activity()">${t('Daily report','تقرير اليوم')}</button>
   <button class="primary">${t('Continue reviewing','متابعة المراجعة')}</button>`;
  panel.querySelector('.primary').onclick=()=>panel.remove();
  document.querySelector('.receipt6')?.remove();host.before(panel)
 }
 function resolve(s,plan,save){
  const d=workspaceDialog(t('Confirm missing stock','تأكيد المخزون غير المسجل'),`<p>ASN ${esc(s.asn)} · PO ${esc(s.po)}</p>${plan.map(x=>`<article class="plan6"><strong>${esc(x.sku)} · ${esc(x.batch)}</strong>
  <p>${esc(x.manufactured)} → ${esc(x.expiry)} ${x.new?t('New batch','دفعة جديدة'):''}</p>
  ${t('Required','المطلوب')} ${fmt(x.need)} · ${t('Available','المتاح')} ${fmt(x.free)} · <b>${t('Add','إضافة')} +${fmt(x.add)}</b></article>`).join('')}
  <p>${t('Reserve the full ASN now. Physical stock decreases at delivery. Inventory will flag this correction for Odoo reconciliation.','يُحجز الإشعار كاملاً الآن ويُخصم الرصيد عند التسليم. ستظهر التسوية للمطابقة مع أودو.')}</p>
  <label class="check6"><input type="checkbox">${t('I confirm these additional pieces are physically in the warehouse.','أؤكد وجود الكميات الإضافية فعلياً في المستودع.')}</label>
  <button class="primary" disabled>${t('Add stock & approve ASN','إضافة المخزون واعتماد الإشعار')}</button>`);
  const b=d.querySelector('.primary');
  d.querySelector('input').onchange=e=>b.disabled=!e.target.checked;
  b.onclick=()=>{b.disabled=true;d.close();save()}
 }
 async function stock(host){
  try{
   const rows=await api('inventory/asn-adjustments');
   if(!host.isConnected||!rows.length)return;
   host.insertAdjacentHTML('beforebegin',`<details class="card plan6" open><summary>${t('ASN adjustments awaiting reconciliation','تسويات الشحن بانتظار المطابقة')} · ${rows.length}</summary>
   <p>${t('Compare the next Odoo count and approve verified batches, including matches.','قارن الجرد التالي لأودو واعتمد الدفعات التي تم التحقق منها بما فيها المتطابقة.')}</p>
   ${table([tr('item'),tr('batch'),tr('quantity'),'PO','ASN',tr('user')],rows.map(x=>'<tr>'+[x.sku,x.batch,'+'+fmt(x.quantity),x.po,x.asn,x.actor].map(n=>'<td>'+esc(n)+'</td>').join('')+'</tr>'))}</details>`)
  }catch(e){if(host.isConnected)toast(e.message)}
 }
 async function activity(){
  const d=workspaceDialog(t('Upload activity','نشاط الرفع'),`<div class="links6">
   <select aria-label="Period"><option>${t('Today','اليوم')}</option><option>${t('Yesterday','أمس')}</option><option>${t('This week','هذا الأسبوع')}</option><option>${t('Custom','مخصص')}</option></select>
   <input type="date" aria-label="From" value="${data.today}"><input type="date" aria-label="To" value="${data.today}">
   ${user.is_admin?`<select data-user>${choices([['',t('All users','كل المستخدمين')],...users.map(x=>[x.username,x.username])],'')}</select>`:''}</div>
   <div class="activity6"></div>`);
  d.classList.add('report6');
  const [start,end]=d.querySelectorAll('input'),period=d.querySelector('select'),out=d.querySelector('.activity6');
  const date=n=>new Date(Date.parse(data.today)-86400000*n).toISOString().slice(0,10);
  let request=0;
  async function load(){
   const id=++request;out.innerHTML='<progress></progress>';
   try{
    const query=new URLSearchParams({start:start.value,end:end.value,member:d.querySelector('[data-user]')?.value||''});
    const r=await api('uploads/runs/activity?'+query);
    if(id!==request)return;
    const states={Approved:t('Approved','معتمد'),Pending:t('Needs attention','للمراجعة'),Duplicate:t('Duplicates','مكرر'),Failed:t('Failed','فشل'),Reference:t('Reference','مرجع'),Rejected:t('Rejected','مرفوض')};
    const list=state=>{out.querySelector('.files6').innerHTML=table([t('File','الملف'),tr('user'),tr('status')],r.files.filter(f=>!state||state===f.state).map(f=>`<tr><td>${esc(f.name)}</td><td>${esc(f.actor)}</td><td>${esc(states[f.state])}</td></tr>`))};
    out.innerHTML=`<div class="links6">${Object.entries(states).map(([k,title])=>`<button class="secondary" data-state="${k}">${title} · ${r.files.filter(f=>f.state===k).length}</button>`).join('')}<button data-state="">${t('All','الكل')}</button></div><div class="files6"></div>`;
    list('');out.querySelectorAll('[data-state]').forEach(b=>b.onclick=()=>list(b.dataset.state));
    exports(out,r.lines,start.value+'_'+end.value)
   }catch(e){out.textContent=e.message}
  }
  d.onchange=e=>{
   if(e.target.closest('.export6'))return;
   if(e.target===period){
    const n=period.selectedIndex;
    if(n===3)return;
    start.value=date(n===2?(new Date(data.today).getUTCDay()+1)%7:n);end.value=date(n===1?1:0)
   }else if(e.target.type==='date')period.selectedIndex=3;
   load()
  };
  await load()
 }
 function exports(host,lines,name,options={new:true,moves:true,totals:true}){
  const original=lines;
  lines=lines.filter(x=>!x.ASN||(x.Event==='rescheduled'?options.moves!==false:options.new!==false));
  const box=document.createElement('section');box.className='export6';host.prepend(box);
  box.innerHTML='<h3>'+t('Delivery schedule & new orders','جدول التسليم والأوامر الجديدة')+'</h3>';
  const filters=document.createElement('div');filters.className='links6';box.append(filters);
  for(const [key,label] of [['new',t('New & revised','جديد ومعدل')],['moves',t('Rescheduled','تغيير الموعد')],['totals',t('Item totals','إجماليات الأصناف')],['batch',t('Batch','التشغيلة')],['dates',t('Batch dates','تواريخ التشغيلة')],['price',t('Values','القيمة')]]){
    if(!original.some(x=>x.ASN)&&!['totals','price'].includes(key)||key==='price'&&!original.some(x=>x.Event==='PO'&&'Price'in x))continue;
    const l=document.createElement('label');l.innerHTML=`<input type="checkbox" ${options[key]?'checked':''}> ${label}`;filters.append(l);
    l.firstChild.onchange=e=>{
   if(e.target.closest('.export6'))return;box.remove();exports(host,original,name,{...options,[key]:e.target.checked})}
  }
  const groups=[
   [t('Shipping notices','إشعارات الشحن'),lines.filter(x=>x.ASN),'ASN'],
   [t('New POs','الأوامر الجديدة'),lines.filter(x=>x.Event==='PO'),'PO'],
   [t('PO amendments','تعديلات الأوامر'),lines.filter(x=>x.Event==='Revision'),'Revision'],
   [t('Goods receipts','إشعارات الاستلام'),lines.filter(x=>x.GR),'GR']
  ];
  for(const [title,rows,key] of groups){
   if(!rows.length)continue;
   const node=document.createElement('div');node.className='links6';
   const qty=key==='PO'?'Ordered':'Quantity';
   const cols=key==='ASN'?['ASN','Delivery','Destination','Line','SKU','Quantity','PO',...(options.batch?['Batch']:[]),...(options.dates?['Mfg','Expiry']:[])]:key==='PO'?['PO','Line','SKU','Ordered','Due','Destination',...(options.price&&rows.some(x=>'Price'in x)?['Price','Amount']:[])]:key==='Revision'?['PO','Line','SKU','Change','Old','New','Delta',...(rows.some(x=>x.Before!=null&&x.New==null)?['Before','After']:[])]:['PO',...(['ASN','GR'].includes(key)?[key]:[]),'Line','SKU',...(rows.some(x=>x.Name&&x.Name!==x.SKU)?['Name']:[]),qty,key==='ASN'?'Delivery':key==='GR'?'Posting':'Due','Destination',...(key==='PO'&&rows.some(x=>'Price'in x)?['Price','Amount']:[])];
   const ar={Batch:'التشغيلة',Mfg:'الإنتاج',Expiry:'الانتهاء',Before:'قبل',After:'بعد',PO:'الأمر',Line:'البند',SKU:'الصنف',Name:'الوصف',Quantity:'الكمية',Ordered:'الكمية',Delivery:'التسليم',Due:'الاستحقاق',Destination:'الوجهة',Price:'السعر',Amount:'القيمة',Change:'التعديل',Old:'قبل',New:'بعد',Delta:'الفرق',Posting:'التاريخ'};
   const totals=new Map(),matrix=[cols.map(k=>lang==='ar'?ar[k]||k:({ASN:'ASN ID',Delivery:'Delivery date',Destination:'Delivery address',Line:'Item line',SKU:'Item',Quantity:'Qty',Ordered:'Qty',Due:'Due date',PO:'PO #'})[k]||k)];
   for(const x of rows){
    matrix.push(cols.map(k=>k==='Delta'&&x.New!=null?x.New-x.Old:k==='Line'?String(x.Line||'').padStart(5,'0'):['Before','After'].includes(k)&&x.New!=null?'':x[k]??'—'));
    if(x.SKU&&x[qty]!=null)totals.set(x.SKU,(totals.get(x.SKU)||0)+Number(x[qty]))
   }
   if(totals.size&&options.totals!==false){
    const subtotal=(sku,n,all=false)=>cols.map(k=>{
     if(k==='Amount'){
      const part=rows.filter(x=>all||x.SKU===sku);
      return part.every(x=>x.Amount!=null)?Number(part.reduce((a,x)=>a+Number(x.Amount),0).toFixed(2)):'—'
     }
     return k==='SKU'?sku:k===qty?n:''
    });
    matrix.push(...[...totals].map(([k,n])=>subtotal(k,n)),subtotal(t('Total','الإجمالي'),[...totals.values()].reduce((a,b)=>a+b,0),true))
   }
   node.innerHTML=`<strong>${esc(title)} · ${new Set(rows.map(x=>x[key]||x.PO)).size}</strong>`;
   function button(label,fn){const b=document.createElement('button');b.className='secondary';b.textContent=label;b.onclick=fn;node.append(b)}
   const filename='Sial-'+key+'-'+name;
   if(permitted('export')){
    const pages=()=>images(title,name,matrix,rows.length);
    button(t('Image','صورة'),()=>pages().forEach((c,i)=>c.toBlob(blob=>saveFile(blob,filename+'-'+(i+1)+'.png'))));
    button(t('Copy image','نسخ الصورة'),async()=>{
     try{const [canvas]=images(title,name,matrix,rows.length,true);await navigator.clipboard.write([new ClipboardItem({'image/png':new Promise(resolve=>canvas.toBlob(resolve))})]);toast(t('Copied','تم النسخ'))}
     catch{alert(t('Use Image to download instead.','استخدم زر الصورة للتنزيل.'))}
    });
    button('Excel',()=>workbook(filename,matrix));
    button('PDF',()=>pdfPages(pages(),filename))
   }
   box.append(node);
   const preview=document.createElement('details');preview.open=['PO','ASN'].includes(key);
   preview.innerHTML=`<summary>${esc(title)} · ${rows.length} ${t('lines','بنود')}</summary>`+table(matrix[0],matrix.slice(1).map(row=>'<tr>'+row.map(v=>'<td>'+esc(String(v))+'</td>').join('')+'</tr>'));
   box.append(preview);
  }
  if(box.children.length===2)box.append(t('No accepted uploads for this period.','لا توجد مرفوعات معتمدة في الفترة.'))
 }
 function images(title,name,matrix,count,copy=false){
  const [headers,...rows]=matrix,rtl=lang==='ar',pages=[];
  const widths=headers.map((_,i)=>Math.max(108,Math.min(320,Math.max(...matrix.map(r=>String(r[i]).length))*10+30)));
  const width=widths.reduce((a,b)=>a+b,0)+64,limit=copy?rows.length:22;
  if(copy&&rows.length>150)throw Error('Large report');
  for(let j=0;j<rows.length;j+=limit){
   const part=rows.slice(j,j+limit),height=172+part.length*44;
   const canvas=document.createElement('canvas');canvas.width=width*2;canvas.height=height*2;
   const c=canvas.getContext('2d');c.scale(2,2);pages.push(canvas);
   c.direction=rtl?'rtl':'ltr';c.textAlign=rtl?'right':'left';
   const text=(s,x,y,w)=>c.fillText(String(s),rtl?width-x:x,y,w);
   c.fillStyle='white';c.fillRect(0,0,width,height);
   c.fillStyle='#073f35';c.fillRect(0,0,width,94);
   c.fillStyle='#cdff9f';c.font='600 15px'+face;text('SIAL MEDICAL',32,30,260);
   c.fillStyle='white';c.font='600 28px'+face;text(title,32,70,width-390);
   c.font='500 17px'+face;text([...new Set(name.split('_'))].join(' – ')+'   ·   '+(1+j/limit)+' / '+Math.ceil(rows.length/limit),width-320,64,300);
   [headers,...part].forEach((row,n)=>{
    const y=94+n*44,total=j+n>count;
    c.fillStyle=!n?'#136654':total?'#ddf5e8':n%2?'#f1f6f9':'white';c.fillRect(32,y,width-64,44);
    c.fillStyle=n?'#10392f':'white';c.font=(!n||total?'600':'400')+' 17px'+face;
    let x=44;
    row.forEach((v,i)=>{text(typeof v==='number'?v.toLocaleString('en-US',{maximumFractionDigits:5}):v,x,y+28,widths[i]-23);x+=widths[i]})
   })
  }
  return pages
 }
 return {decorate,activity,exports,receipt,resolve,stock}
})();
