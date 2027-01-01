'use strict';
const ledger9=(()=>{
 const state={tab:'All',term:'',from:'',to:''};
 const tabs=['All','RUH','North','East','West','Qassim','Med','South','Done','INV-UP'];
 const regions=['','Riyadh','North','East','West','Qassim','Madinah','South'];
 const arabic=['الكل','الرياض','الشمال','الشرق','الغرب','القصيم','المدينة','الجنوب','تم التسليم','فواتير مرفوعة'];
 const date=d=>d?String(d).slice(0,10).split('-').reverse().join('.'):'';
 return function(){
 const t=loc;
 const orders=new Map(data.pos.map(p=>[p.id,p])),links=new Map();
 for(const inv of data.invoices||[]){
   if(['cancelled','returned'].includes(inv.status))continue;
   for(const id of Object.keys(inv.line_qty||{})){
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
 shell('<section id="ledger9"><nav></nav><div class="filters9"><input type="search" placeholder="'+t('Find PO, ASN, item or address','بحث عن أمر أو شحنة أو صنف')+'"><span></span><label>'+t('From','من')+' <input type="date"></label><label>'+t('To','إلى')+' <input type="date"></label><button class="secondary">'+t('Reset','مسح')+'</button></div><div class="totals9"></div><div class="sheet9"></div></section>',t('Outstanding POs','الأوامر القائمة'));
 const el=document.querySelector('#ledger9');
 if(!el)return;
 const [search,from,to]=el.querySelectorAll('input');
 search.value=state.term;from.value=state.from;to.value=state.to;
 const val=v=>esc(String(v??''));
 function update(){
   const index=tabs.indexOf(state.tab),done=index===8,up=index===9;
   const names=lang==='ar'?arabic:tabs;
   el.querySelector('nav').innerHTML=names.map((label,i)=>'<button data-tab="'+i+'" aria-pressed="'+(i===index)+'">'+label+'</button>').join('');
   el.querySelector('.filters9 span').textContent=done||up?t('Delivery date','تاريخ التسليم'):t('Due date','الاستحقاق');
   const result=[];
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
       const manual=p.manual_asn&&!group.length&&!done&&!up&&!p.active_asns?.length&&!p.booked_qty&&['open','asn_booked'].includes(p.status);const asn=values('asn_number')||(manual?p.asn_number:'');
       const ref=group.map(i=>i.reference_number||i.number).filter(Boolean).join(' · ');
       const dateKey=done||up?(invoice?.delivered_at||'').slice(0,10):l.due_date;
       if(state.from&&(!dateKey||dateKey<state.from)||state.to&&(!dateKey||dateKey>state.to))continue;
       if(![p.number,p.customer_po,l.item_code,address,ref,asn,p.region].join(' ').toLowerCase().includes(state.term.trim().toLowerCase()))continue;
       const status=up?t('Uploaded','مرفوع'):done?t('Delivered','تم التسليم'):group.some(i=>i.status==='dispatched')?t('Dispatched','شُحنت'):asn&&manual?t('ASN entered','تم إدخال الإشعار'):asn?t('ASN booked','محجوز'):l.received_qty?t('Partial','جزئي'):t('Pending','معلق');
       const quantity=invoice?invoice.line_qty[l.id]:done||up?l.received_qty:l.quantity;
       const days=(Date.parse(l.due_date)-Date.parse(data.today))/86400000;
       const shade=done||up||!Number.isFinite(days)?'':days<0?'late':days<=7?'soon':days<=14?'near':'later';
       result.push({p,l,quantity,dateKey,shade,group,cells:[status,ref,done||up?date(dateKey):manual?date(p.asn_date):[...new Set(group.map(i=>date(i.asn_date)))].join(' · '),asn,p.number,l.item_code,fmt(quantity),fmt(l.outstanding_qty),date(l.due_date),address,p.customer_po]})
     }
   }
   result.sort((a,b)=>(done||up?-1:1)*String(a.dateKey||'').localeCompare(String(b.dateKey||''))||a.p.number.localeCompare(b.p.number));
   const headers=[t('Status','الحالة'),t('Invoice','الفاتورة'),done||up?t('Delivered','التسليم'):t('ASN date','موعد الشحنة'),'ASN ID','PO #',t('Item','الصنف'),done||up?t('Received','المستلم'):t('Ordered','المطلوب'),t('Left','المتبقي'),t('Due date','الاستحقاق'),t('Delivery address','عنوان التسليم'),t('Cust PO','أمر العميل')];
   const left=new Map(result.map(r=>[r.l.id,r.l.outstanding_qty]));
   el.querySelector('.totals9').textContent=[new Set(result.map(r=>r.p.id)).size+' '+t('POs','أوامر'),fmt(result.reduce((n,r)=>n+Number(r.quantity||0),0))+' '+headers[6],fmt([...left.values()].reduce((a,b)=>a+b,0))+' '+headers[7]].join('     /     ');
   el.querySelector('.sheet9').innerHTML='<table><thead><tr>'+headers.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+result.map(({p,cells,shade})=>'<tr>'+cells.map((v,i)=>'<td class="'+(i===8?shade:'')+'">'+(i===4?'<button onclick="openPO('+Number(p.id)+')">'+val(v)+'</button>':'<bdi>'+val(v)+'</bdi>')+'</td>').join('')+'</tr>').join('')+'</tbody></table>'+(result.length?'':'<p>'+t('No matching orders','لا توجد أوامر مطابقة')+'</p>');
   const sheet=el.querySelector('.sheet9');
   if(can('invoice_edit')&&!up)result.forEach(({p,l,group},idx)=>{
     const row=sheet.querySelector('tbody').rows[idx];
     if(!group.length&&(done||p.booked_qty))return;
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
       const dialog=workspaceDialog('PO '+p.number+' · '+(inv?.reference_number||inv?.number||l.item_code),
         '<form class="form one ledgerForm10"><label>'+t('Status','الحالة')+'<select name="stage">'+
         (done?'<option value="uploaded">'+t('Invoiced up → INV-UP','تم رفع الفاتورة')+'</option>':
         '<option value="delivered">'+t('Delivered → Done','تم التسليم')+'</option>'+(inv?.status==='booked'?'<option value="dispatched">'+t('Dispatched','تم الشحن')+'</option>':''))+'</select></label>'+
         (inv?'<p>'+t('Entire invoice','كامل الفاتورة')+' · '+fmt(inv.quantity)+' '+t('pcs','قطعة')+' · '+Object.keys(inv.line_qty).length+' '+t('lines','بنود')+'</p>':
         '<label>'+t('Invoice number','رقم الفاتورة')+'<input required name="ref"></label><label>'+t('Batch · available','التشغيلة · المتاح')+'<select required name="lot"><option value="">'+t('Choose batch','اختر التشغيلة')+'</option>'+batch.map(b=>'<option value="'+b.id+'">'+val(b.batch_no)+' · '+fmt(b.free_quantity)+'</option>').join('')+'</select></label><label>'+t('Quantity','الكمية')+'<input name="qty" required type="number" min="1" max="'+l.outstanding_qty+'" value="'+l.outstanding_qty+'"></label>')+
         '<p role="alert"></p><button class="primary">'+t('Confirm','تأكيد')+'</button></form>');
       const f=dialog.querySelector('form'),msg=f.querySelector('p[role]'),btn=f.querySelector('button');
       f.onchange=()=>{msg.textContent=f.stage.value==='delivered'?t('Delivery deducts stock.','سيتم خصم المخزون عند التسليم.'):''};
       f.onchange();
       if(!inv&&!batch.length){msg.textContent=t('No available batch. Check Inventory first.','لا توجد تشغيلة متاحة. راجع المخزون.');btn.disabled=true}
       f.onsubmit=async e=>{
         e.preventDefault();btn.disabled=true;
         try{
           await send({operation:f.stage.value,confirmed:true,booking:inv?null:{number:f.ref.value,po_id:p.id,lines:[{po_line_id:l.id,batch_id:+f.lot.value,quantity:+f.qty.value}]}});
           dialog.close()
         }catch(err){msg.textContent=err.message;btn.disabled=false}
       }
     };
     for(const col of done?[0]:[0,2,3]){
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
 el.querySelector('.filters9 button').onclick=()=>{search.value=from.value=to.value='';search.oninput()};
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
