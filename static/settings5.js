'use strict';

function policy(){return user?.policy||{}}
function permitted(action){return !policy().denied?.includes(action)}
function canOdoo(){return !!policy().canOdoo}
function applyPolicy(){
 const p=policy(),root=document.documentElement;
 lang=localStorage.getItem('sial-lang')||p.language||'ar';
 root.dataset.defaultTheme=p.theme||'light';
 root.style.setProperty('--size5',(p.fontSize||100)/100);
 root.style.setProperty('--late5',p.lateColor||'#f1bc32');
 root.style.setProperty('--problem5',p.problemColor||'#ec7140');
 applyAppearance()
}
function applyWorkspacePolicy(){
 const side=document.querySelector('.side'),hidden=policy().hidden||[];
 if(!side)return;
 const links=[...side.querySelectorAll('[data-nav],.studio-side')];
 const keep=links.find(x=>!hidden.includes(x.dataset.nav||'tasks'))||links[0];
 for(const link of links)if(link!==keep&&hidden.includes(link.dataset.nav||'tasks'))link.remove();
}
function reminderRows(){
 if(!user||!data?.today||!data.pos||user.role==='warehouse'||(!user.is_admin&&user.permissions.join(',')==='ngh_reschedule'))return [];
 const p=policy(),rows=[];
 function add(event,n,title,detail){
  if(!n||!p.events?.includes(event))return;
  const localKey='sial-alert-'+user.id+'-'+event,signature=data.today+'-'+n;
  rows.push({actor:'Sial',localKey,signature,title,detail,created_at:new Date().toISOString().slice(0,19).replace('T',' '),is_read:localStorage.getItem(localKey)===signature})
 }
 if(can('pos_view')||can('pos_edit')||can('invoice_edit')||can('accounting_edit')){
  const n=data.pos.filter(x=>x.is_pending&&x.days_to_due!=null&&x.days_to_due<=-p.overdueDays).length;
  add('overdue',n,loc('Overdue POs','الأوامر المتأخرة')+' · '+fmt(n),loc('Days overdue, at least ','الحد الأدنى لأيام التأخر ')+fmt(p.overdueDays));
  const count=missingProof().length;
  add('missing',count,loc('Missing receipts','مستندات الاستلام الناقصة')+' · '+fmt(count),loc('Check receiving documents in Control Center.','راجع مستندات الاستلام في مركز التحكم.'))
 }
 if(can('inventory_view')||can('inventory_edit')){
  const low=belowMinimum();
  add('low',low.length,loc('Below minimum stock','أقل من الحد الأدنى للمخزون')+' · '+fmt(low.length),loc('Review free quantities in Inventory.','راجع الكميات المتاحة في المخزون.'))
 }
 return rows
}

async function systemPreferences(){
 if(!isOwner()||document.getElementById('settings5'))return;
 const session=user,t=loc;
 let r;
 try{r=await api('admin/settings')}catch(e){return toast(e.message)}
 if(session!==user)return;
 const copy=x=>JSON.parse(JSON.stringify(x));
 let p=copy(r.values),tab='asn',saving=false;
 const d=document.createElement('dialog');
 d.id='settings5';d.setAttribute('aria-labelledby','systemTitle5');
 const categories=[
  ['stages','list-checks',t('PO statuses','حالات الأوامر')],
  ['asn','truck',t('ASN review','مراجعة إشعارات الشحن')],
  ['inventory','package',tr('inventory')],
  ['layout','layout-dashboard',t('Appearance','المظهر')],
  ['alerts','bell',t('Notifications','التنبيهات')],
  ['access','shield',t('Access','الصلاحيات')],
  ['history','history',t('Change history','سجل التغييرات')]];
 const sectionNames=[t('Summary','الملخص'),t('Deliveries','التسليم'),t('POs by issue date','حسب الإصدار'),t('Goods receipts','إشعارات الاستلام'),t('Receiving documents','مستندات الاستلام'),t('Unresolved problems','المشكلات العالقة'),t('Stock shortages','نقص المخزون'),t('Management notes','ملاحظات الإدارة'),t('Next steps','الخطوات القادمة'),t('ASN updates','تحديثات الشحن'),t('New problems','المشكلات الجديدة'),t('Team updates','تحديثات الفريق'),t('Invoice uploads','رفع الفواتير'),t('POs added','الأوامر المضافة'),t('PO changes','تعديلات الأوامر'),t('Stock to verify','مخزون للتحقق')];
 const eventNames=[t('Purchase orders','أوامر الشراء'),t('Bookings','الحجوزات'),tr('documents'),tr('inventory'),t('Problems','المشكلات'),t('Accounts','الحسابات'),t('Other activity','نشاط آخر'),t('Overdue POs','الأوامر المتأخرة'),t('Missing receipts','مستندات الاستلام الناقصة'),t('Low stock','انخفاض المخزون')];
 const dayNames=[t('Monday','الاثنين'),t('Tuesday','الثلاثاء'),t('Wednesday','الأربعاء'),t('Thursday','الخميس'),t('Friday','الجمعة'),t('Saturday','السبت'),t('Sunday','الأحد')];
 const actions={approve:t('Approve','اعتماد'),reject:t('Reject','رفض'),edit:t('Edit','تعديل'),export:t('Export','تصدير')};
 const labels={
 weekly:t('Weekly report','التقرير الأسبوعي'),reportDay:t('Archive day','يوم الأرشفة'),reportLanguage:t('Export language','لغة التصدير'),sections:t('Default PDF sections','أقسام التقرير الافتراضية'),
 daily:t('Daily team updates','التحديثات اليومية للفريق'),workingDays:t('Workdays','أيام العمل'),deadline:t('Deadline in Riyadh','الموعد بتوقيت الرياض'),
 pendingAsn:t('Allow pending ASNs','السماح بإشعارات الشحن المعلّقة'),autoReserve:t('Auto-approve verified uploads','تفعيل الحجز التلقائي افتراضياً'),
 shelfYears:t('Shelf life in years','مدة الصلاحية بالسنوات'),ownerDateFix:t('Only the main admin can correct stock dates from an ASN','تصحيح تواريخ المخزون من الإشعار للمسؤول الرئيسي فقط'),
 shortageMode:t('Shortage view','عرض النقص'),minimumStock:t('Minimum free stock','الحد الأدنى للمخزون المتاح'),batchSuffix:t('Batch number ending','نهاية رقم الدفعة'),odooUsers:t('Odoo reviewers','مراجعو أودو'),
 hidden:t('Hidden shortcuts','الاختصارات المخفية'),cards:t('Dashboard cards','بطاقات لوحة التحكم'),theme:t('Theme','المظهر'),language:t('Language','اللغة'),fontSize:t('Text size','حجم الخط'),lateColor:t('Overdue PO','أمر متأخر'),problemColor:t('PO with a problem','أمر به مشكلة'),
 events:t('Notify me about','أنواع التنبيهات'),recipients:t('Recipients','المستلمون'),overdueDays:t('Days overdue before an alert','أيام التأخير قبل التنبيه'),sessionMinutes:t('Sign out after','تسجيل الخروج بعد'),blocked:t('Account restrictions','قيود الحسابات')};
 const langs=[['en','English'],['ar','العربية']];
 const active=r.people.filter(u=>u.active);
 const names=active.map(u=>u.username);
 const delegates=active.filter(u=>u.username!=='admin'&&u.role!=='warehouse'&&(u.is_admin||u.permissions.split(',').includes('inventory_edit'))).map(u=>u.username);
 const types={orders:tr('open'),overdue:eventNames[8],documents:eventNames[9],shortages:sectionNames[6]};
 const nav=['reports','nup','mail','search','ngh','open','inventory','imports','merge'];
 const navNames=nav.map(k=>k==='merge'?tr('mergePDF'):k==='tasks'?tr('studio'):tr(k));
 const dirty=()=>JSON.stringify(p)!==JSON.stringify(r.values);
 const icon=k=>`<i data-lucide="${k}" aria-hidden="true"></i>`;
 const box=(title,body,note='')=>`<section><h3>${esc(title)}</h3>${note?`<p>${esc(note)}</p>`:''}${body}</section>`;
 const grid=body=>'<div class="grid5">'+body+'</div>';
 const toggle=(key,note)=>`<label class="toggle5"><span>${labels[key]}<small>${esc(note)}</small></span><input type="checkbox" role="switch" data-key="${key}" ${p[key]?'checked':''}></label>`;
 const select5=(key,options)=>`<label>${labels[key]}<select data-key="${key}">${choices(options,p[key])}</select></label>`;
 const input=(key,type,attrs='')=>`<label>${labels[key]}<input data-key="${key}" type="${type}" value="${esc(p[key])}" required ${attrs}></label>`;
 const check=(key,v,label,checked)=>`<label class="pick5"><input type="checkbox" data-list="${key}" data-value="${esc(v)}" ${checked?'checked':''}><bdi>${esc(label)}</bdi></label>`;
 const picks=(key,list,text=list)=>grid(list.map((v,i)=>check(key,v,text[i],key==='hidden'?!p[key].includes(v):p[key].includes(v))).join(''));
 const move=(i,dir)=>`<button type="button" data-index="${i}" data-move="${dir}" aria-label="${dir<0?t('Move up','تحريك لأعلى'):t('Move down','تحريك لأسفل')}" ${i+dir<0||i+dir>=p.cards.length?'disabled':''}>${icon(dir<0?'arrow-up':'arrow-down')}</button>`;
 function asn(){
  return box(t('Booking rules','قواعد الحجز'),toggle('pendingAsn',t('Accept Approval Pending and Creation Pending for manual approval in Sial. Keep the original NUPCO status.','اسمح باعتماد إشعارات انتظار الموافقة أو الإنشاء داخل سيال واحتفظ بحالة نوبكو.'))+
   toggle('autoReserve',t('Automatically process verified PDFs and approved ASNs. Exceptions stay in review.','اعتماد المستندات المطابقة وإشعارات الشحن المعتمدة تلقائياً.')))+
   box(t('Batch dates','تواريخ الدفعة'),grid(input('shelfYears','number','min="1" max="20"'))+toggle('ownerDateFix',t('A correction always needs explicit approval. Turning this off still requires inventory edit access.','يجب اعتماد التصحيح صراحةً. عند إيقاف هذا الخيار تبقى صلاحية تعديل المخزون مطلوبة.')),t('Expiry is the manufacturing date plus the shelf life, minus one day.','تاريخ الانتهاء هو تاريخ التصنيع مضافاً إليه مدة الصلاحية ناقص يوم واحد.'))
 }
 function inventory(){
  return box(t('Shortages by item','النقص حسب الصنف'),grid(select5('shortageMode',[['cumulative',t('Cumulative balance','الرصيد التراكمي')],['monthly',t('New each month','النقص الجديد لكل شهر')]])),t('The cumulative total uses the last balance. Monthly totals add only new shortages.','الإجمالي التراكمي هو الرصيد الأخير. الإجمالي الشهري يجمع النقص الجديد فقط.'))+
   box(labels.minimumStock,grid(r.items.map(code=>`<label><bdi>${esc(code)}</bdi><input type="number" min="0" max="1000000000" data-minimum="${esc(code)}" placeholder="${t('Off','معطل')}" value="${Object.hasOwn(p.minimumStock,code)?p.minimumStock[code]:''}"></label>`).join(''))||tr('noRows'),t('Enter a minimum in pieces to flag low stock. Leave blank to turn off the alert.','أدخل الحد الأدنى بالقطع للتنبيه عند انخفاض المخزون. اترك الحقل فارغاً لإلغاء التنبيه.'))+
   box(t('Odoo comparison','مقارنة أودو'),grid(input('batchSuffix','text','pattern="[A-Z0-9]{1,8}" maxlength="8" dir="ltr"'))+'<h4>'+labels.odooUsers+'</h4>'+picks('odooUsers',delegates),t('Only batches ending in this code are included. The main admin always has access. Eligible reviewers need inventory edit and approval rights to apply changes.','تُدرج الدفعات المنتهية بهذا الرمز فقط. للمسؤول الرئيسي صلاحية دائمة. يتطلب التطبيق صلاحية تعديل المخزون والاعتماد.'))
 }
 function layout(){
  return box(t('Workspace defaults','إعدادات مساحة العمل'),grid(select5('theme',[['light',t('Light','فاتح')],['dark',t('Dark','داكن')],['auto',t('System','النظام')]])+select5('language',langs)+select5('fontSize',[95,100,110,120].map(n=>[n,n+'%']))),t('Personal language and theme choices take priority on each device.','تُعطى الأولوية لاختيارات اللغة والمظهر الشخصية على كل جهاز.'))+
   box(labels.cards,[...p.cards,...r.defaults.cards.filter(k=>!p.cards.includes(k))].map((k,i)=>`<div class="sort5">${check('cards',k,types[k],p.cards.includes(k))}${p.cards.includes(k)?move(i,-1)+move(i,1):''}</div>`).join(''))+
   box(t('Visible menu links','روابط القائمة الظاهرة'),picks('hidden',nav,navNames),t('Hiding a shortcut does not change permissions.','إخفاء الاختصار لا يغير الصلاحيات.'))+
   box(t('PO highlights','ألوان تنبيهات الأوامر'),grid(input('lateColor','color')+input('problemColor','color')))
 }
 function alerts(){
  return box(labels.events,picks('events',r.defaults.events,eventNames)+(p.events.includes('overdue')?grid(input('overdueDays','number','min="1" max="365"')):''),t('Alerts appear inside Sial. No email is sent.','تظهر التنبيهات داخل سيال فقط. لا تُرسل رسائل بريد إلكتروني.'))+
   box(labels.recipients,`<label class="pick5"><input type="checkbox" data-everyone ${p.recipients===null?'checked':''}>${t('All eligible users','جميع المستخدمين المؤهلين')}</label>`+(p.recipients===null?'':picks('recipients',names)),t('Each person only sees activity they have permission to view.','يرى كل مستخدم النشاط المسموح له فقط.'))
 }
 function access(){
  const accounts=r.people.filter(u=>u.username!=='admin');
  return box(t('Session length','مدة الجلسة'),grid(select5('sessionMinutes',[15,30,60,120,240,480,720].map(n=>[n,n+' '+t('minutes','دقيقة')]))),t('Applies from the next sign-in.','يسري من تسجيل الدخول التالي.'))+
   box(labels.blocked,accounts.map(({username,active})=>`<h4><bdi>${esc(username)}</bdi> ${active?'':t('Inactive','غير نشط')}</h4>`+grid(Object.entries(actions).map(([k,label])=>`<label class="pick5"><input type="checkbox" data-person="${esc(username)}" data-action="${k}" ${Object.hasOwn(p.blocked,username)&&p.blocked[username].includes(k)?'':'checked'}>${label}</label>`).join(''))).join('')||tr('noRows'),t('Uncheck a permission to restrict it. Checking it restores the account’s existing role limits.','أزل العلامة لتقييد الصلاحية. إعادة العلامة تعيد حدود الدور الأصلي فقط.'))
 }
 function history(){
  function describe(v){
   if(typeof v==='boolean')return v?t('On','مفعل'):t('Off','معطل');
   if(v===null)return t('All eligible users','جميع المستخدمين المؤهلين');
   if(Array.isArray(v))return v.join(', ')||'—';
   if(typeof v==='object')return Object.entries(v).map(([k,n])=>k+' · '+n).join(', ')||'—';
   return String(v)
  }
  return r.history.map(h=>box(h.actor+' · '+new Date(h.stamp.replace(' ','T')+'Z').toLocaleString(lang==='ar'?'ar-SA-u-ca-gregory':'en-GB',{timeZone:'Asia/Riyadh'}),Object.entries(h.changed).map(([k,pair])=>`<div class="delta5"><strong>${esc(labels[k]||k)}</strong><del>${esc(describe(pair[0]))}</del><bdi>${esc(describe(pair[1]))}</bdi></div>`).join(''))).join('')||box(t('No changes yet','لم تُجرَ تغييرات بعد'),'',t('Saved settings will appear here.','ستظهر الإعدادات المحفوظة هنا.'))
 }
 function stages(){
  return '<button type="button" data-new class="primary">'+t('Add status','إضافة حالة')+'</button>'+p.stages.map((x,i)=>{
   const custom=x.key.startsWith('custom_');
   const select=(k,title,opts)=>'<label>'+title+'<select data-field="'+k+'">'+opts.map(([v,name])=>'<option value="'+v+'" '+(v===x[k]?'selected':'')+'>'+name+'</option>').join('')+'</select></label>';
   const flag=(k,en,ar)=>'<label><input data-field="'+k+'" type="checkbox" '+(x[k]?'checked':'')+'>'+t(en,ar)+'</label>';
   return `<fieldset class="status12" data-index="${i}"><legend>${custom?t('Custom','مخصصة'):esc(r.defaults.stages.find(y=>y.key===x.key).en)}</legend>
    <div><label>English<input required maxlength="48" data-field="en" value="${esc(x.en)}"></label>
    <label>العربية<input required dir="rtl" maxlength="48" data-field="ar" value="${esc(x.ar)}"></label>
    <input aria-label="Color" type="color" data-field="color" value="${x.color}">
    <button type="button" data-sort="-1" aria-label="Move up">↑</button><button type="button" data-sort="1" aria-label="Move down">↓</button></div>
    <div>${!['pending','partial','asn'].includes(x.key)?flag('active','Active','نشط')+select('scope',t('PO prefix','البادئة'),[['',t('All','الكل')],['300','300'],['460','460']].filter(([v])=>!/^m(rr_|p_)/.test(x.key)||v==='300')):''}
    ${custom?select('action',t('Workflow','الإجراء'),[['note',t('Status only','الحالة فقط')],['delivered',t('Deliver · quantity required','تسليم بكمية')],['uploaded',t('GR → INV-UP','رفع الفاتورة')]]):''}
    ${['pending','partial','asn'].includes(x.key)?t('Automatic label','تسمية تلقائية'):flag('reason','Require reason','سبب')+flag('ticket','Require ticket','تذكرة')+flag('follow','Follow-up date','تاريخ المتابعة')}
    ${custom?'<button type="button" data-delete>'+t('Delete','حذف')+'</button>':''}</div></fieldset>`
  }).join('')
 }
 const views={stages,asn,inventory,layout,alerts,access,history};
 d.innerHTML=`<header><span>${icon('settings')}</span><h2 id="systemTitle5">${t('System settings','إعدادات النظام')}</h2><button data-exit aria-label="${tr('cancel')}">${icon('x')}</button></header>
 <div class="body5"><nav></nav><form id="form5"></form></div>
 <footer><button data-reset>${t('Restore defaults','استعادة الإعدادات الافتراضية')}</button><span role="status"></span><button data-save class="primary">${t('Save changes','حفظ التغييرات')}</button></footer>`;
 document.body.append(d);
 const form=d.querySelector('form'),notice=d.querySelector('[role="status"]'),save=d.querySelector('[data-save]');
 const state=()=>{save.disabled=saving||!dirty();notice.textContent=dirty()?t('Unsaved changes','تغييرات غير محفوظة'):''};
 function render5(top=false){
  const y=top?0:form.scrollTop;
  d.querySelector('nav').innerHTML=categories.map(([k,ico,label])=>`<button data-tab="${k}" aria-pressed="${k===tab}">${icon(ico)}${label}</button>`).join('');
  form.innerHTML=views[tab]();
  window.lucide?.createIcons();
  form.scrollTop=y;d.querySelector('[aria-pressed=true]')?.scrollIntoView({block:'nearest',inline:'nearest'});state()
 }
 function valid(){
  if(!form.reportValidity())return false;
  if(!p.workingDays.length){notice.textContent=t('Choose a workday','اختر يوم عمل');return false}
  return true
 }
 form.onsubmit=e=>e.preventDefault();
 form.oninput=({target:x})=>{
  const a=x.dataset;
  if(a.field){
   p.stages[+x.closest('fieldset').dataset.index][a.field]=x.type==='checkbox'?x.checked:x.value;state();return
  }
  if(a.key){
   if(a.key==='batchSuffix')x.value=x.value.toUpperCase();
   p[a.key]=x.type==='checkbox'?x.checked:typeof r.defaults[a.key]==='number'?Number(x.value):x.value
  }else if(a.minimum){
   if(x.value==='')delete p.minimumStock[a.minimum];else p.minimumStock={...p.minimumStock,[a.minimum]:Number(x.value)}
  }else if(a.list){
   const list=p[a.list],v=a.list==='workingDays'?Number(a.value):a.value;
   if(a.list==='workingDays'&&list.length===1&&!x.checked){x.checked=true;notice.textContent=t('Choose at least one workday','اختر يوم عمل واحد على الأقل');return}
   p[a.list]=(x.checked!==(a.list==='hidden'))?[...list,v]:list.filter(k=>k!==v)
  }else if(a.person){
   const arr=Object.hasOwn(p.blocked,a.person)?p.blocked[a.person]:[];
   const value=x.checked?arr.filter(a1=>a1!==a.action):[...arr,a.action];
   if(!value.length)delete p.blocked[a.person];else p.blocked={...p.blocked,[a.person]:value}
  }else if(x.hasAttribute('data-everyone'))p.recipients=x.checked?null:[...names];
  state()
 };
 form.onchange=({target:x})=>{
  if(['weekly','daily'].includes(x.dataset.key)||x.hasAttribute('data-everyone')||x.dataset.list==='cards'||x.dataset.list==='events'&&x.dataset.value==='overdue')render5()
 };
 function exit(){if(!saving&&(!dirty()||confirm(t('Discard unsaved changes?','تجاهل التغييرات غير المحفوظة؟'))))d.close()}
 d.oncancel=e=>{e.preventDefault();exit()};
 d.onclose=()=>d.remove();
 d.onclick=async e=>{
  const b=e.target.closest('button');if(!b||saving)return;
  if(b.hasAttribute('data-new')){
   p.stages.unshift({key:'custom_'+crypto.randomUUID().replaceAll('-',''),en:'',ar:'',scope:'',color:'#4347b7',active:true,reason:false,ticket:false,follow:false,action:'note'});
   render5(true);form.querySelector('[data-field=en]').focus();return
  }
  if(b.closest('.status12')){
   const i=+b.closest('fieldset').dataset.index,j=i+Number(b.dataset.sort);
   if(b.hasAttribute('data-delete'))p.stages.splice(i,1);
   else if(p.stages[j])[p.stages[i],p.stages[j]]=[p.stages[j],p.stages[i]];
   return render5()
  }
  if(b.hasAttribute('data-exit'))return exit();
  if(b.dataset.tab&&valid()){tab=b.dataset.tab;return render5(true)}
  if(b.hasAttribute('data-move')){
   const from=Number(b.dataset.index),to=from+Number(b.dataset.move);
   [p.cards[from],p.cards[to]]=[p.cards[to],p.cards[from]];return render5()
  }
  if(b.hasAttribute('data-reset')&&confirm(t('Restore all defaults, including access restrictions? Review before saving.','استعادة الإعدادات الافتراضية بما فيها قيود الحسابات؟ راجعها قبل الحفظ.'))){p=copy(r.defaults);return render5()}
  if(b===save&&valid()){
   saving=true;save.disabled=true;form.inert=true;
   try{
    await api('admin/settings','PUT',{version:r.version,values:p});
    await refresh();d.close();toast(t('Settings saved','تم حفظ الإعدادات'))
   }catch(err){saving=false;form.inert=false;save.disabled=false;notice.textContent=err.message}
  }
 };
 d.showModal();render5(true)
}
