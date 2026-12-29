'use strict';
// A directory is cached only on browsers explicitly designated by the owner.
function syncDirectory(){
 if(!isOwner())return;
 try{if(localStorage.sialDirectory)localStorage.sialDirectory=JSON.stringify(users.filter(u=>u.active).map(u=>u.username))}catch{}
}
function trustBrowser(box){
 if(!isOwner())return;
 try{
  if(box.checked){localStorage.sialDirectory='[]';syncDirectory()}
  else localStorage.removeItem('sialDirectory')
 }catch{box.checked=false;toast(loc('Storage unavailable','التخزين غير متاح'))}
}
function directory(){
 try{return JSON.parse(localStorage.sialDirectory||'[]')}catch{return []}
}
const originalUsers=loadUsers;
loadUsers=async function(){await originalUsers();syncDirectory()};
const standardShell=shell;
shell=function(...args){
 standardShell(...args);
 if(isOwner()){
  syncDirectory();
  if(view==='admin')document.querySelector('.main .page-title')?.insertAdjacentHTML('afterend',
   '<label class="trust check"><input type="checkbox" '+(directory().length?'checked':'')+' onchange="trustBrowser(this)">'+loc('Show active usernames at sign-in on this trusted browser','عرض أسماء المستخدمين النشطين عند الدخول على هذا المتصفح الموثوق')+'</label>');
 }
};
const originalLogin=loginView;
loginView=function(reset=false){
 originalLogin(reset);
 const root=document.querySelector('.login'),form=root.querySelector('form');
 root.classList.add('entrance');
 root.querySelector('.brand h1').innerHTML='Sial <span>Medical</span>';
 root.querySelector('.brand button').className='secondary';
 if(reset)return;
 root.querySelector('h3').textContent=loc('Welcome back','مرحباً بعودتك');
 root.querySelector('h3').insertAdjacentHTML('afterend','<p>'+loc('Sign in to Sial Logistics','تسجيل الدخول إلى سيال للخدمات اللوجستية')+'</p>');
 const name=form.elements.username,pw=form.elements.password;
 Object.assign(name,{id:'username',autocomplete:'username',autocapitalize:'none',spellcheck:false});
 Object.assign(pw,{id:'current-password',autocomplete:'current-password',dir:'ltr'});
 form.method='post';
 let chosen='';
 const names=directory();
 if(names.length){
  const pick=document.createElement('select');
  pick.className='pick-user';pick.setAttribute('aria-label',loc('Choose username','اختر المستخدم'));
  pick.innerHTML='<option value="">'+loc('Choose username','اختر المستخدم')+'</option>'+names.map(x=>'<option>'+esc(x)+'</option>').join('');
  pick.onchange=()=>{if(!pick.value)return;chosen=name.value=pick.value;pw.value='';pick.selectedIndex=0;pw.focus()};
  const row=document.createElement('div');row.className='name-row';name.after(row);row.append(name,pick);
 }
 name.addEventListener('input',e=>{if(e.inputType==='insertText'||e.inputType==='deleteContentBackward')chosen=name.value.trim()});
 name.addEventListener('blur',()=>{if(!pw.value)chosen=name.value.trim()});
 form.addEventListener('submit',e=>{
  if(chosen&&chosen!==name.value.trim()&&!confirm(loc('Sign in as ','تسجيل الدخول باسم ')+name.value+'?')){
   e.preventDefault();e.stopImmediatePropagation();name.value=chosen;pw.value='';pw.focus();
  }
 },true);
 const wrap=document.createElement('div');wrap.className='password-wrap';
 pw.after(wrap);wrap.append(pw);
 const toggle=document.createElement('button');toggle.type='button';
 toggle.innerHTML='<i data-lucide="eye"></i>';toggle.setAttribute('aria-label',loc('Show password','إظهار كلمة المرور'));
 toggle.onclick=()=>{pw.type=pw.type==='password'?'text':'password';toggle.setAttribute('aria-pressed',String(pw.type==='text'))};
 wrap.append(toggle);window.lucide?.createIcons();
};

function missingProof(){
 const docs=new Set((data.documents||[]).map(d=>d.po_id+':'+String(d.document_type).toUpperCase()));
 return data.pos.flatMap(p=>{
  const address=[p.address,p.address_ar].filter(Boolean).join(' ').trim();
  if(p.historical_only||p.archived||p.status==="cancelled"||!(p.delivered_qty>0)||!String(p.number).startsWith('300')||!address||/nupco|نوبكو/i.test(address))return [];
  const kind=p.is_ngh?'MRR':'RCV';
  return docs.has(p.id+':'+kind)?[]:[{...p,kind,destination:p.customer||address}];
 });
}
function openQueue(id){
 const node=document.querySelector(id);if(!node)return;
 node.open=true;node.scrollIntoView({block:'start',behavior:'smooth'});
}
function weeklyPage(){travel(()=>{reportSection='weekly';opGo('reports')})}
const classicControl=controlView;
controlView=function(){
 classicControl();
 const main=document.querySelector('.main'),title=main?.querySelector('.page-title');
 if(!title)return;
 title.querySelector('h2').textContent=tr('control');
 const pending=missingProof();
 const cards=[
  [tr('open'),priorityCount('all'),'package',"showPriority('all',true)"],
  [priorityLabels().urgent,priorityCount('urgent'),'clock',"showPriority('urgent',true)"],
  [loc('Missing receipts','مستندات الاستلام'),pending.length,'file-text',"openQueue('#proof-list')"]
 ];
 if(can('inventory_view')||can('inventory_edit')){
  const count=new Set(stockNeeds().filter(x=>x.gap).map(x=>x.item)).size;
  cards.push([loc('Stock shortages','نقص المخزون'),count,'boxes',"openShortages()"]);
 }
 const ar=lang==='ar';
 const date=new Date().toLocaleDateString(ar?'ar-SA-u-ca-gregory':'en-GB',{weekday:'long',day:'numeric',month:'long',year:'numeric',timeZone:'Asia/Riyadh'});
 title.insertAdjacentHTML('afterend',`
 <section class="welcome"><h2>${loc('Welcome','مرحباً')}${ar?'،':','} <bdi>${esc(user.username)}</bdi></h2><p>${esc(date)}</p>
 <div>${document.querySelector('.side [data-nav="imports"]')?`<button onclick="go('imports')"><i data-lucide="upload"></i>${loc('Upload files','رفع الملفات')}</button>`:''}
 ${policy().weekly&&can('reports_view')&&can('accounting_edit')?`<button class="glass" onclick="weeklyPage()"><i data-lucide="file-text"></i>${loc('Weekly PDF','التقرير الأسبوعي')}</button>`:''}</div></section>
 <section class="focus-cards">${policy().cards.map(k=>[k,cards[['orders','overdue','documents','shortages'].indexOf(k)]]).filter(([,c])=>c).map(([k,[label,value,icon,action]])=>`<button data-card="${k}" onclick="${action}"><strong>${fmt(value)}</strong><span>${esc(label)}</span><i data-lucide="${icon}"></i></button>`).join('')}</section>
 <details class="card" id="proof-list"><summary>${loc('Receiving documents','مستندات الاستلام')} · ${pending.length}</summary>
 ${pending.length?pending.map(p=>`<div class="proof"><button class="po-link" onclick="openPO(${Number(p.id)})">${esc(p.number)}</button><span>${esc(p.destination)}</span><b>${p.kind}</b></div>`).join(''):loc('No pending documents','لا توجد مستندات معلقة')}</details>`);
 main.querySelector('.experience-hero')?.remove();
 const panel=main.querySelector('#live-priorities');
 if(panel)main.querySelector('#proof-list').after(panel);
 window.lucide?.createIcons();
};
