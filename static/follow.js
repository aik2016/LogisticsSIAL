'use strict';
(() => {
  EN.imports='Document Processing Center';
  AR.imports='مركز معالجة المستندات';
  const labels = {
    shipments: 'الشحنات وإشعارات الشحن|Shipments & ASNs',
    incoming: 'الوارد والعجز|Incoming & shortages',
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
    inbound: 'الشحنات الواردة|Inbound shipments',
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
      ['incoming', 'package-plus', ['inventory_view', 'inventory_edit', 'reports_view'].some(can)],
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
    if (
      record?.kind === 'ASN' &&
      record.file?.name?.toLowerCase().endsWith('.pdf') &&
      record.state !== 'completed' &&
      can('invoice_edit')
    ) {
      filter = 'all';
      setUploadMode('asn');
      read({ files: [record.file] });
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
      nav()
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
            t(k) +
            '</span></button>',
        )
        .join(''),
    );
    if (view === 'control') {
      document.querySelector('.page-title h2').textContent = t('heading');
      load(document.querySelector('#today-board'), board);
    }
    if (view === 'open' && selectedPO && nav().some((x) => x[0] === 'shipments')) {
      document
        .querySelector('#connected-po-journey')
        ?.insertAdjacentHTML('afterend', '<section id="ftimeline" class="follow"></section>');
      const id = selectedPO;
      load(document.querySelector('#ftimeline'), (d) => {
        const s = d.shipments.filter((x) => x.po_id === id),
          risks = d.risk.filter((x) => x.po_id === id && x.gap);
        return (
          (s.length ? '<h3>' + t('timeline') + '</h3>' + s.map(shipment).join('') : '') +
          (risks.length
            ? '<h3>' +
              t('risk') +
              '</h3>' +
              grid(
                ['line', 'sku', 'due', 'gap', 'state'],
                risks.map((x) => [b(x.line_no), b(x.item_code), b(x.due_date), b(x.gap), tag(x.state)]),
              ) +
              btn('incoming', "follow.go('incoming','risk')")
            : '')
        );
      });
    }
    const link = view === 'inventory' ? 'incoming' : '';
    if (link && nav().some((x) => x[0] === link))
      document
        .querySelector('.page-title')
        ?.insertAdjacentHTML('beforeend', btn(t(link), "follow.go('" + link + "')", 'primary'));
    window.lucide?.createIcons();
  };
  render = function () {
    if (!user || !nav().some((x) => x[0] === view)) return originalRender();
    shell('<div class="follow" id="follow-main"></div>', t(view));
    const el = document.querySelector('#follow-main');
    load(el, view === 'incoming' ? incoming : shipments);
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
    return (
      '<div class="fcards">' +
      ['today', 'overdue', 'changed', 'risk']
        .filter((k) => nav().some((x) => x[0] === (k === 'risk' ? 'incoming' : 'shipments')))
        .map(
          (k, i) =>
            '<button onclick="follow.go(\'' +
            (k === 'risk' ? 'incoming' : 'shipments') +
            "','" +
            k +
            '\')"><i data-lucide="' +
            ['calendar-days', 'alarm-clock', 'calendar-sync', 'boxes'][i] +
            '"></i><strong>' +
            (k === 'risk' ? d.risk.filter((x) => x.gap).length : subset(d, k).length) +
            '</strong>' +
            t(k) +
            '<span>→</span></button>',
        )
        .join('') +
      '</div>'
    );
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
              '</a>',
          )
          .join(' ← ') +
        (can('invoice_edit') && s.state !== 'received'
          ? box(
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
      (can('invoice_edit') ? '<div>' + btn(t('upload'), 'follow.inbox()', 'primary') + '</div>' : '') +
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
    approvalMissing: 'بانتظار إشعار معتمد من المصدر • لم يُحجز المخزون|Awaiting an approved ASN • No stock reserved',
    anniversary:
      "الصلاحية تساوي تاريخ الإنتاج مضافًا إليه خمس سنوات ناقص يوم واحد|Expiry must be five years after manufacture minus one day",
    revision: 'تعديل الشحنة|Shipment revision',
    manufactured: 'الإنتاج|Mfg date',
    warehouse: 'تحقق من مستودع الدفعة|Check batch warehouse',
    expiry: 'تحقق من الصلاحية|Check expiry',
    line: 'تحقق من بند الأمر|Check PO line',
    batch: 'تحقق من الدفعة|Check batch',
    conflict: 'تعارض يحتاج مراجعة|Conflicting shipment data',
  };
  const reason = (k) => labelsMore[k]?.split('|')[ar() ? 0 : 1] || t(k);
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
          (stock.swapped
            ? '<div class="asn-swap">' +
              say(
                'Possible day/month reversal in inventory. Check the PDF.',
                'يبدو أن اليوم والشهر معكوسان في المخزون. راجع الملف.',
              ) +
              (can('inventory_edit')
                ? action(say('Review correction', 'مراجعة التصحيح'), 'correct(' + i + ',' + j + ')')
                : say(' Ask inventory staff to verify.', ' اطلب من مسؤول المخزون التحقق.')) +
              '</div>'
            : '') +
          '</div>'
        );
      })
      .join('');
    const detail =
      ok && repeated(s)
        ? say(
            'Multiple files for this ASN. Approve the correct file individually.',
            'عدة ملفات لنفس الإشعار. اعتمد الملف الصحيح منفردًا.',
          )
        : issues.map(reason).map(esc).join(' · ');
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
      (s.status ? ' · ASN ' + b(s.status) : '') +
      '</div>' +
      rows +
      (change
        ? '<div class="asn-old">' +
          say('Current booking', 'الحجز الحالي') +
          ' · ' +
          b(r.previous) +
          '<br>' +
          lotText(r.before) +
          '</div>'
        : '') +
      '<footer><div>' +
      (s.saved ? tag('saved') : s.error ? b(t(s.error)) : detail) +
      (s.conflicts?.length && !s.verified ? ' · ' + b(s.conflicts.join(', ')) : '') +
      '</div>' +
      (!s.saved && !duplicate
        ? action(editing === i ? say('Close', 'إغلاق') : say('Edit', 'تعديل'), 'edit(' + i + ')') +
          (ok || change
            ? action(
                change ? say('Approve revision', 'اعتماد التعديل') : say('Approve ASN', 'اعتماد الإشعار'),
                'approve(' + i + ')',
                'primary',
              )
            : action(say('Recheck', 'إعادة الفحص'), 'recheck(' + i + ')'))
        : '') +
      '</footer>' +
      (editing === i ? editor(s, i) : '') +
      '</article>'
    );
  }
  labels.inventoryLabel = 'المخزون|Stock';
  let automatic=false, progress='', query='', cursor=0, failedFiles=[];
  function controls(){
    const counts=[
      [say('Booked','تم الحجز'), queue.filter(s=>s.saved).length],
      [say('Ready','جاهز'),queue.filter(ready).length],
      [say('Skipped duplicates','مكرر'),queue.filter(s=>!s.saved&&s.result?.kind==='duplicate').length],
      [say('Failed','تعذر التنفيذ'),queue.filter(s=>s.error).length]
    ];
    return '<div class="dc-panel"><div class="dc-tools">'+
      action(say('Review first','مراجعة أولاً'),'mode(false)',!automatic?'primary':'')+
      action(say('Auto-book verified ASNs','حجز المعتمد تلقائيًا'),'mode(true)',automatic?'primary':'')+
      '<form data-inbox><input type="search" name="q" aria-label="ASN / PO" placeholder="'+say('ASN, PO or file','الإشعار أو الأمر أو الملف')+'" value="'+esc(query)+'">'+
      '<button '+(busy?'disabled':'')+'>'+say('Search my history','بحث في سجلي')+'</button></form></div>'+
      (progress?'<strong role="status">'+esc(progress)+'</strong>':'')+
      (queue.length?'<div class="dc-stats">'+counts.map(([title,n])=>'<div><strong>'+n+'</strong>'+title+'</div>').join('')+'</div>':'')+
      (cursor?action(say('Older records','سجلات أقدم'),'history(true)'):'')+
      (failedFiles.length?action(say('Retry failed uploads','إعادة رفع الملفات المتعثرة'),'retry()'):'')+'</div>';
  }
  async function historyPage(older=false){
    if(busy)return;
    busy=true;editing=-1;exceptions=false;progress=t('wait');draw();
    const session=user;
    try{
      const res=await api('follow/inbox?before='+(older?cursor:0)+'&q='+encodeURIComponent(query));
      if(session!==user)return;
      queue=res.records;failedFiles=[];
      cursor=res.more?queue[queue.length-1].id:0;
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
  function review() {
    const valid = queue.filter((x) => ready(x) && !repeated(x)).length;
    const pending = queue.filter((x) => !x.saved && !ready(x) && x.result?.kind !== 'duplicate').length;
    return (
      '<div class="asn-banner"><div><small>SIAL &nbsp; / &nbsp; ASN</small><h3>' +
      say('ASN processing', 'معالجة إشعارات الشحن') +
      '</h3>' +
      (busy
        ? t('wait')
        : automatic?say('Only verified new bookings are automatic. Revisions stay in review.','الحجز التلقائي للإشعارات الجديدة المعتمدة فقط. التعديلات للمراجعة.'):say('Drop ASN PDFs here or select files. Review before booking.','اسحب ملفات الإشعارات هنا أو اخترها للمراجعة قبل الحجز.')) +
      '</div><label>＋ ' +
      say('Choose ASN PDFs', 'اختيار ملفات الإشعارات') +
      '<input type="file" multiple accept=".pdf" onchange="follow.read(this)" ' +
      (busy ? 'disabled' : '') +
      '></label></div>' +
      controls() +
      (queue.length
        ? '<div class="asn-tools">' +
          action(t('all') + ' · ' + queue.length, 'only(false)', !exceptions ? 'selected' : '') +
          action(t('review') + ' · ' + pending, 'only(true)', exceptions ? 'selected' : '') +
          (valid
            ? action(say('Approve all ready', 'اعتماد كل الجاهز') + ' · ' + valid, 'approve(-1)', 'primary')
            : '') +
          '</div>' +
          queue
            .map((s, i) =>
              exceptions && (s.saved || ready(s) || s.result?.kind === 'duplicate') ? '' : card(s, i),
            )
            .join('')
        : '')
    );
  }
  const draw = () => {
    const el = document.querySelector('#fq');
    if(el){
      el.innerHTML=review();
      const banner=el.querySelector('.asn-banner');
      banner.ondragover=e=>e.preventDefault();
      banner.ondrop=e=>{e.preventDefault();read(e.dataTransfer)};
    }
  };
  // Stage mixed files in existing upload_reviews. Only the normal review can apply them.
  let mixed=[], processingMixed=false;
  function mixedResults(){
    const host=document.getElementById('mixed-results');
    if(!host)return;
    const done=mixed.filter(x=>x.review||x.error).length;
    host.innerHTML=mixed.length?'<section class="card"><h3>'+say('Document previews','معاينة المستندات')+' · '+done+' / '+mixed.length+'</h3><progress style="width:100%" value="'+done+'" max="'+mixed.length+'"></progress>'+
      mixed.map((x,i)=>'<div class="dc-tools" style="padding-block:10px;border-bottom:1px solid #8294ae36"><bdi style="flex:1;overflow-wrap:anywhere">'+esc(x.name)+'</bdi>'+
        (x.review?b(x.review.kind||say('Unknown','غير معروف'))+' '+(x.review.state==='completed'?say('Previously processed','سبق التعامل معه'):say('Review required','تحتاج مراجعة'))+
         action(say('Open','فتح'),'openMixed('+i+')'):
         x.error?b(x.error)+action(say('Retry','إعادة المحاولة'),'retryMixed('+i+')'):t('wait'))+'</div>').join('')+'</section>':'';
  }
  async function stageMixed(list){
    if(processingMixed)return;
    processingMixed=true;
    const owner=mixed, work=list.slice();
    mixedResults();
    async function next(){
      while(work.length&&mixed===owner){
        const row=work.shift(),body=new FormData();
        delete row.error;body.append('file',row.file);
        try{
          const r=await api('uploads/preview','POST',body);
          row.review={id:r.id,kind:r.kind,state:r.state};
          delete row.file;
        }catch(e){row.error=e.message}
        mixedResults();
      }
    }
    try{await Promise.all([next(),next(),next()])}finally{processingMixed=false;mixedResults();if(mixed===owner)loadUploadHistory()}
  }
  function mixedUpload(hero){
    const form=hero?.querySelector('form'),input=form?.querySelector('input[type=file]');
    if(!input||uploadMode!=='documents'||uploadTarget||uploadSuggestedKind)return;
    input.multiple=true;
    hero.insertAdjacentHTML('afterend','<div id="mixed-results"></div>');
    mixedResults();
    const stage=files=>{
      if(processingMixed||!files.length)return;
      mixed=Array.from(files,file=>({file,name:file.name}));
      stageMixed(mixed);
    };
    form.addEventListener('submit',e=>{
      if(input.files.length<2)return;
      e.preventDefault();e.stopImmediatePropagation();stage(input.files);
    },true);
    form.ondragover=e=>e.preventDefault();
    form.ondrop=e=>{e.preventDefault();stage(e.dataTransfer.files)};
  }
  const baseImports = importsView;
  importsView = function () {
    baseImports();
    mixedUpload(document.querySelector('.upload-hero'));
    if (!can('invoice_edit')) return;
    const hero = document.querySelector('.upload-hero'),
      tabs = hero?.querySelector('.upload-mode-switch');
    if (!tabs) return;
    tabs.insertAdjacentHTML(
      'afterbegin',
      '<button class="' +
        (uploadMode === 'asn' ? 'active' : '') +
        '" onclick="setUploadMode(\'asn\')"><i data-lucide="truck"></i>' +
        say('ASN approvals', 'اعتماد الإشعارات') +
        '</button>',
    );
    if (uploadMode === 'asn') {
      for (const node of hero.children) if (node !== tabs) node.hidden = true;
      hero.after(
        Object.assign(document.createElement('section'), { id: 'fq', className: 'follow asn-inbox' }),
      );
      draw();
    }
    window.lucide?.createIcons();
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
      const r = await api('follow/check/' + s.id + (approve ? '?confirm=' + (approve==='auto'?'automatic':old.kind) : ''), 'POST', {
        ...s,
        previous: old?.previous,
        version: old?.version,
      });
      if (r.saved) s.saved = r.saved;
      else {
        s.result = r;
      }
    } catch (e) {
      if (approve) await checkRow(s);
      s.error = e.message;
    }
  }
  async function approve(index) {
    if (busy) return;
    const list = index < 0 ? queue.filter((x) => ready(x) && !repeated(x)) : [queue[index]];
    if (
      !list.length ||
      !confirm(say('Approve and reserve stock for ', 'اعتماد وحجز المخزون لعدد ') + list.length + ' ASN?')
    )
      return;
    busy = true;
    editing = -1;
    draw();
    try {
      for (const s of list) await checkRow(s, true);
      for (const s of queue) if (s.id && !s.saved && !s.error) await checkRow(s);
      scheduleRows = null;
      await refresh();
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
  async function read(el) {
    if (busy) return;
    const files = [...el.files];
    if (!files.length) return;
    busy = true;
    editing = -1;
    exceptions = false;
    queue = [];
    draw();
    const target=queue, waiting=files.slice();
    failedFiles=[];query='';cursor=0;
    let done=0;
    const worker=async()=>{
      while(waiting.length && target===queue){
        const file=waiting.shift(), body=new FormData();
        body.append('file',file);
        try{
          const {others,...first}=await api('follow/read','POST',body);
          for(const row of [first,...others]){
            if(target!==queue)return;
            row.name=file.name;
            await checkRow(row);
            target.push(row);
          }
        }catch(e){
          if(target!==queue)return;
          failedFiles.push(file);target.push({name:file.name,error:e.message});
        }
        progress=say('Read ','تمت القراءة ')+(++done)+' / '+files.length;
        draw();
      }
    };
    try{
      await Promise.all(Array.from({length:Math.min(files.length,3)},worker));
      if(target!==queue)return;
      if(automatic){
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
    }
  }
  const etaFields = () =>
    input('day', '', 'date', false) +
    selectF('state', ['awaiting', 'estimated', 'confirmed']) +
    input('source') +
    btn('save', '', 'primary');
  function incoming(d) {
    const edit = can('inventory_edit'),
      risk = d.risk.filter((x) => filter !== 'risk' || x.gap);
    return (
      tabs(['all', 'risk'], filter, 'filter') +
      '<h3>' +
      t('plan') +
      '</h3>' +
      grid(
        ['po', 'line', 'sku', 'due', 'need', 'now', 'soon', 'gap', 'next', 'state'],
        risk.map((x) => [
          poLink(x),
          b(x.line_no),
          b(x.item_code),
          b(x.due_date),
          b(x.need),
          b(x.now),
          b(x.soon),
          b(x.gap),
          b(x.next || '—'),
          tag(x.state),
        ]),
      ) +
      box(
        say('Batch availability', 'المتاح حسب الدفعة'),
        grid(
          ['sku', 'batch', 'expiry', 'now'],
          d.batches.map((x) => [b(x.item_code), b(x.batch_no), b(x.expiry_date), b(x.free)]),
        ),
      ) +
      '<h3>' +
      t('inbound') +
      '</h3>' +
      (edit
        ? box(
            t('add'),
            '<form data-post="follow/stock/inbound">' +
              input('origin') +
              input('sku') +
              input('qty', '', 'number') +
              etaFields() +
              '</form>',
          )
        : '') +
      d.inbound
        .map((x) =>
          box(
            [
              b(x.origin),
              '→',
              b(x.sku),
              b(x.received + ' / ' + x.qty),
              b(x.day || '—'),
              tag(x.received === x.qty ? 'received' : x.state),
            ].join(' '),
            grid(
              ['day', 'state', 'source'],
              x.history.map((h) => [b(h.day), tag(h.state), b(h.source)]),
            ) +
              (edit && x.received < x.qty
                ? '<form data-post="follow/stock/inbound" data-id="' +
                  x.id +
                  '">' +
                  etaFields() +
                  '</form><form data-post="follow/stock/inbound" data-id="' +
                  x.id +
                  '"><input type="hidden" name="previous" value="' +
                  x.received +
                  '">' +
                  input('batch') +
                  input('qty', '', 'number') +
                  btn('arrive') +
                  '</form>'
                : ''),
          ),
        )
        .join('')
    );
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
    read,
    history:historyPage,
    retryMixed(i){if(!processingMixed&&mixed[i]?.file)stageMixed([mixed[i]])},
    openMixed(i){if(mixed[i]?.review)reopenUpload(mixed[i].review.id)},
    mode(value){if(!busy){automatic=value;draw()}},
    retry(){read({files:failedFiles})},
    inbox() {
      uploadMode = 'asn';
      go('imports');
    },
    only(x) {
      exceptions = x;
      draw();
    },
    edit(i) {
      editing = editing === i ? -1 : i;
      draw();
    },
    approve,
    recheck,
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
            (before[0] ? reason('manufactured') + ' ' + before[0] + ' → ' + after[0] + '\n' : '') +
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
    mixed=[];automatic=false;failedFiles=[];progress=query="";cursor=0;return prevLogout();
  };
})();
