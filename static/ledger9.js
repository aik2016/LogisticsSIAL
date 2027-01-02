'use strict';
const ledger9=(()=>{
 const state={tab:'All',term:'',from:'',to:''};
 const tabs=['All','RUH','North','East','West','Qassim','Med','South','Done','INV-UP'];
 const regions=['','Riyadh','North','East','West','Qassim','Madinah','South'];
 const arabic=['الكل','الرياض','الشمال','الشرق','الغرب','القصيم','المدينة','الجنوب','تم التسليم','فواتير مرفوعة'];
 const date=d=>!d?'':/^\d{4}-\d{2}-\d{2}/.test(d)?String(d).slice(0,10).split('-').reverse().join('.'):String(d);
 return function(){
 const t=loc;
 const orders=new Map(data.pos.map(p=>[p.id,p])),links=new Map();
 for(const inv of data.invoices||[]){
   if(['cancelled','returned'].includes(inv.status))continue;
   for(const id of Object.keys(inv.line_qty||{})){
     if(!inv.line_qty[id])continue;
     if(!links.has(+id))links.set(+id,[]);
     links.get(+id).push(inv)
   }
 }
 const lines=data.lines.map(l=>{
   const p=orders.get(l.po_id),all=links.get(l.id)||l.shipments||[];
   const active=all.filter(i=>['booked','dispatched'].includes(i.status));
   const delivered=all.filter(i=>['delivered','gr_issued','uploaded','paid'].includes(i.status));
   return {p,l,active,delivered}
 }).filter(x=>x.p);
 shell('<section id="ledger9"><nav></nav><div class="filters9"><input type="search" placeholder="'+t('Find PO, ASN, item or address','بحث عن أمر أو شحنة أو صنف')+'"><label class="open11"><input type="checkbox" '+(state.only?'checked':'')+'>'+t('Unresolved','غير محلولة')+'</label><span></span><label>'+t('From','من')+' <input type="date"></label><label>'+t('To','إلى')+' <input type="date"></label><button class="secondary">'+t('Reset','مسح')+'</button></div><div class="totals9"></div><div class="sheet9"></div></section>',t('Outstanding POs','الأوامر القائمة'));
 const el=document.querySelector('#ledger9');
 if(!el)return;
 const [search,only,from,to]=el.querySelectorAll('.filters9 input');
 only.onchange=()=>{state.only=only.checked;update()};
 const actions=document.createElement('div');actions.className='work11';el.querySelector('.totals9').after(actions);
 search.value=state.term;from.value=state.from;to.value=state.to;
 const stages=policy().stages||[];
 const config=k=>stages.find(x=>x.key===k);
 const name=x=>x&&t(x.en,x.ar);
 const action=k=>k.startsWith('custom_')?config(k).action:k;
 const val=v=>esc(String(v??''));
 function update(){
   const index=tabs.indexOf(state.tab),done=index===8,up=index===9;
   const names=lang==='ar'?arabic:tabs;
   el.querySelector('nav').innerHTML=names.map((label,i)=>'<button data-tab="'+i+'" aria-pressed="'+(i===index)+'">'+label+'</button>').join('');
   el.querySelector('.filters9 span').textContent=done||up?t('Delivery date','تاريخ التسليم'):t('Due date','الاستحقاق');
   const result=[];
   const notes=new Map((problemData.problems||[]).map(x=>[x.source_key,x]));
   el.querySelector('.open11').hidden=!done||!can('issue_edit');
   for(const {l,p,active,delivered} of lines){
     const invoices=done||up?delivered.filter(i=>up?['paid','uploaded'].includes(i.status):!['paid','uploaded'].includes(i.status)):active;
     const uploaded=['invoiced_up','paid','uploaded'].includes(p.invoice_status);
     if(done||up){
       if(!invoices.length&&(delivered.length||uploaded!==up||(!up&&!l.received_qty)))continue;
     }else if(!p.is_pending||!l.outstanding_qty||index&&p.region!==regions[index])continue;
     const address=l.address||p.address||p.customer;
     const shown=done||up?(invoices.length?invoices:[null]):[null];
     for(const invoice of shown){
       const group=invoice?[invoice]:invoices;
       const values=k=>[...new Set(group.map(i=>i[k]).filter(Boolean))].join(' · ');
       const manual=p.manual_asn&&!group.length&&!done&&!up&&!p.active_asns?.length&&!p.booked_qty&&['open','asn_booked'].includes(p.status);const asn=values('asn_number')||values('parent_asn')||(manual?p.asn_number:'');
       const ref=group.map(i=>i.reference_number||i.number).filter(Boolean).join(' · ');
       const dateKey=done||up?(invoice?.delivered_at||'').slice(0,10):l.due_date;
       if(state.from&&(!dateKey||dateKey<state.from)||state.to&&(!dateKey||dateKey>state.to))continue;
       const note=invoice&&can('issue_edit')?notes.get('workbook:'+invoice.id):null;
       if(state.only&&done&&(!note||note.status==='resolved'))continue;
       if(![note?.remarks,note?.ticket,p.number,p.customer_po,l.item_code,address,ref,asn,p.region].join(' ').toLowerCase().includes(state.term.trim().toLowerCase()))continue;
       const mp={mp_delivered:'MP delivered',mrr_pending:'MRR pending',mrr_received:'MRR received',mrr_returned:'MRR returned'};
       const marker=invoice?.marker||{};
       const partial=p.remaining_qty>0&&(l.received_qty||p.delivered_qty);
       const key=up?'uploaded':done?(invoice?.status==='gr_issued'?'gr_issued':partial?'':'delivered'):group.some(i=>i.status==='dispatched')?'dispatched':asn&&manual?'asn':group.length?'booked':p.status==='dispatch_cancelled'?'cancelled':l.returned_qty?'returned':partial?'':'pending';
       const labels=group.length?group.map(i=>l.labels?.[i.id]).filter(Boolean):[l.labels?.[0]].filter(Boolean);
       const keys=[partial?'partial':'',key,marker.mp,marker.mrr].filter(Boolean);
       const status=[...keys.map(k=>name(config(k))||mp[k]||k),...labels.map(x=>name(config(x.stage))||x.label)].join(' · ');
       const tint=config(labels.at(-1)?.stage||keys.at(-1))?.color;
       const quantity=invoice?invoice.line_qty[l.id]:done||up?l.received_qty:l.quantity;
       const days=(Date.parse(l.due_date)-Date.parse(data.today))/86400000;
       const shade=done||up||!Number.isFinite(days)?'':days<0?'late':days<=7?'soon':days<=14?'near':'later';
       result.push({p,l,tint,detail:labels.map(x=>x.detail).join(" · "),quantity,dateKey,shade,group,note,cells:[status,ref,done||up?(note?.remarks||invoice?.marker?.reason||''):manual?date(p.asn_date):[...new Set(group.map(i=>date(i.asn_date)))].join(' · '),done||up?(note?.ticket||''):asn,p.number,l.item_code,fmt(quantity),fmt(l.outstanding_qty),date(l.due_date),address]})
     }
   }
   result.sort((a,b)=>(done||up?-1:1)*String(a.dateKey||'').localeCompare(String(b.dateKey||''))||a.p.number.localeCompare(b.p.number));
   const headers=[t('Status','الحالة'),t('Invoice','الفاتورة'),done||up?t('Follow-up','المتابعة'):t('ASN date','موعد الشحنة'),done||up?t('Ticket #','التذكرة'):'ASN ID','PO #',t('Item','الصنف'),done||up?t('Received','المستلم'):t('Ordered','المطلوب'),t('Left','المتبقي'),t('Due date','الاستحقاق'),t('Delivery address','عنوان التسليم')];
   const left=new Map(result.map(r=>[r.l.id,r.l.outstanding_qty]));
   el.querySelector('.totals9').textContent=[new Set(result.map(r=>r.p.id)).size+' '+t('POs','أوامر'),fmt(result.reduce((n,r)=>n+Number(r.quantity||0),0))+' '+headers[6],fmt([...left.values()].reduce((a,b)=>a+b,0))+' '+headers[7]].join('     /     ');
   el.querySelector('.sheet9').innerHTML='<table><thead><tr>'+headers.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+result.map(({p,cells,shade})=>'<tr>'+cells.map((v,i)=>'<td class="'+(i===8?shade:'')+'">'+(i===4?'<button onclick="openPO('+Number(p.id)+')">'+val(v)+'</button>':'<bdi>'+val(v)+'</bdi>')+'</td>').join('')+'</tr>').join('')+'</tbody></table>'+(result.length?'':'<p>'+t('No matching orders','لا توجد أوامر مطابقة')+'</p>');
   const sheet=el.querySelector('.sheet9');
   actions.replaceChildren();
   const tool=(name,fn)=>{const b=document.createElement('button');b.className='secondary';b.textContent=name;b.onclick=fn;actions.append(b)};
   if(can('inventory_view')||user.is_admin)tool(t('Shortages','النقص'),openShortages);
   if(!done&&!up){
     if(can('invoice_edit'))tool(t('Book by region','الحجز بالمنطقة'),()=>bookRegion(regions[index]));
   }
   for(const [index,r] of result.entries()){
     const row=sheet.querySelector('tbody').rows[index];
     if(r.tint)row.cells[0].style.setProperty('--stage12',r.tint);
     row.cells[0].title=r.detail;
     if(r.note&&r.note.status!=='resolved')row.classList.add('issue11');
     if(!done&&!up)row.cells[7].title=t('Booked','محجوز')+' '+fmt(r.l.reserved_qty)+' · '+t('To book','للحجز')+' '+fmt(Math.max(0,r.l.outstanding_qty-r.l.reserved_qty))
   }
   if(can('invoice_edit')||can('issue_edit'))result.forEach(({p,l,group},idx)=>{
     const row=sheet.querySelector('tbody').rows[idx];
     const note=result[idx].note;
     if((done||up)&&group.length&&can('issue_edit')){
       for(const i of [2,3]){
         const b=document.createElement('button');b.className='cell10';b.textContent=row.cells[i].textContent||'＋';
         row.cells[i].replaceChildren(b);b.onclick=()=>editNote11(group[0],note)
       }
     }
     if(!can('invoice_edit')||!group.length&&(done||up||p.booked_qty)||group[0]?.status==='paid')return;
     const edit=(col,inv)=>{
       const source=inv||p;
       const previous=[source.status,source.asn_number,source.asn_date].join('|');
       const send=async change=>{
         const offset=[sheet.scrollLeft,sheet.scrollTop];
         await api('invoices/ledger/'+p.id,'PATCH',{previous,invoice_id:inv?.id||0,...change});
         await refresh();
         document.querySelector('#ledger9 .sheet9')?.scrollTo(...offset);
         toast(t('Saved','تم الحفظ'))
       };
       if(col){
         const cells=[row.cells[3],row.cells[2]];
         if(sheet.querySelector('.edit10'))return;
         cells[0].innerHTML='<input class="edit10" aria-label="ASN ID" maxlength="80">';
         cells[1].innerHTML='<input class="edit10" aria-label="ASN date" type="date">';
         const [number,delivery]=cells.map(c=>c.firstChild);
         if(inv||p.manual_asn){number.value=source.asn_number||'';delivery.value=source.asn_date||''}
         const save=document.createElement('button');save.textContent='✓';save.title=t('Save','حفظ');
         const cancel=document.createElement('button');cancel.textContent='×';cancel.title=t('Cancel','إلغاء');
         cells[0].append(save,cancel);
         cancel.onclick=update;
         save.onclick=async()=>{
           if(save.disabled)return;
           if(!number.value.trim())return number.focus();
           if(!delivery.value)return delivery.focus();
           save.disabled=true;
           try{await send({operation:'asn',number:number.value,delivery:delivery.value})}
           catch(e){toast(e.message);save.disabled=false}
         };
         for(const field of [number,delivery])field.onkeydown=e=>{
           if(e.key==='Escape')update();
           if(e.key==='Enter'){e.preventDefault();save.click()}
         };
         (col===3?number:delivery).focus();return
       }
       const batch=(data.batches||[]).filter(b=>b.item_code===l.item_code&&b.free_quantity>0&&b.expiry_date>=data.today);
       const isMP=p.number.startsWith('300');
       const choices=[];
       const add=(key,en,ar)=>choices.push([key,t(en,ar)]);
       if(done||up){
         if(inv.status==='delivered')add('gr_issued','GR issued','تم إصدار الاستلام');
         if(inv.status==='gr_issued')add('uploaded','Invoiced up → INV-UP','تم رفع الفاتورة');
         if(isMP){
           add('mp_delivered','MP delivered','تم التسليم في المنصة');
           add('mrr_pending','MRR pending','بانتظار MRR');
           add('mrr_received','MRR received','تم استلام MRR');
           add('mrr_returned','MRR returned','تم إرجاع MRR')
         }
         if(inv.status!=='paid')add('returned','Returned to stock','مرتجع للمخزون')
       }else{
         add('delivered','Delivered · full or partial','تسليم كامل أو جزئي');
         if(inv?.status!=='dispatched')add('dispatched','Dispatched','تم الشحن');
         if(!inv)add('booked','Approve & reserve stock','اعتماد وحجز المخزون');
         add('asn','ASN created / delayed · edit date','إنشاء أو تأجيل الشحنة');
         if(inv)add('cancelled',inv.status==='dispatched'?'Dispatch cancelled':'Cancel booking','إلغاء الحجز أو الشحن');
         else if(user.is_admin)add('cancel_line','Cancel outstanding quantity','إلغاء كمية متبقية')
       }
       const possible=new Map(choices);
       choices.length=0;
       for(const x of stages){
         const op=action(x.key);
         if(!x.active||!p.number.startsWith(x.scope)||(!possible.has(op)&&op!=='note'))continue;
         choices.push([x.key,name(x)+(op!==x.key&&op!=='note'?' · '+possible.get(op):'')])
       }
       if(l.labels?.[inv?.id||0])choices.push(['clear_label',t('Clear custom status','مسح الحالة المخصصة')]);
       if(!choices.length)return;
       const dialog=workspaceDialog('PO '+p.number+' · '+(inv?.reference_number||inv?.number||l.item_code),
        '<form class="form one ledgerForm10"><label>'+t('Change status','تغيير الحالة')+'<select name="stage">'+choices.map(([k,name])=>'<option value="'+k+'">'+val(name)+'</option>').join('')+'</select></label><div class="fields11"></div><p role="alert"></p><button class="primary">'+t('Confirm','تأكيد')+'</button></form>');
       const f=dialog.querySelector('form'),msg=f.querySelector('[role=alert]'),btn=f.querySelector('button'),box=f.querySelector('.fields11');
       const qty=(name,max)=>'<input type="number" name="'+name+'" min="'+(name==='qty'?1:0)+'" max="'+max+'" required placeholder="0 – '+max+'">';
       f.stage.onchange=()=>{
         const opt=config(f.stage.value)||{},op=action(f.stage.value);
         msg.textContent='';btn.disabled=false;
         let html='';
         if(op==='asn'){dialog.close();edit(2,inv);return}
         if(op==='delivered'&&inv){
           html=inv.lots.map(x=>'<label>'+val(x.item_code)+' · '+val(x.batch_no)+' / '+fmt(x.quantity)+qty('lot'+x.id,x.quantity)+'</label>').join('')+'<output></output>';
         }else if(op==='returned'){
           const lots=new Map();
           for(const x of inv.lots)if(x.available)lots.set(x.batch_id,[x.item_code+' · '+x.batch_no,(lots.get(x.batch_id)?.[1]||0)+x.available]);
           html='<label>'+t('Return batch','التشغيلة')+'<select name="batch" required>'+[...lots].map(([id,[name,n]])=>'<option value="'+id+'">'+val(name)+' · '+fmt(n)+'</option>').join('')+'</select></label>'+qty('qty',inv.quantity)
         }else if(op==='cancel_line')html=qty('qty',l.outstanding_qty);
         else if(!inv&&!['note','clear_label'].includes(op)){
           html='<label>'+t('Invoice number','رقم الفاتورة')+'<input required name="ref"></label><label>'+t('Batch · available','التشغيلة · المتاح')+'<select required name="lot"><option value="">'+t('Choose batch','اختر التشغيلة')+'</option>'+batch.map(b=>'<option value="'+b.id+'">'+val(b.batch_no)+' · '+fmt(b.free_quantity)+'</option>').join('')+'</select></label><label>'+t('Quantity','الكمية')+' / '+fmt(l.outstanding_qty)+qty('qty',l.outstanding_qty)+'</label><output></output>';
           if(!batch.length){msg.textContent=t('Check available batches in Inventory','راجع المخزون');btn.disabled=true}
         }
         if(opt.reason||['returned','mrr_returned','cancelled','cancel_line'].includes(op))html+='<label>'+t('Reason','السبب')+'<input name="reason" required maxlength="500"></label>';
         if(op==='delivered')msg.textContent=t('Enter actual quantities. Delivery deducts stock.','أدخل الكمية الفعلية. سيتم خصم المخزون.');
         if(op==='cancelled')msg.textContent=t('Releases the entire shipment reservation. The PO stays open.','يتم تحرير كامل الحجز ويبقى الأمر مفتوحاً.');
         if(op==='gr_issued')msg.textContent=t('Requires a matching uploaded GR.','يتطلب مستند استلام مطابقاً.');
         if(opt.ticket)html+='<label>'+t('Ticket','التذكرة')+'<input name="ticket" required maxlength="80"></label>';
         if(opt.follow)html+='<label>'+t('Follow-up','المتابعة')+'<input type="date" required name="follow"></label>';
         box.innerHTML=html;
         box.oninput=()=>{
           const out=box.querySelector('output');if(!out)return;
           const left=(inv?inv.quantity:l.outstanding_qty)-[...box.querySelectorAll('input[type=number]')].reduce((a,x)=>a+Number(x.value),0);
           out.textContent=t('Remaining','المتبقي')+' · '+fmt(left)
         };box.oninput()
       };
       f.stage.onchange();
       f.onsubmit=async e=>{
         e.preventDefault();btn.disabled=true;
         try{
           const values=Object.fromEntries(new FormData(f));
           await send({operation:action(values.stage),stage:values.stage,ticket:values.ticket||"",follow:values.follow||"",confirmed:true,line_id:l.id,reason:values.reason||'',qty:+values.qty||0,batch:+values.batch||0,
             expected:inv?.lots?.reduce((n,x)=>n+x.quantity,0)||0,amounts:Object.fromEntries((inv?.lots||[]).map(x=>[x.id,+values['lot'+x.id]||0])),
             booking:values.ref?{number:values.ref,po_id:p.id,lines:[{po_line_id:l.id,batch_id:+values.lot,quantity:+values.qty}]}:null});
           dialog.close()
         }catch(err){msg.textContent=err.message;btn.disabled=false}
       }
     };
     for(const col of done||up?[0]:[0,2,3]){
       const cell=row.cells[col],button=document.createElement('button');
       button.className='cell10';button.textContent=cell.textContent||'＋';
       button.title=headers[col]+' · '+p.number;cell.replaceChildren(button);
       button.onclick=()=>{
         if(group.length<2)return edit(col,group[0]);
         const d=workspaceDialog(t('Choose shipment','اختر الشحنة'),group.map(i=>'<button class="secondary">'+val(i.asn_number||i.number)+' · '+fmt(i.quantity)+'</button>').join(''));
         d.querySelectorAll('.secondary').forEach((b,i)=>b.onclick=()=>{d.close();edit(col,group[i])})
       }
     }
   });
 }
 el.querySelector('nav').onclick=e=>{if(!e.target.dataset.tab)return;state.tab=tabs[+e.target.dataset.tab];update()};
 el.querySelector('.filters9 button').onclick=()=>{only.checked=state.only=false;search.value=from.value=to.value='';search.oninput()};
 search.oninput=from.onchange=to.onchange=()=>{Object.assign(state,{term:search.value,from:from.value,to:to.value});update()};
 update()
 }
})();

function regionPreview9(j){
 const list=(title,values)=>'<details><summary>'+title+' · '+fmt(values.length)+'</summary><p>'+values.map(esc).join(' · ')+'</p></details>';
 const c=j.comparison;
 return '<div class="card"><h3>'+fmt(j.matched_pos)+' / '+fmt(j.distinct_pos)+' '+loc('regional POs matched','أوامر مطابقة')+'</h3>'+
 list(loc('New orders','أوامر جديدة'),c.unmatched)+
 list(loc('Also listed in INV-UP','موجود أيضاً في الفواتير المرفوعة'),c.overlap)+
 list(loc('Unlisted orders to archive','أوامر ستتم أرشفتها لعدم وجودها في الملف'),c.unlisted)+
 '<p>'+loc('Applying this file updates regions and due dates. INV-UP and unlisted orders may be archived.','سيتم تحديث المناطق والتواريخ وقد تتم أرشفة الأوامر المرفوعة وغير المدرجة.')+'</p>'+
 '<button class="primary" onclick="applySeed()">'+loc('Apply workbook','تطبيق الملف')+'</button></div>'
}

// Refresh passive views across tabs without interrupting uploads or editing.
if(window.BroadcastChannel){
 window.orderEvents9=new BroadcastChannel('sial-orders');
 let stale=false;
 const sync=()=>{
   if(!stale||document.hidden||!user||document.querySelector('dialog[open]'))return;
   if(view==='ledgerView'||view==='control'&&!document.querySelector('input:focus,textarea:focus')){
     stale=false;refresh()
   }
 };
 window.orderEvents9.onmessage=()=>{stale=true;sync()};
 document.addEventListener('visibilitychange',sync);
}

function editNote11(inv,note){
 const d=workspaceDialog(inv.reference_number||inv.number,`<form class="form one">
 <label>${loc('Follow-up','المتابعة')}<textarea required name="remarks" maxlength="4000">${esc(note?.remarks||inv.marker?.reason||'')}</textarea></label>
 <label>${loc('Ticket #','التذكرة')}<input name="ticket" maxlength="90" value="${esc(note?.ticket||'')}"></label>
 <label><input type="checkbox" name="resolved" ${note?.status==='resolved'?'checked':''}> ${loc('Resolved','تم الحل')}</label>
 <button class="primary">${loc('Save','حفظ')}</button></form>${note?'<div id="problem-history-'+note.id+'"></div>':''}`);
 if(note)loadProblemHistory(note.id);
 d.querySelector('form').onsubmit=async e=>{
   e.preventDefault();const f=e.target;
   try{await api('problems/workbook/'+inv.id,'POST',{previous:note?.id||0,remarks:f.remarks.value,ticket:f.ticket.value,resolved:f.resolved.checked});d.close();await refresh()}catch(err){toast(err.message)}
 }
}
