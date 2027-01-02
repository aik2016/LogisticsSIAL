function shipmentHistory(po){
  const events=(data.shipment_history||[]).filter(event=>event.po_id===po.id);
  if(!events.length)return '';
  return `<details class="card"><summary>Shipment activity</summary>${table([tr('status'),tr('user'),tr('date'),tr('reason')],events.map(event=>`<tr><td>${st(event.status)}</td><td>${esc(event.actor)}</td><td>${esc(event.created_at)} UTC</td><td>${esc(event.reason)}</td></tr>`))}</details>`;
}
function paymentIntake(){
  if(!can('accounting_edit'))return '';
  return `<section class="actions"><button class="secondary" onclick="follow.choose('payment');go('imports')">${bilingual('Payments · Excel','المدفوعات · إكسل')}</button></section>`;
}
function documentIntake(){
  const types=['GR','MRR','RCV','ASN','Invoice','PO','Rejection Form','Delivery Note','Other'];
  return `<section class="card"><h3>${bilingual('Upload Document','رفع مستند')}</h3><label>Document type<select id="intake-kind" onchange="document.getElementById('intake-file').disabled=!this.value">${choices([['','Choose document type'],...types.map(t=>[t,t])])}</select></label><input id="intake-file" disabled type="file" accept=".pdf,.png,.jpg,.jpeg" onchange="uploadIntake(this,'document-intake')"><div id="document-upload-result" role="status"></div><details ontoggle="if(this.open)loadDocumentReview()"><summary>Files needing review</summary><div id="document-review-list"></div></details></section>`;
}
async function uploadIntake(input,path){
  const file=input.files[0];
  if(!file)return;
  if(path==='due-region-archive'&&!confirm('Apply archive rules using this Due and Region workbook?')){input.value='';return}
  input.disabled=true;
  const payload=new FormData();payload.set('file',file);if(path==='document-intake')payload.set('document_type',document.getElementById('intake-kind').value);
  try{
    const response=await api(path,'POST',payload);
    if(path==='payment-advice'){lastAdviceBatch=response.batch_id;await refresh();toast(`${response.posted} receipts posted`)}
    else if(path==='due-region-archive'){await refresh();const result=document.getElementById('document-upload-result');if(result)result.textContent=`${response.changed} changed. Conflicting POs left for review: ${response.conflicts.join(', ')||'None'}`;toast('Archive rules applied')}
    else{
      const result=document.getElementById('document-upload-result');
      if(result)result.textContent=response.status==='review'?`Review required: ${response.reason}`:`${response.status}: ${response.kind} · ${response.po_number}`;
    }
  }catch(error){toast(error.message)}
  finally{input.disabled=false;input.value=''}
}

async function loadDocumentReview(){
  const target=document.getElementById('document-review-list');
  try{
    const records=await api('document-intake');
    target.innerHTML=table(['File','Reason'],records.map(row=>`<tr><td><a href="/api/document-intake/${row.id}">${esc(row.filename)}</a></td><td>${esc(row.reason)}</td></tr>`));
  }catch(error){toast(error.message)}
}
