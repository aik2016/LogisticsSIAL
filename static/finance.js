'use strict';
async function excelAdvice(target,r){
 if(!/\.xlsx$/i.test(r.filename)){target.textContent=loc('Choose the NUPCO Excel file (.xlsx)','اختر ملف نوبكو بصيغة إكسل');return}
 const path='payment-advice/review/'+r.id;
 const lines=await api(path),ready=lines.filter(x=>x.pid);
 const labels={new:loc('New','جديد'),accumulate:loc('Additional','دفعة إضافية'),duplicate:loc('Duplicate','مكرر'),unknown:loc('Unknown PO','أمر غير موجود'),legacy:loc('Verify prior balance','راجع الرصيد السابق'),conflict:loc('Conflict','تعارض'),invalid:loc('Check fields','تحقق من الحقول')};
 const counts=Object.keys(labels).map(k=>[k,lines.filter(x=>x.state===k).length]).filter(x=>x[1]);
 target.innerHTML=`<div class="op-actions"><strong>${lines.length} · ${loc('Rows','صفوف')}</strong>${counts.map(([k,n])=>`<span class="pill">${labels[k]} · ${n}</span>`).join('')}</div>
 <p>${loc('Only new and additional payments will post. Enter invoice totals if known. Confirm deposits separately.','تُسجّل الدفعات الجديدة والإضافية فقط. أدخل إجمالي الفاتورة إن توفر. أكّد الإيداع بشكل منفصل.')}</p>
 <form><div class="op-scroll"><table class="advice-grid"><thead><tr>${[loc('Row','الصف'),loc('Result','النتيجة'),'PO',tr('invoice'),loc('Reference','المرجع'),loc('Payment','الدفع'),loc('Document','المستند'),'SAR',loc('PO cumulative','تراكمي للأمر'),loc('Invoice total','إجمالي الفاتورة')].map(h=>'<th>'+h+'</th>').join('')}</tr></thead>
 <tbody>${lines.map(x=>`<tr><td>${esc(x.sheet)} · ${x.line}</td><td><span class="pill ${x.pid?'':'warn'}">${labels[x.state]}</span></td>
 ${[x.po,x.invoice,x.reference,x.payment,x.document,typeof x.amount==='number'?sar(x.amount):x.amount,x.pid?sar(x.cumulative):'—'].map(k=>'<td><bdi>'+esc(String(k))+'</bdi></td>').join('')}
 <td>${x.pid?`<input type="number" min=".01" step=".01" aria-label="SAR ${x.invoice}" value="${x.due?x.due/100:''}" ${x.due?'readonly':''}>`:'—'}</td></tr>`).join('')}</tbody></table></div>
 <div class="op-actions"><strong>${ready.length} · ${sar(ready.reduce((s,x)=>s+x.amount,0))} SAR</strong><button class="primary" ${ready.length?'':'disabled'}>${loc('Approve','اعتماد')}</button><span role="alert"></span></div></form>`;
 target.querySelector('form').onsubmit=async e=>{
  e.preventDefault();const fields=target.querySelectorAll('input'),btn=target.querySelector('button');btn.disabled=true;
  try{
   const response=await api(path,'POST',ready.map((row,i)=>({row,due:fields[i].value})));
   if(response.remaining){await refresh();await specialReview(r);toast(loc('Posted','تم التسجيل')+' '+response.posted)}
   else{follow.completeUpload(r.id);uploadCurrent=null;await refresh();showLedger()}
  }catch(error){target.querySelector('[role=alert]').textContent=error.message;btn.disabled=false}
 };
}
async function recoverPrices(btn){
 btn.disabled=true;
 let after=0,count=0,failed=0;
 try{
 do{
 const x=await api('reports/recover-prices?after='+after,'POST',{});
 count+=x.updated;failed+=x.failed;after=x.next;btn.textContent=loc('Prices recovered','الأسعار المسترجعة')+' '+count
 }while(after&&btn.isConnected);
 await refresh();toast(loc('Prices recovered','الأسعار المسترجعة')+' '+count+' · '+loc('Files to check','ملفات للمراجعة')+' '+failed)
 }catch(e){toast(e.message)}finally{btn.disabled=false}
}
async function pricesPanel(el,pid){
 if(!el.open)return;
 const host=el.querySelector('section');
 try{
 const x=await api('reports/prices/'+pid);
 host.innerHTML=`<div class="op-scroll"><table class="advice-grid"><tr>${[tr('item'),loc('Unit price','سعر الوحدة'),loc('Ordered','المطلوب'),loc('Delivered','المسلّم'),loc('Outstanding','المتبقي')].map(k=>'<th>'+k+'</th>').join('')}</tr>
 ${x.lines.map(l=>`<tr><td>${esc(l.item_code)} · ${esc(l.line_no)}</td><td>${user.is_admin?`<button class="secondary" onclick="priceStudio(${l.id})">${l.price??loc('Set price','إدخال السعر')}</button>`:l.price??'—'}</td>${['ordered','delivered','balance'].map(k=>'<td>'+(l[k]??'—')+'</td>').join('')}</tr>`).join('')}</table></div>
 ${x.checks.map(z=>`<p class="alert danger">${esc(z.number)} · PO ${z.expected} · GR ${z.gr??'—'} · ${tr('invoice')} ${z.billed??'—'}</p>`).join('')}
 <details><summary>${loc('Price history','سجل الأسعار')}</summary>${x.history.map(h=>'<p>'+esc([h.stamp,h.contract,h.line_no,h.sku,h.price,h.source].join(' · '))+'</p>').join('')}</details>`
 }catch(e){host.textContent=e.message}
}
const financeShell=shell;
shell=function(content,...args){
 if(view==='open'&&selectedPO&&can('reports_view'))content+=`<details class="card" ontoggle="pricesPanel(this,${Number(selectedPO)})"><summary>${loc('PO values','قيم أمر الشراء')} · SAR</summary><section></section></details>`;
 if(view==='admin'&&user.is_admin)content=`<div class="op-actions"><button class="secondary" onclick="recoverPrices(this)">${loc('Recover PO prices','استرجاع أسعار الأوامر')}</button></div>`+content;
 financeShell(content,...args)
}
