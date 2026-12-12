'use strict';
(() => {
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
                ['line', 'sku', 'due', 'warehouse', 'gap', 'state'],
                risks.map((x) => [
                  b(x.line_no),
                  b(x.item_code),
                  b(x.due_date),
                  b(x.warehouse),
                  b(x.gap),
                  tag(x.state),
                ]),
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
          t('warehouse'),
          b(a.warehouse),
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
      ['asn', 'po', 'invoice', 'destination', 'warehouse', 'delivery', 'supply']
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
          '</div>'
        );
      })
      .join('');
    const missing = issues.includes('warehouse') && r.checks?.some((x) => x.batch_id && !x.warehouse);
    const setup =
      missing && can('inventory_edit')
        ? r.checks
            .map((x, j) =>
              x.batch_id && !x.warehouse
                ? '<form class="asn-location" data-post="follow/stock/location" data-kind="batch" data-id="' +
                  x.batch_id +
                  '"><strong>' +
                  b(s.lots[j].sku) +
                  ' · ' +
                  b(s.lots[j].batch) +
                  '</strong>' +
                  input('warehouse') +
                  '<button class="primary">' +
                  say('Assign warehouse', 'ربط المستودع') +
                  '</button></form>'
                : '',
            )
            .join('')
        : '';
    const detail =
      ok && repeated(s)
        ? say(
            'Multiple files for this ASN. Approve the correct file individually.',
            'عدة ملفات لنفس الإشعار. اعتمد الملف الصحيح منفردًا.',
          )
        : issues
            .map((k) =>
              k === 'warehouse' && missing
                ? say('This batch needs a warehouse in inventory.', 'يجب تحديد مستودع الدفعة في المخزون.')
                : reason(k),
            )
            .map(esc)
            .join(' · ');
    return (
      '<article class="asn-row ' +
      style +
      '"><header><div><a href="/api/follow/file/' +
      s.id +
      '" target="_blank" rel="noopener">ASN ' +
      b(s.asn || s.name) +
      ' ↗</a> <span class="asn-chip">' +
      title +
      '</span></div><div>' +
      b(s.destination) +
      ' · ' +
      b(s.delivery) +
      '</div></header>' +
      '<div class="asn-meta">PO ' +
      b(s.po) +
      ' · ' +
      t('invoice') +
      ' ' +
      b(s.invoice) +
      ' · ' +
      t('warehouse') +
      ' ' +
      b(s.warehouse || '—') +
      (s.status ? ' · ASN ' + b(s.status) : '') +
      '</div>' +
      rows +
      setup +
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
  function review() {
    const valid = queue.filter((x) => ready(x) && !repeated(x)).length;
    const pending = queue.filter((x) => !x.saved && !ready(x) && x.result?.kind !== 'duplicate').length;
    return (
      '<div class="asn-banner"><div><small>SIAL &nbsp; / &nbsp; ASN</small><h3>' +
      say('Shipment approvals', 'اعتماد الشحنات') +
      '</h3>' +
      (busy
        ? t('wait')
        : say('One approval per ASN, including all its items.', 'اعتماد واحد لكل إشعار يشمل جميع أصنافه.')) +
      '</div><label>＋ ' +
      say('Choose ASN PDFs', 'اختيار ملفات الإشعارات') +
      '<input type="file" multiple accept=".pdf" onchange="follow.read(this)" ' +
      (busy ? 'disabled' : '') +
      '></label></div>' +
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
    if (el) el.innerHTML = review();
  };
  const baseImports = importsView;
  importsView = function () {
    baseImports();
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
      const r = await api('follow/check/' + s.id + (approve ? '?confirm=' + old.kind : ''), 'POST', {
        ...s,
        previous: old?.previous,
        version: old?.version,
      });
      if (r.saved) s.saved = r.saved;
      else {
        s.result = r;
        if (!s.warehouse && r.warehouse) s.warehouse = r.warehouse;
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
    const target = queue;
    try {
      for (const file of files) {
        const body = new FormData();
        body.append('file', file);
        try {
          const { others, ...first } = await api('follow/read', 'POST', body);
          for (const s of [first, ...others]) {
            if (!s.lots.length) s.lots.push({});
            s.name = file.name;
            await checkRow(s);
            target.push(s);
          }
        } catch (e) {
          target.push({ name: file.name, error: e.message });
        }
        draw();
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
    const assign = (k, x) =>
      !x.warehouse && edit
        ? '<form data-post="follow/stock/location" data-kind="' +
          k +
          '" data-id="' +
          x.id +
          '">' +
          input('warehouse') +
          btn('save') +
          '</form>'
        : b(x.warehouse);
    return (
      tabs(['all', 'risk'], filter, 'filter') +
      '<h3>' +
      t('plan') +
      '</h3>' +
      grid(
        ['po', 'line', 'sku', 'warehouse', 'due', 'need', 'now', 'soon', 'gap', 'next', 'state'],
        risk.map((x) => [
          poLink(x),
          b(x.line_no),
          b(x.item_code),
          assign('line', x),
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
        t('location'),
        grid(
          ['sku', 'batch', 'expiry', 'now', 'warehouse'],
          d.batches.map((x) => [
            b(x.item_code),
            b(x.batch_no),
            b(x.expiry_date),
            b(x.free),
            assign('batch', x),
          ]),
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
              input('warehouse', '', 'text', true, 'destinationWH') +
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
              b(x.warehouse),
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
      if (
        f.matches('.asn-location') &&
        !confirm(say('Save this warehouse in inventory? ', 'حفظ المستودع في المخزون؟ ') + v.warehouse)
      )
        return;
      await api(path, 'POST', v);
      if (f.matches('.asn-location')) {
        for (const row of queue) if (row.id && !row.saved && row.result) await checkRow(row);
        draw();
      }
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
    return prevLogout();
  };
})();
