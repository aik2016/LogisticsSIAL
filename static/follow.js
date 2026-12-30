'use strict';
(() => {
  EN.imports='Upload Center';
  AR.imports='مركز الرفع';
  const labels = {
    shipments: 'الشحنات|Shipments',
    heading: 'المتابعة اليومية|Daily follow-up',
    today: 'تسليم اليوم|Due today',
    overdue: 'متأخرة بلا إثبات|Overdue without proof',
    changed: 'مواعيد تغيرت|Changed appointments',
    risk: 'عجز محتمل|Shortages at risk',
    review: 'تحتاج مراجعة|Needs review',
    duplicate: 'مكرر|Duplicate',
    partial: 'شحنة جزئية|Partial shipment',
    new: 'شحنة جديدة|New shipment',
    rescheduled: 'أعيدت الجدولة|Rescheduled',
    scheduled: 'مجدولة|Scheduled',
    received: 'مستلمة|Received',
    partialReceipt: 'استلام جزئي للشحنة|Shipment partially received',
    partReceived: 'استلام جزئي للأمر|PO partially received',
    asn: 'رقم الإشعار|ASN ID',
    po: 'أمر الشراء|PO #',
    delivery: 'موعد تسليم الإشعار|ASN delivery',
    sku: 'رمز الصنف|Item code',
    qty: 'الكمية|Qty (pcs)',
    batch: 'الدفعة|Batch',
    invoice: 'مرجع الفاتورة|Invoice reference',
    expiry: 'الصلاحية|Expiry',
    line: 'البند|PO line',
    destination: 'الوجهة|Destination',
    warehouse: 'مستودع الصرف|Stock warehouse',
    supply: 'تاريخ التوريد بالفاتورة|Invoice supply date',
    due: 'استحقاق الأمر|PO due',
    remaining: 'المتبقي|Remaining',
    need: 'غير محجوز|Unbooked',
    lots: 'بنود الشحنة|Shipment lines',
    all: 'الكل|All',
    file: 'الأصل|Original',
    save: 'حفظ|Save',
    add: 'إضافة|Add',
    check: 'فحص المطابقة والمخزون|Check match and stock',
    confirm: 'تأكيد الحجز|Confirm booking',
    move: 'تأكيد تغيير الموعد|Confirm reschedule',
    saved: 'تم الحفظ|Saved',
    gr: 'إشعار استلام مطابق|Matched GR',
    manual: 'تأكيد يدوي موثق|Documented manual confirmation',
    proof: 'تأكيد الاستلام|Confirm receipt',
    note: 'المرجع والملاحظات|Reference and notes',
    actual: 'تاريخ الاستلام الفعلي|Actual receipt date',
    upload: 'رفع إشعارات الشحن معًا|Upload multiple ASN PDFs',
    empty: 'لا توجد نتائج|No results',
    wait: 'جارٍ التحميل…|Loading…',
    timeline: 'سجل الشحنات|Shipment timeline',
    stock: 'المخزون المتاح غير كافٍ|Insufficient free stock',
    balance: 'تجاوز الكمية المتبقية|Exceeds balance',
    dates: 'تحقق من التواريخ والمصدر|Check dates and source',
    conflict:
      'بيانات متعارضة أو شحنة مشابهة، تحقق من المصدر|Conflicting fields or similar shipment, check source',
    identical: 'نفس الملف أو نفس بيانات الشحنة والموعد|Same file or shipment and date',
    dateOnly: 'تطابقت الشحنة وتغير الموعد|Same shipment, date changed',
    history: 'موعد سابق أو شحنة مغلقة|Historical date or closed shipment',
    split: 'بنود أو كميات مستقلة ضمن الأمر|Distinct lines or quantities on this PO',
    unique: 'إشعار مستقل ومخزون مطابق|Distinct ASN and matching stock',
    pdf: 'ملف PDF حتى 16 ميغابايت|PDF up to 16 MB',
    verify: 'راجعت التعارض في الأصل|I checked the conflict against the original',
    origin: 'المنشأ|Origin',
    day: 'الوصول المتوقع|ETA',
    source: 'المصدر|Source',
    state: 'الحالة|Status',
    confirmed: 'مؤكد|Confirmed',
    estimated: 'تقديري|Estimated',
    awaiting: 'بانتظار التأكيد|Awaiting confirmation',
    covered: 'تغطية في الموعد|Covered on time',
    late: 'تغطية بعد الموعد|Covered late',
    short: 'عجز|Shortage',
    unassigned: 'حدد المستودع|Assign warehouse',
    now: 'متاح الآن للبند|Available to line',
    soon: 'وارد حتى الاستحقاق|Incoming by due date',
    gap: 'العجز عند الاستحقاق|Due date shortage',
    next: 'الوصول التالي|Next arrival',
    plan: 'تغطية بنود الشراء|PO line coverage',
    arrive: 'تسجيل استلام في دفعة قائمة|Record receipt into existing batch',
    location: 'ربط الدفعات والبنود بالمستودعات|Assign batches and lines to warehouses',
    destinationWH: 'مستودع الوصول|Destination warehouse',
  };
  const ar = () => lang === 'ar',
    t = (k) => (Object.hasOwn(labels, k) ? labels[k].split('|')[ar() ? 0 : 1] : k);
  const allowed = () =>
    user?.role !== 'warehouse' &&
    ['reports_view', 'pos_view', 'pos_edit', 'invoice_edit', 'inventory_view', 'inventory_edit'].some(can);
  const nav = () =>
    [
      ['shipments', 'truck', ['pos_view', 'pos_edit', 'invoice_edit', 'reports_view'].some(can)],

    ].filter((x) => x[2]);
  const b = (x) => '<bdi dir="auto">' + esc(x ?? '—') + '</bdi>';
  const tag = (k) =>
    '<span class="ftag ' +
    (['short', 'review', 'overdue', 'late', 'unassigned'].includes(k) ? 'fwarn' : '') +
    '">' +
    esc(t(k)) +
    '</span>';
  const input = (k, v = '', type = 'text', required = true, label = k) =>
    '<label>' +
    esc(t(label)) +
    '<input dir="auto" name="' +
    k +
    '" type="' +
    type +
    '" value="' +
    esc(v) +
    '" ' +
    (required ? 'required' : '') +
    (type === 'number' ? ' min="1" step="1"' : '') +
    '></label>';
  const selectF = (k, values, current) =>
    select(
      k,
      t(k),
      choices(
        values.map((x) => [x, t(x)]),
        current,
      ),
    );
  const btn = (k, action = '', kind = '') =>
    '<button class="' +
    kind +
    '" ' +
    (action ? 'type="button" onclick="' + action + '"' : '') +
    '>' +
    esc(t(k)) +
    '</button>';
  const box = (head, body) => '<details class="fbox"><summary>' + head + '</summary>' + body + '</details>';
  const grid = (keys, records) =>
    records.length
      ? '<div class="fgrid"><table><thead><tr>' +
        keys.map((k) => '<th>' + esc(t(k)) + '</th>').join('') +
        '</tr></thead><tbody>' +
        records.map((row) => '<tr>' + row.map((x) => '<td>' + x + '</td>').join('') + '</tr>').join('') +
        '</tbody></table></div>'
      : '<p>' + t('empty') + '</p>';
  const poLink = (x) =>
    '<button class="po-link" onclick="openPO(' + x.po_id + ')">' + b(x.po || x.number) + '</button>';
  const asnCols = ['asn', 'po', 'delivery', 'sku', 'qty', 'batch', 'invoice', 'expiry', 'line'];
  const lotRows = (s, detail = false) =>
    (s.lots.length ? s.lots : [{}]).map((x) =>
      [...asnCols, ...(detail ? ['due', 'remaining', 'need'] : [])].map((k) =>
        k === 'po' && s.po_id
          ? poLink(s)
          : k === 'qty' && x.qty
            ? b(Number(x.qty).toLocaleString('en-US'))
            : b((x[k] ?? s[k]) === '' ? '—' : (x[k] ?? s[k])),
      ),
    );
  let filter = 'all',
    queue = [];
  const priorReview = showUploadReview;
  showUploadReview = function () {
    const record = uploadCurrent;
    if(record?.kind==='payment'||record?.kind==='SADA')return specialReview(record);
    if (
      record?.kind === 'ASN' &&
      record.file?.name?.toLowerCase().endsWith('.pdf') &&
      record.state !== 'completed' &&
      can('invoice_edit')
    ) {
      filter = 'all';
      chosen='ASN';
      read({ files: [record.file] },false);
      return;
    }
    return priorReview();
  };
  const originalRender = render,
    originalLayout = shell,
    oldHome = studioHome;
  studioHome = () =>
    allowed()
      ? '<section class="follow" id="today-board"></section><details class="fbox"><summary>' +
        tr('control') +
        '</summary>' +
        oldHome() +
        '</details>'
      : oldHome();
  shell = function (...args) {
    originalLayout(...args);
    if (!allowed()) return;
    const side = document.querySelector('.side [data-nav="control"]');
    side?.insertAdjacentHTML(
      'afterend',
      nav().filter(([k])=>k!=="shipments"||!document.querySelector('.side [data-nav="imports"]'))
        .map(
          ([k, icon]) =>
            '<button data-nav="' +
            k +
            '" class="' +
            (view === k ? 'active' : '') +
            '" onclick="follow.go(\'' +
            k +
            '\')"><i data-lucide="' +
            icon +
            '"></i><span class="nav-label">' +
            (k==='shipments'?tr('imports'):t(k)) +
            '</span></button>',
        )
        .join(''),
    );
    if (view === 'control') {
      document.querySelector('.page-title h2').textContent = t('heading');
      document.querySelector('.page-title')?.insertAdjacentHTML('afterend','<div id="due7"></div>');
      load(document.querySelector('#due7'),d=>{
        const due=subset(d,'overdue').filter(x=>['booked','dispatched'].includes(x.status));
        return due.length?`<div class="card links6 due7"><strong>${say('What happened to these deliveries?','ما حالة هذه الشحنات؟')} · ${due.length}</strong><span>${b(due[0].asn)} · ${b(due[0].delivery)}</span><button class="primary" onclick="follow.go('shipments','overdue')">${say('Confirm delivery status','تحديث حالة التسليم')}</button></div>`:''
      });
      load(document.querySelector('#today-board'), board);
    }
    if (view === 'open' && selectedPO && nav().some((x) => x[0] === 'shipments')) {
      document
        .querySelector('#connected-po-journey')
        ?.insertAdjacentHTML('afterend', '<section id="ftimeline" class="follow"></section>');
      const id = selectedPO;
      load(document.querySelector('#ftimeline'), (d) => {
        const s = d.shipments.filter((x) => x.po_id === id);
        return s.length ? '<h3>' + t('timeline') + '</h3>' + s.map(shipment).join('') : '';
      });
    }
    window.lucide?.createIcons();
  };
  render = function () {
    if (!user || !nav().some((x) => x[0] === view)) return originalRender();
    shell('<div class="follow" id="follow-main"></div>', view==='shipments'?tr('imports'):t(view));
    const el = document.querySelector('#follow-main');
    load(el, shipments);
  };
  async function load(el, fn) {
    if (!el) return;
    el.textContent = t('wait');
    try {
      const d = await api('follow/overview');
      if (el.isConnected) {
        el.innerHTML = fn(d);
        window.lucide?.createIcons();
      }
    } catch (e) {
      el.textContent = t(e.message);
    }
  }
  const subset = (d, k) =>
    d.shipments.filter(
      (s) =>
        k === 'all' ||
        (k === 'partialReceipt'
          ? s.parts.length && s.state !== 'received'
          : k === 'changed'
            ? s.changed && s.state !== 'received'
            : s.state === k),
    );
  function board(d) {
    const labels=priorityLabels(),cards=[];
    if(nav().some(x=>x[0]==='shipments')){
      for(const [key,icon] of [['urgent','alarm-clock'],['today','calendar-days'],['reminders','calendar-range'],['partial','package-open']]){
        cards.push([labels[key],priorityCount(key),icon,"showPriority('"+key+"',true)"]);
      }
      cards.push([bilingual('Overdue ASNs','إشعارات شحن متأخرة'),subset(d,'overdue').length,'truck',"follow.go('shipments','overdue')"]);
      cards.push([t('changed'),subset(d,'changed').length,'calendar-sync',"follow.go('shipments','changed')"]);
    }
    return '<div class="fcards">'+cards.map(([label,count,icon,action])=>`<button onclick="${action}"><i data-lucide="${icon}"></i><strong>${count}</strong>${label}<span>→</span></button>`).join('')+'</div>';
  }
  function shipment(s) {
    const a = s.history[0] || {};
    return box(
      b(s.asn) +
        ' ' +
        poLink(s) +
        ' ' +
        b(s.delivery) +
        ' ' +
        tag(s.state) +
        (s.parts.length && s.state !== 'received'
          ? tag('partialReceipt')
          : s.partial
            ? tag('partReceived')
            : ''),
      (s.state !== 'received'
        ? '<p>' +
          tag(s.gr.length ? 'gr' : 'proof') +
          ' ' +
          s.gr
            .map((g) => '<a target="_blank" href="/api/documents/' + g.id + '/view">' + b(g.name) + '</a>')
            .join(' ') +
          '</p>'
        : '') +
        '<p>' +
        [
          t('destination'),
          b(a.destination),
          t('supply'),
          b(a.supply),
          t('actual'),
          b(s.received),
          b(s.note || ''),
        ].join(' · ') +
        '</p>' +
        grid([...asnCols, 'due', 'remaining', 'need'], lotRows(s, true)) +
        s.parts
          .map(
            (p) =>
              '<p>' +
              tag('received') +
              ' ' +
              b(p.received) +
              ' · ' +
              b(p.note) +
              ' · ' +
              p.lots.map((x) => b(x.sku + ' / ' + x.batch + ' × ' + x.qty)).join(' · ') +
              '</p>',
          )
          .join('') +
        s.history
          .map(
            (h) =>
              '<a target="_blank" href="/api/follow/file/' +
              h.id +
              '">' +
              b(h.delivery) +
              ' • ' +
              b(h.filename) +
              (h.status ? ' · NUPCO ' + b(h.status) : '') +
              '</a>',
          )
          .join(' ← ') +
        (can('invoice_edit') && s.state !== 'received'
          ? (s.state==='overdue'&&permitted('approve')?`<div class="links6 due7"><strong>${say('Delivered? Record proof below.','تم التسليم؟ سجّل الإثبات أدناه.')}</strong>
          <button onclick="follow.outcome(${s.id},'${s.delivery}',false)">${say('Delayed','تأجلت')}</button>
          ${s.status==='booked'?`<button onclick="follow.outcome(${s.id},'${s.delivery}',true)">${say('Cancel booking','إلغاء الحجز')}</button>`:say('Dispatched · verify returns before cancellation','تم الإرسال · تحقق من المرتجعات قبل الإلغاء')}</div>`:'')+box(
              t('proof'),
              '<form data-post="follow/receive/' +
                s.id +
                '">' +
                (s.history.length
                  ? '<input type="hidden" name="previous" value="' +
                    s.lots.reduce((a, x) => a + x.qty, 0) +
                    '">' +
                    s.lots
                      .map(
                        (x) =>
                          '<label>' +
                          t('received') +
                          ' ' +
                          b(x.sku + ' / ' + x.batch) +
                          '<input required type="number" name="take' +
                          x.id +
                          '" min="0" max="' +
                          x.qty +
                          '" value="' +
                          x.qty +
                          '"></label>',
                      )
                      .join('')
                  : '') +
                input('received', '', 'date', true, 'actual') +
                select('gr', t('gr'), choices([['', t('manual')], ...s.gr.map((x) => [x.id, x.name])])) +
                input('note', '', 'text', !s.gr.length) +
                btn('proof', '', 'primary') +
                '</form>',
            )
          : ''),
    );
  }
  const tabs = (keys, active, action) =>
    '<div class="fbar">' +
    keys.map((k) => btn(k, 'follow.' + action + "('" + k + "')", active === k ? 'primary' : '')).join('') +
    '</div>';
  function shipments(d) {
    const s = subset(d, filter);
    return (
      (report?.dispatched_by_month?.length?'<details class="card"><summary>'+say('Dispatches','الشحنات المرسلة')+'</summary>'+dispatchReport()+'</details>':'') +
      tabs(
        ['all', 'today', 'overdue', 'changed', 'scheduled', 'partialReceipt', 'received', 'review'],
        filter,
        'filter',
      ) +
      s.map(shipment).join('') +
      (!s.length ? t('empty') : '')
    );
  }
  const say = (en, arabic) => (ar() ? arabic : en);
  let busy = false,
    editing = -1,
    exceptions = false;
  const repeated = (s) =>
    queue.some(
      (other) =>
        other !== s && other.asn && other.asn === s.asn && !other.saved && other.result?.kind !== 'duplicate',
    );
  const move7=s=>s.result?.kind==='rescheduled'&&!s.saved&&!s.error&&!repeated(s);
  const ready = (s) => ['new', 'partial'].includes(s.result?.kind) && !s.saved && !s.error;
  const changed = (s) => ['rescheduled', 'revision'].includes(s.result?.kind);
  const action = (title, fn, style = '') =>
    '<button type="button" class="' +
    style +
    '" onclick="follow.' +
    fn +
    '" ' +
    (busy ? 'disabled' : '') +
    '>' +
    esc(title) +
    '</button>';
  const labelsMore = {
    grFull:'صدرت مستندات الاستلام لكامل كمية البند.|GRs created in full for the item line.',
    approvalMissing: 'تحقق من حالة الإشعار في نوبكو ثم ارفع نسخة صالحة|Check the status in NUPCO and upload an eligible ASN',
    statusConflict: 'يحتوي الملف على حالات متعارضة. ارفع نسخة واحدة من الإشعار.|This file has conflicting ASN statuses. Upload a single, current copy.',
    pendingDisabled: 'اعتماد الإشعارات المعلقة متوقف في الإعدادات. ارفع نسخة معتمدة أو راجع المسؤول.|Pending ASNs are disabled in Settings. Upload an approved copy or contact the administrator.',
    stock: 'راجع الكمية المتاحة في الدفعة أو صحح كمية الإشعار|Check available stock for this batch or correct the ASN quantity',
    balance: 'الكمية أكبر من المتبقي. تحقق من الحجوزات السابقة.|Quantity exceeds the remaining PO balance. Check existing bookings.',
    invoice: 'تحقق من مرجع الفاتورة والأمر المرتبط به|Check the invoice reference and its linked PO',
    revision: 'تعديل الشحنة|Shipment revision',
    manufactured: 'الإنتاج|Mfg date',
    warehouse: 'تحقق من مستودع الدفعة|Check batch warehouse',
    expiry: 'تحقق من الصلاحية|Check expiry',
    line: 'تحقق من بند الأمر|Check PO line',
    batch: 'تحقق من الدفعة|Check batch',
    conflict: 'تعارض يحتاج مراجعة|Conflicting shipment data',
  };
  const reason = (k) => k==='anniversary'
    ? say('Expiry must be '+policy().shelfYears+' years after manufacture minus one day',
          'الصلاحية تساوي تاريخ الإنتاج مضافًا إليه '+policy().shelfYears+' سنوات ناقص يوم')
    : labelsMore[k]?.split('|')[ar() ? 0 : 1] || t(k);
  const lotText = (lots) =>
    lots
      .map((x) => [x.sku, x.batch, x.qty, x.manufactured, x.expiry].filter(Boolean).map(b).join(' · '))
      .join('<br>');
  function editor(s, i) {
    return (
      '<form data-review="' +
      i +
      '" class="asn-edit"><div class="ffields">' +
      ['asn', 'po', 'invoice', 'destination', 'delivery', 'supply']
        .map((k) => input(k, s[k], ['delivery', 'supply'].includes(k) ? 'date' : 'text', false))
        .join('') +
      '</div>' +
      s.lots
        .map(
          (x, j) =>
            '<div class="ffields" data-lot>' +
            ['line', 'sku', 'qty', 'batch', 'manufactured', 'expiry']
              .map((k) =>
                input(
                  k,
                  x[k],
                  k === 'qty' ? 'number' : ['expiry', 'manufactured'].includes(k) ? 'date' : 'text',
                  false,
                  k === 'manufactured' ? reason(k) : k,
                ),
              )
              .join('') +
            action(say('Remove line', 'حذف البند'), 'lot(' + i + ',' + j + ')', 'remove') +
            '</div>',
        )
        .join('') +
      action(say('+ Item', '+ صنف'), 'lot(' + i + ')') +
      (s.conflicts?.length
        ? '<label><input type="checkbox" name="verified" ' +
          (s.verified ? 'checked' : '') +
          '>' +
          t('verify') +
          '</label>'
        : '') +
      '<button class="primary">' +
      t('check') +
      '</button></form>'
    );
  }
  function card(s, i) {
    if (!s.id) return '<article>' + b(s.name) + ' · ' + b(t(s.error)) + '</article>';
    const r = s.result || {},
      issues = r.issues || [],
      ok = ready(s),
      change = changed(s),
      duplicate = r.kind === 'duplicate';
    const style = s.saved ? 'done' : ok ? 'ready' : change ? 'changed' : duplicate ? 'duplicate' : 'blocked';
    const canApprove = permitted('approve');
    const canCorrect = can('inventory_edit') && permitted('edit') && (!policy().ownerDateFix || isOwner());
    const canEdit = permitted('edit');
    const editingHere = editing === i;
    const title = s.saved
      ? say('Approved', 'تم الاعتماد')
      : ok
        ? say('Ready', 'جاهز')
        : reason(r.kind || 'review');
    const rows = s.lots
      .map((x, j) => {
        if (!Object.values(x).some(Boolean)) return '';
        const stock = r.checks?.[j] || {};
        const date = (k) =>
          b(x[k] || '—') +
          (stock[k] && stock[k] !== x[k]
            ? '<small class="dispute">' + t('inventoryLabel') + ' ' + b(stock[k]) + '</small>'
            : '');
        return (
          '<div class="asn-line">' +
          [
            b(x.sku) + '<small>' + t('line') + ' ' + b(x.line) + '</small>',
            b(x.qty ? Number(x.qty).toLocaleString('en-US') : '—'),
            b(x.batch),
            date('manufactured'),
            date('expiry'),
          ]
            .map(
              (val, n) =>
                '<div><small>' +
                [t('sku'), t('qty'), t('batch'), reason('manufactured'), t('expiry')][n] +
                '</small>' +
                val +
                '</div>',
            )
            .join('') +
          (stock.bad_asn ? '<div class="asn-swap">'+say('Correct the ASN dates. ','صحح تواريخ الإشعار. ')+esc(reason('anniversary'))+'</div>' :
          stock.date_conflict ? '<div class="asn-swap">'+say('Both date pairs are valid but differ. Verify the batch label.','التاريخان صحيحان ومختلفان. راجع ملصق الدفعة.')+'</div>' :
          stock.fix_stock
            ? '<div class="asn-swap">' +
              say(
                'The ASN dates are valid. Update this batch in inventory? ',
                'تواريخ الإشعار صحيحة. صحح تواريخ المخزون. ',
              ) +
              (canCorrect
                ? action(say('Fix stock dates', 'تصحيح تواريخ المخزون'), 'correct(' + i + ',' + j + ')')
                : say(' Ask the administrator to verify.', ' اطلب من المسؤول التحقق.')) +
              '</div>'
            : '') +
          '</div>'
        );
      })
      .join('');
    const detail = r.mismatch?say('Check against original booking · ','قارن بالحجز الأصلي · ')+r.mismatch.map(k=>({po:'PO',invoice:t('invoice'),destination:t('destination'),booking:say('Missing or multiple booking records','الحجز مفقود أو مكرر')})[k]).join(' / '):r.linked?say('Compare with existing ASN ','قارن بإشعار الشحن الحالي ')+b(r.linked):r.kind==='rescheduled'?b(r.previous)+' → '+b(s.delivery)+say(' · No extra stock needed',' · لا حاجة لمخزون إضافي'):!canApprove && (ok || change)
      ? say('Ask a user with ASN approval access to book this file.', 'اطلب من مسؤول مخوّل اعتماد هذا الإشعار.')
      : ok && repeated(s)
        ? say(
            'Multiple files for this ASN. Approve the correct file individually.',
            'عدة ملفات لنفس الإشعار. اعتمد الملف الصحيح منفردًا.',
          )
        : (ok || change) && r.pending
          ? say('Approve in Sial to reserve stock. NUPCO status stays unchanged.', 'اعتمد في سيال لحجز المخزون. تبقى حالة نوبكو كما هي.')
          : issues.map(reason).map(esc).join(' · ') || say('Recheck to validate changes.', 'أعد الفحص للتحقق من التعديلات.');
    const actions = [];
    if(!editingHere&&r.adjustment&&isOwner())actions.push(action(say('Resolve shortage','معالجة النقص'),'resolve('+i+')','primary'));
    if(!originals.has(s)&&/^(?:ASN[ _-]+)?GR[ _-]*ACK/i.test(s.name||''))actions.push(action(say('Review as GR','مراجعة كاستلام'),'asReceipt('+i+')','secondary'));
    if (!s.saved && !duplicate) {
      if (canEdit) {
        const editLabel = r.checks?.some(x=>x.bad_asn) ? say('Correct ASN','تصحيح الإشعار') : say('Edit','تعديل');
        actions.push(action(editingHere ? say('Close','إغلاق') : editLabel, 'edit('+i+')', 'secondary'));
      }
      if (!editingHere) {
        if (!(ok || change)) actions.push(action(say('Recheck','إعادة الفحص'),'recheck('+i+')','secondary'));
        if (permitted('reject')) actions.push(action(say('Reject','رفض'),'reject('+i+')','danger'));
        if (canApprove) actions.push(ok || change
          ? action(say('Approve','اعتماد'),'approve('+i+')','primary')
          : '<button type="button" aria-describedby="why-asn-'+i+'" disabled>'+say('Approve','اعتماد')+'</button>');
      }
    }
    return (
      '<article class="asn-row ' +
      style +
      '"><header><div><a href="/api/follow/file/' +
      s.id +
      '" target="_blank" rel="noopener">ASN ' +
      b(s.asn || s.name) +
      ' ↗</a> <span class="asn-chip">' +
      title +
      '</span></div><div class="asn-route"><span><small>' +
      t('destination') +
      '</small>' +
      b(s.destination) +
      '</span><span><small>' +
      t('delivery') +
      '</small>' +
      b(s.delivery) +
      '</span>' +
      '</div></header>' +
      '<div class="asn-meta">PO ' +
      b(s.po) +
      ' · ' +
      t('invoice') +
      ' ' +
      b(s.invoice) +
      (s.status ? ' · NUPCO ' + b(s.status) : '') +
      '</div>' +
      (!editingHere&&r.kind==='rescheduled'?'<details><summary>'+say('Reserved items','الأصناف المحجوزة')+' · '+fmt(s.lots.reduce((a,x)=>a+Number(x.qty),0))+'</summary>':'')+
      (s.lots.length>1&&!editingHere?'<details class="lots6"><summary>'+say('Item lines','بنود الأصناف')+' · '+s.lots.length+'　'+fmt(s.lots.reduce((n,x)=>n+Number(x.qty||0),0))+' '+say('pcs','قطعة')+'</summary>'+rows+'</details>':rows) +
      (change
        ? '<div class="asn-old">' +
          say('Current booking', 'الحجز الحالي') +
          ' · ' +
          b(r.previous) +
          '<br>' +
          lotText(r.before) +
          '</div>'
        : '') +
      (!editingHere&&r.kind==='rescheduled'?'</details>':'')+
      '<footer><div id="why-asn-'+i+'">' +
      (s.saved ? tag('saved') : s.error ? b(t(s.error)) : editingHere ? say('Check the edited ASN before approval.', 'افحص التعديلات قبل الاعتماد.') : detail) +
      (s.conflicts?.length && !s.verified ? ' · ' + b(s.conflicts.join(', ')) : '') +
      '</div>' +
      (actions.length ? '<div class="asn-actions">'+actions.join('')+'</div>' : '') +
      '</footer>' +
      (canEdit && editingHere ? editor(s, i) : '') +
      '</article>'
    );
  }
  labels.inventoryLabel = 'المخزون|Stock';
  let bookingMode, progress='', query='', cursor=0, failedFiles=[];
  const automatic = () => permitted('approve') && (bookingMode ?? policy().autoReserve);
  let bucket=0;
  function category(s){
    if(s.error)return 4;
    if(s.duplicate||completedDoc(s)||s.result?.kind==='duplicate')return 3;
    return move7(s)?5:ready(s)?1:2
  }
  function controls(){
    const counts=[say('Uploaded','المرفوع'),say('Ready','جاهز'),say('Needs review','للمراجعة'),say('Duplicates','مكرر'),say('Failed','تعذر التنفيذ'),say('Rescheduled','أعيدت الجدولة')].map((title,i)=>[title,queue.filter(s=>!i||!s.saved&&category(s)===i).length]);
    return '<div class="dc-panel"><div class="dc-tools">'+
      (permitted('approve') ? action(say('Review first','مراجعة أولاً'),'mode(false)',!automatic()?'primary':'secondary')+
      action(say('Auto-book verified ASNs','حجز المعتمد تلقائيًا'),'mode(true)',automatic()?'primary':'secondary') : '')+
      '<form data-inbox><input type="search" name="q" aria-label="ASN / PO" placeholder="'+say('ASN, PO or file','الإشعار أو الأمر أو الملف')+'" value="'+esc(query)+'">'+
      '<button '+(busy?'disabled':'')+'>'+say('ASN history','سجل إشعارات الشحن')+'</button></form></div>'+
      (progress?'<strong role="status">'+esc(progress)+'</strong>':'')+
      (queue.length?'<div class="dc-stats">'+counts.map(([title,n],i)=>'<button type="button" onclick="follow.bucket('+i+')"><strong>'+n+'</strong>'+title+'</button>').join('')+'</div>':'')+
      (cursor?action(say('Older records','سجلات أقدم'),'history(true)'):'')+
      (failedFiles.length?action(say('Retry failed uploads','إعادة رفع الملفات المتعثرة'),'retry()'):'')+'</div>';
  }
  async function historyPage(older=false){
    if(busy)return;
    originals.clear();busy=true;editing=-1;exceptions=false;bucket=0;progress=t('wait');draw();
    const session=user;
    try{
      const res=await api('follow/inbox?before='+(older?cursor:0)+'&q='+encodeURIComponent(query));
      if(session!==user)return;
      queue=res.records.filter(s=>!s.saved);failedFiles=[];
      cursor=res.more?res.records.at(-1).id:0;
      const target=queue;
      for(const row of target){
        if(target!==queue)return;
        if(!row.saved)await checkRow(row);
      }
      progress=say('History · ','السجل · ')+target.length;
    }catch(e){progress=e.message}finally{busy=false;draw()}
  }
  document.addEventListener('submit',e=>{
    if(!e.target.matches('[data-inbox]'))return;
    e.preventDefault();if(busy)return;
    query=e.target.elements.q.value.trim();historyPage();
  });
  const completedDoc = row => row.doc?.state==='completed' && !row.doc.gr?.attached_only;
  function review() {
    const valid = queue.filter((x) => ready(x) && !repeated(x)).length;
    const pending = queue.filter((x) => !x.duplicate && !completedDoc(x) && !x.saved && !move7(x) && !ready(x) && x.result?.kind !== 'duplicate').length;
    return (
      '<div class="asn-banner"><div><small>SIAL &nbsp; / &nbsp; '+say('DOCUMENTS','المستندات')+'</small><h3>'+
      say('Upload documents','رفع المستندات')+'</h3>'+
      say('PDF, images, Excel or email (.eml)','اسحب ملفات PDF أو الصور أو Excel هنا. حدد النوع أو دع سيال تتعرّف على كل ملف.')+
      '</div><label>'+say('Choose files','اختيار الملفات')+
      '<input type="file" multiple accept="'+(chosen==='payment'?'.xlsx':'.pdf,.jpg,.jpeg,.png,.xlsx,.eml')+'"  onchange="follow.read(this)" '+(busy?'disabled':'')+'></label></div>'+
      '<div class="dc-choice"><label>'+say('Document type','نوع المستند')+picker(chosen)+'</label><span>'+
      (automatic()?say('Only verified, approved ASNs book automatically. Pending ASNs require your approval.','يُحجز فقط الإشعار المعتمد المطابق تلقائيًا. الإشعار المعلق يتطلب موافقتك.'):say('Review each file before booking.','راجع كل ملف قبل الحجز.'))+'</span></div>'+
      (queue.length===1&&queue[0].type==='odoo'?'':can('invoice_edit')?controls():esc(progress))+
      (queue.length===1&&queue[0].type==='odoo'?fileCard(queue[0],0):queue.length
        ? '<div class="asn-tools">' +
          action(t('all') + ' · ' + queue.filter(x=>!x.saved).length, 'only(false)', !exceptions ? 'selected' : '') +
          action(t('review') + ' · ' + pending, 'only(true)', exceptions ? 'selected' : '') +
          (queue.some(x=>x.asn&&x.lots?.length)&&permitted('export')?action(say('Preview upload schedule','معاينة جدول الرفع'),'preview7()','secondary'):'')+
          (queue.some(move7)&&permitted('approve')?action(say('Approve all date changes','اعتماد تغييرات الموعد')+' · '+queue.filter(move7).length,'approve(-2)','primary'):'')+
          (valid && permitted('approve')
            ? action(say('Approve all ready', 'اعتماد كل الجاهز') + ' · ' + valid, 'approve(-1)', 'primary')
            : '') +
          '</div>' +
          queue
            .map((s, i) =>
              s.saved || bucket&&category(s)!==bucket || exceptions && (s.duplicate || completedDoc(s) || s.saved || move7(s) || ready(s) || s.result?.kind === 'duplicate') ? '' : fileCard(s, i),
            )
            .join('')
        : '')
    );
  }
  const draw = () => {
    const el = document.querySelector('#fq');
    if(el){
      el.innerHTML=review();
      desk6.decorate(el,chosen,queue,busy);
      const banner=el.querySelector('.asn-banner');
      banner.ondragover=e=>e.preventDefault();
      banner.ondrop=e=>{e.preventDefault();read(e.dataTransfer)};
    }
  };
  let chosen='', originals=new Map();
  const books=['odoo','nup','inventory','due_region','masterlist','payment','sial_formatted'];
  function types(){
    return {
      '':say('Auto-detect • Mixed files','تحديد تلقائي • ملفات متنوعة'),
      ...(user.is_admin?{nup:say('NUPCO report','تقرير نوبكو'),...(isOwner()?{mail:say('Titan message','رسالة بريد')}:{})}:{}),
      PO:say('New purchase order','أمر شراء جديد'),
      ...(user.is_admin?{revision:say('Revised purchase order','أمر شراء معدّل')}:{}),
      ...(can('invoice_edit')?{ASN:say('ASN • New, approved or revised','إشعار شحن • جديد أو معتمد أو معدّل')}:{}),
      ...(can('issue_edit')?{SADA:say('SADA ticket','تذكرة صدى')}:{}),
      GR:say('Goods receipt · GR','إشعار استلام GR'),
      MRR:say('Material receiving report · MRR','تقرير استلام المواد MRR'),
      RCV:say('Receiving record · RCV','محضر استلام RCV'),
      'Delivery Note':say('Delivery note / Partial invoice','إذن تسليم / فاتورة جزئية'),
      Invoice:say('SIAL invoice','فاتورة سيال'),
      'Full invoice':say('Full invoice + ASN','فاتورة كاملة مع إشعار الشحن'),
      'Odoo Invoice':say('Odoo invoice','فاتورة أودو'),
      'Rejection Form':say('Rejection form','نموذج رفض'),
      odoo:say('Odoo stock','مخزون أودو'),inventory:say('Inventory report','تقرير المخزون'),due_region:say('Due and Region','الاستحقاق والمنطقة'),
      masterlist:say('PO masterlist','سجل أوامر الشراء'),payment:say('Payments · Excel','المدفوعات · إكسل'),
      sial_formatted:say('SIAL report','تقرير سيال'),Other:say('Other document','مستند آخر')
    };
  }
  function picker(value,index,book){
    return '<select aria-label="'+say('Document type','نوع المستند')+'" '+(busy?'disabled ':'')+
      (index===undefined?'id="dc-kind" onchange="follow.choose(this.value)"':'onchange="follow.changeType('+index+',this.value)"')+'>'+
      Object.entries(types()).filter(([k])=>index===undefined||!k||books.includes(k)===book)
      .map(([k,v])=>'<option value="'+k+'" '+(k===value?'selected':'')+'>'+v+'</option>').join('')+'</select>';
  }
  function fileCard(s,i){
    if(s.type==='odoo')return '<article class="dc-file"><bdi>'+esc(s.doc.filename)+'</bdi><strong>'+say('Odoo stock','مخزون أودو')+'</strong>'+action(say('Compare','مقارنة'),'openDoc('+i+')','primary')+'</article>';
    if(s.ref&&!s.duplicate)return '<article class="dc-file"><bdi>'+esc(s.name)+'</bdi><button class="primary" onclick="'+(s.mail?'hub.mail':'hub.open')+'('+s.ref+')">'+say('Compare','مقارنة')+'</button></article>';
    if(s.error&&!s.id&&!s.doc)return '<article class="dc-file">'+esc(s.name)+' · '+esc(s.error)+'</article>';
    if(s.duplicate)return `<article class="dc-file duplicate">${esc(s.name)} · ${say('Duplicate','مكرر')} ${s.duplicatePO?orderLink(s.duplicatePO):''}</article>`;
    const file=originals.get(s);
    const head=file&&!s.saved?'<div class="dc-file"><bdi>'+esc(file.name)+'</bdi>'+picker(s.doc?s.type:'ASN',i,!!s.doc?.workbook)+'</div>':'';
    const excluded=s.result?.excluded||[];
    if(excluded.length) return '<div class="queue-entry">'+head+card(s,i)+'<div class="op-actions">'+esc(excluded.map(n=>s.lots[n].line+' '+s.lots[n].sku).join(', '))+(permitted('edit')&&excluded.length<s.lots.length?action(say('Exclude received','استبعاد المستلم'),'exclude('+i+')','secondary'):'')+'</div></div>';
    if(!s.doc)return head?'<div class="queue-entry">'+head+card(s,i)+'</div>':card(s,i);
    const state=completedDoc(s)?say('Already processed','سبق التعامل معه'):
      !s.type?say('Choose the document type','حدد نوع المستند'):say('Review required','تحتاج مراجعة');
    return '<article class="asn-row doc-entry-row">'+head+'<footer><span>'+state+'</span>'+
      (s.type?action(say('Open review','فتح المراجعة'),'openDoc('+i+')','primary'):'')+'</footer></article>';
  }
  function openDoc(i){
    const row=queue[i],file=originals.get(row);
    if(!file||!row.doc)return;
    const host=document.querySelector('#upload-review');
    if(row.type==='revision'&&user.is_admin){
      uploadCurrent=null;
      host.innerHTML='<section class="card"><div id="amendment-result"></div></section>';
      amendmentResults=[];
      const target=host.querySelector('#amendment-result'),fd=new FormData();
      fd.set('file',file);target.textContent=t('wait');target.scrollIntoView();
      api('po-amendments/preview','POST',fd).then(result=>{
        if(!target.isConnected)return;
        amendmentResults=[{index:0,file,result,reviewId:row.doc.id}];
        target.innerHTML=renderAmendmentCard(amendmentResults[0]);
      }).catch(e=>target.textContent=e.message);
      return;
    }
    uploadCurrent={...row.doc,file,kind:row.type};
    showUploadReview();
    host.scrollIntoView({block:'start'});
  }
  async function classify(file,kind){
    const fd=new FormData();fd.append('file',file);
    if(user.is_admin&&(kind==='nup'||kind==='mail'||!kind&&/\.xlsx$/i.test(file.name))){
      const ref=await api('reference?force='+(['nup','mail'].includes(kind)),'POST',fd);
      if(ref.id)return [{mail:ref.kind==='Mail',ref:ref.id,duplicate:ref.duplicate,name:file.name,type:ref.kind}];
    }
    if(kind==='payment'&&!/\.xlsx$/i.test(file.name))throw Error(say('Choose an Excel file (.xlsx)','اختر ملف إكسل'));
    const pdf=/\.pdf$/i.test(file.name);
    let response=kind==='ASN'&&pdf&&can('invoice_edit')&&!/^(?:ASN[ _-]+)?GR[ _-]*ACK/i.test(file.name)
      ?{shipment:await api('follow/read','POST',fd)}
      :await api('uploads/preview'+(!kind&&can('invoice_edit')?'?route=true':'?dedup=true'),'POST',fd);
    if(response.shipment?.receipt)response=await api('uploads/preview?dedup=true','POST',fd);
    if(response.duplicate||response.state==='completed')return [{duplicatePO:response.po_id,duplicate:true,name:file.name}];
    if(response.shipment){
      const {others,...first}=response.shipment;
      const records=[first,...others];
      for(const row of records){row.name=file.name;await checkRow(row)}
      return records;
    }
    const type=response.kind==='odoo'?'odoo':response.kind==='GR'&&kind==='ASN'?'GR':(response.kind==='PO'&&user.is_admin&&/following\s+changes\s+are\s+done\s+in\s+po/i.test(response.text)?'revision':kind||response.kind);
    return [{doc:response,type:Object.hasOwn(types(),type)&&(books.includes(type)===response.workbook)?type:''}];
  }
  async function changeType(i,kind){
    if(busy)return;
    const target=queue,file=originals.get(queue[i]);
    if(!file||target.some(row=>originals.get(row)===file&&row.saved))return draw();
    busy=true;editing=-1;
    document.querySelector('#upload-review')?.replaceChildren();
    uploadCurrent=null;
    draw();
    try{
      const rows=await classify(file,kind);
      if(queue!==target)return;
      const first=target.findIndex(row=>originals.get(row)===file);
      queue=target.filter(row=>originals.get(row)!==file);
      rows.forEach(row=>originals.set(row,file));queue.splice(first,0,...rows);
    }catch(e){toast(e.message)}finally{busy=false;draw()}
  }
  const baseImports=importsView;
  importsView=function(){
    baseImports();
    if(uploadCurrent)showUploadReview();
    if(uploadSuggestedKind){chosen=uploadSuggestedKind;uploadSuggestedKind=null}
    draw();
  };
  function sync(form) {
    const s = queue[form.dataset.review];
    for (const el of form.querySelectorAll('.ffields:first-child input')) s[el.name] = el.value.trim();
    s.lots = [...form.querySelectorAll('[data-lot]')].map((div) =>
      Object.fromEntries([...div.querySelectorAll('input')].map((el) => [el.name, el.value.trim()])),
    );
    s.verified = !!form.elements.verified?.checked;
    return s;
  }
  document.addEventListener('input', (e) => {
    const form = e.target.closest('form[data-review]');
    if (!form) return;
    const s = sync(form);
    delete s.result;
    form.closest('article').querySelector('footer .primary')?.remove();
    document.querySelector('.asn-tools .primary')?.remove();
  });
  async function checkRow(s, approve = false) {
    delete s.error;
    const old = s.result;
    try {
      const r = await api('follow/check/' + s.id + (approve ? '?confirm=' + (approve==='auto'?'automatic':approve==='adjust'?'adjust':old.kind) : ''), 'POST', {
        ...s,
        adjustment: approve==='adjust'?old.adjustment:undefined,
        previous: old?.previous,
        version: old?.version,
      });
      if (r.saved) s.saved = r.saved;
      else {
        s.result = r;
        if (r.conflicts) s.conflicts = r.conflicts;
      }
    } catch (e) {
      if (approve) await checkRow(s);
      s.error = e.message;
    }
  }
  async function approve(index) {
    if (busy || !permitted('approve')) return;
    const list = index===-2?queue.filter(move7):index < 0 ? queue.filter((x) => ready(x) && !repeated(x)) : [queue[index]];
    if (
      !list.length ||
      !confirm(list.every(x=>x.result?.kind==='rescheduled')?list.length+say(' date changes · no stock movement. Continue?',' تغيير موعد دون تغيير المخزون. متابعة؟'):list.some(changed)?say('Replace the existing reservation with the reviewed quantities?','استبدال الحجز بالكميات المراجعة؟'):say('Approve and reserve stock for ', 'اعتماد وحجز المخزون لعدد ') + list.length + ' ASN?')
    )
      return;
    busy = true;
    editing = -1;
    draw();
    try {
      for (const s of list) await checkRow(s, true);
      for (const s of queue) if (s.id && !s.saved && !s.error) await checkRow(s);
      scheduleRows = null;
      const y=scrollY;
      await refresh();
      if(view==='imports'){scrollTo(0,y);const done=list.filter(s=>s.saved);if(done.length)desk6.receipt(done.map(s=>s.po))}
    } finally {
      busy = false;
      draw();
    }
  }
  async function recheck(i) {
    if (busy) return;
    const s = queue[i];
    s.lots = s.lots.filter((x) => Object.values(x).some(Boolean));
    if (!s.lots.length) s.lots.push({});
    busy = true;
    editing = -1;
    draw();
    await checkRow(s);
    busy = false;
    draw();
  }
  async function read(el, allowAuto=true) {
    if (busy) return;
    const files = [...el.files];
    if (!files.length) return;
    busy = true;
    editing = -1;
    exceptions = false;
    queue = [];
    draw();
    originals=new Map();
    const target=queue, waiting=files.slice(),kind=chosen;
    uploadCurrent=null;
    document.querySelector('#upload-review')?.replaceChildren();
    failedFiles=[];query='';cursor=0;
    let done=0;
    const cursorId=await api('uploads/runs/start').catch(()=>null);
    const worker=async()=>{
      while(waiting.length && target===queue){
        const file=waiting.shift();
        try{
          const records=await classify(file,kind);
          if(target!==queue)return;
          for(const row of records){originals.set(row,file);target.push(row)}
        }catch(e){
          if(target!==queue)return;
          failedFiles.push(file);target.push({name:file.name,error:e.message});
        }
        bucket=0;progress=say('Read ','تمت القراءة ')+(++done)+' / '+files.length;
        draw();
      }
    };
    try{
      await Promise.all(Array.from({length:Math.min(files.length,3)},worker));
      if(target!==queue)return;
      try{await hub.log(files,target,originals,cursorId,reason)}catch(e){toast(e.message)}
      if(allowAuto&&automatic()){
        for(const row of target){
          if(target!==queue)return;
          if(ready(row)&&row.result.automatic&&!repeated(row)){
            await checkRow(row,'auto');
            draw();
          }
        }
        if(target.some(x=>x.saved)){scheduleRows=null;await refresh()}
      }
    } finally {
      busy = false;
      draw();
      loadUploadHistory();
      if(target===queue&&target.length===1&&target[0].type==='odoo'&&document.querySelector('#upload-review'))openDoc(0);
    }
  }
  document.addEventListener('submit', async (e) => {
    const f = e.target;
    if (!f.matches('form[data-post],form[data-review]')) return;
    e.preventDefault();
    if (f.dataset.busy) return;
    f.dataset.busy = '1';
    try {
      if (f.hasAttribute('data-review')) {
        sync(f);
        await recheck(+f.dataset.review);
        return;
      }
      const fd = new FormData(f),
        path = f.dataset.post;
      const v = Object.fromEntries(fd);
      if (f.dataset.id) v.id = +f.dataset.id;
      if (f.dataset.kind) v.kind = f.dataset.kind;
      if (path.startsWith('follow/receive/') && v.previous)
        v.amounts = Object.fromEntries(
          Object.entries(v)
            .filter(([k]) => k.startsWith('take'))
            .map(([k, x]) => [k.slice(4), +x]),
        );
      await api(path, 'POST', v);
      toast(t('saved'));
      scheduleRows = null;
      await refresh();
    } catch (err) {
      toast(t(err.message));
    } finally {
      delete f.dataset.busy;
    }
  });
  window.follow = {
    go(k, x = 'all') {
      filter = x;
      go(k);
    },
    filter(x) {
      filter = x;
      render();
    },
    preview7(){
      const d=workspaceDialog(say('Uploaded ASNs · unverified preview','الإشعارات المرفوعة · معاينة غير مؤكدة'),'<section></section>');
      const unique=new Map();
      for(const s of queue)if(s.asn&&s.lots?.length&&!s.duplicate&&s.result?.kind!=='duplicate')unique.set(s.asn,s);
      desk6.exports(d.querySelector('section'),[...unique.values()].flatMap(s=>s.lots.map(x=>({ASN:s.asn,Event:s.result?.kind,PO:s.po,Delivery:s.delivery,Destination:s.destination,SKU:x.sku,Line:x.line,Quantity:x.qty,Batch:x.batch,Mfg:x.manufactured,Expiry:x.expiry}))),'Preview-'+data.today)
    },
    outcome(id,previous,cancel){
      const d=workspaceDialog(cancel?say('Cancel this booking?','إلغاء الحجز؟'):say('Delay shipment','تأجيل الشحنة'),`<form>${cancel?say('This releases the reservation. The PO stays open.','سيُحرر الحجز ويبقى الأمر مفتوحاً'):`<label>${say('New delivery date','موعد التسليم الجديد')}<input required type="date" min="${data.today}" name="delivery"></label>`}<label>${say('Reason','السبب')}<input name="reason" required maxlength="300"></label><button class="primary">${say('Confirm','تأكيد')}</button></form>`);
      d.querySelector('form').onsubmit=async e=>{
        e.preventDefault();
        try{await api('follow/outcome/'+id,'POST',{...Object.fromEntries(new FormData(e.target)),previous,decision:cancel?'cancel':'delay',confirmed:true});d.close();scheduleRows=null;await refresh()}catch(err){alert(err.message)}
      }
    },
    read,
    history:historyPage,
    activeIds:()=>queue.map(x=>x.doc?.id),
    currentFilter:()=>filter,restoreFilter:x=>filter=x,
    choose(value){if(busy)return;chosen=value;draw();const f=document.querySelector('#fq input[type=file]');if(f)f.accept=value==='payment'?'.xlsx':'.pdf,.jpg,.jpeg,.png,.xlsx,.eml'},
    changeType,openDoc,
    completeUpload(id){
      for(let i=queue.length-1;i>=0;i--){
        if(queue[i].doc?.id!==id)continue;
        originals.delete(queue[i]);
        queue.splice(i,1);
        if(editing===i)editing=-1;
        else if(editing>i)editing--;
      }
      if(!queue.length)progress='';
      scheduleRows=null;
      draw();
    },
    mode(value){if(!busy){bookingMode=value;draw()}},
    retry(){read({files:failedFiles})},
    inbox() {
      chosen='';
      go('imports');
    },
    bucket(i){bucket=i;exceptions=false;draw()},
    only(x) {
      bucket=0;
      exceptions = x;
      draw();
    },
    edit(i) {
      editing = editing === i ? -1 : i;
      draw();
    },
    async exclude(i){
      const s=queue[i];
      if(!confirm(say('Exclude fully received lines and recheck remaining items?','استبعاد البنود المستلمة بالكامل وإعادة فحص الباقي؟')))return;
      s.lots=s.lots.filter((x,n)=>!s.result.excluded.includes(n));await checkRow(s);draw()
    },
    approve,
    async asReceipt(i){
      if(busy)return;
      const s=queue[i];
      try{
        const res=await fetch('/api/follow/file/'+s.id);
        if(!res.ok)throw Error(s.name);
        const file=new File([await res.blob()],s.name,{type:'application/pdf'});
        originals.set(s,file);await changeType(i,'GR')
      }catch(e){toast(e.message)}
    },
    resolve(i){
      const s=queue[i],plan=s.result.adjustment;
      if(!isOwner()||busy||!plan)return;
      desk6.resolve(s,plan,async()=>{
        if(busy||queue[i]!==s||plan!==s.result.adjustment)return;
        busy=true;
        try{
          await checkRow(s,'adjust');
          if(s.saved){
            for(const other of queue)if(other.id&&!other.saved&&!other.error)await checkRow(other);
            await refresh();desk6.receipt([s.po])
          }else toast(s.error||say('Recheck the ASN','أعد الفحص'))
        }finally{busy=false;draw()}
      })
    },
    recheck,
    async reject(i){
      if(busy||!confirm(say('Reject this entire ASN in Sial? No stock will be reserved.','رفض الإشعار بالكامل في سيال دون حجز المخزون؟')))return;
      busy=true;
      const row=queue[i];
      try{
        await api('follow/reject/'+row.id,'POST',{});
        originals.delete(row);queue.splice(i,1);editing=-1;
      }catch(e){toast(e.message)}finally{busy=false;draw()}
    },
    async correct(i, j) {
      if (busy) return;
      const row = queue[i],
        lot = row.lots[j],
        stock = row.result.checks[j];
      const before = [stock.manufactured, stock.expiry],
        after = [lot.manufactured, lot.expiry];
      if (
        !confirm(
          say('Update inventory dates for batch ', 'تعديل تواريخ الدفعة في المخزون ') +
            lot.batch +
            '\n' +
            reason('manufactured') + ' ' + (before[0]||'—') + ' → ' + after[0] + '\n' +
            t('expiry') +
            ' ' +
            before[1] +
            ' → ' +
            after[1] +
            '\n' +
            say('Confirm after checking the original PDF.', 'أكد بعد مراجعة الملف الأصلي.'),
        )
      )
        return;
      busy = true;
      try {
        await api('follow/stock/date-review/' + row.id, 'POST', { batch_id: stock.batch_id, before, after });
        for (const x of queue) if (x.id && !x.saved && x.result) await checkRow(x);
        toast(t('saved'));
        await refresh();
      } catch (e) {
        toast(t(e.message));
      } finally {
        busy = false;
        draw();
      }
    },
    lot(i, j) {
      if (j === undefined) queue[i].lots.push({});
      else queue[i].lots.splice(j, 1);
      delete queue[i].result;
      draw();
    },
  };
  const prevLogout = logout;
  logout = function () {
    queue = [];
    originals.clear();chosen='';bookingMode=undefined;failedFiles=[];progress=query="";cursor=0;return prevLogout();
  };
})();
