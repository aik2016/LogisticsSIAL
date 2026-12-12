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
      go('shipments');
      read({
        files: [record.file],
        get isConnected() {
          return view === 'shipments';
        },
      });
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
    const link =
      view === 'imports' && can('invoice_edit') ? 'shipments' : view === 'inventory' ? 'incoming' : '';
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
      (can('invoice_edit')
        ? '<label class="fdrop">' +
          t('upload') +
          '<input type="file" accept=".pdf" multiple onchange="follow.read(this)"></label><div id="fq">' +
          review() +
          '</div>'
        : '') +
      tabs(
        ['all', 'today', 'overdue', 'changed', 'scheduled', 'partialReceipt', 'received', 'review'],
        filter,
        'filter',
      ) +
      s.map(shipment).join('') +
      (!s.length ? t('empty') : '')
    );
  }
  function review() {
    if (!queue.length) return '';
    return (
      grid(
        asnCols,
        queue.filter((x) => !x.error).flatMap((x) => lotRows(x)),
      ) +
      queue
        .map((s, i) => {
          if (s.error) return '<p>' + b(s.name) + ' ' + esc(t(s.error)) + '</p>';
          const r = s.result || {},
            ok = ['new', 'partial', 'rescheduled'].includes(r.kind);
          return (
            '<details class="fbox" ' +
            (queue.length === 1 && !s.saved ? 'open' : '') +
            '><summary>' +
            b(s.asn || s.name) +
            ' ' +
            b(s.po) +
            ' ' +
            tag(s.saved ? 'saved' : r.kind || 'review') +
            '</summary><a href="/api/follow/file/' +
            s.id +
            '" target="_blank">' +
            b(s.name) +
            ' ↗</a> ' +
            tag(s.saved ? 'saved' : r.kind || 'review') +
            (s.saved
              ? ''
              : '<form data-review="' +
                i +
                '"><div class="ffields">' +
                ['asn', 'po', 'invoice', 'destination', 'warehouse', 'delivery', 'supply']
                  .map((k) =>
                    input(k, s[k], ['delivery', 'supply'].includes(k) ? 'date' : 'text', k !== 'supply'),
                  )
                  .join('') +
                '</div>' +
                s.lots
                  .map(
                    (x, j) =>
                      '<div class="ffields" data-lot>' +
                      ['line', 'sku', 'qty', 'batch', 'expiry']
                        .map((k) =>
                          input(
                            k,
                            x[k],
                            k === 'qty' ? 'number' : k === 'expiry' ? 'date' : 'text',
                            k !== 'line',
                          ),
                        )
                        .join('') +
                      btn('×', 'follow.lot(' + i + ',' + j + ')') +
                      '</div>',
                  )
                  .join('') +
                btn('add', 'follow.lot(' + i + ')') +
                (s.conflicts.length
                  ? '<label>' +
                    b(s.conflicts.join(', ')) +
                    '<input name="verified" type="checkbox" required ' +
                    (s.verified ? 'checked' : '') +
                    '>' +
                    t('verify') +
                    '</label>'
                  : '') +
                '<div class="fresult">' +
                (r.issues || [])
                  .map((k) =>
                    r.kind === 'review' &&
                    [
                      'batch',
                      'expiry',
                      'warehouse',
                      'invoice',
                      'line',
                      'po',
                      'sku',
                      'qty',
                      'delivery',
                      'destination',
                      'asn',
                    ].includes(k)
                      ? '<span class="ftag fwarn">' +
                        t(k) +
                        ' · ' +
                        (ar() ? 'مفقود أو غير مطابق' : 'Missing or mismatched') +
                        '</span>'
                      : tag(k),
                  )
                  .join(' ') +
                (r.previous ? b(r.previous) + ' → ' + b(s.delivery) : '') +
                '</div>' +
                btn('check') +
                (ok
                  ? '<button class="primary" name="confirm">' +
                    t(r.previous ? 'move' : 'confirm') +
                    '</button>'
                  : '') +
                '</form>') +
            '</details>'
          );
        })
        .join('')
    );
  }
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
    const f = e.target.closest('form[data-review]');
    if (!f) return;
    const s = sync(f);
    delete s.result;
    f.querySelector('[name=confirm]')?.remove();
    f.querySelector('.fresult').textContent = '';
  });
  const draw = () => {
    const el = document.querySelector('#fq');
    if (el) {
      const opened = [...el.querySelectorAll('details[open] form')].map((f) => f.dataset.review);
      el.innerHTML = review();
      for (const id of opened) {
        const target = el.querySelector('[data-review="' + id + '"]');
        if (target) target.closest('details').open = true;
      }
    }
  };
  async function read(el) {
    queue = [];
    el.disabled = true;
    const host = document.querySelector('#fq');
    if (host) host.textContent = t('wait');
    for (const file of el.files) {
      const body = new FormData();
      body.append('file', file);
      try {
        const { others, ...first } = await api('follow/read', 'POST', body);
        if (!el.isConnected) return;
        for (const s of [first, ...others]) {
          if (!s.lots.length) s.lots.push({});
          s.name = file.name;
          s.result = await api('follow/check/' + s.id, 'POST', s);
          queue.push(s);
        }
      } catch (e) {
        queue.push({ error: e.message, name: file.name });
      }
      draw();
    }
    el.disabled = false;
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
        const s = sync(f),
          confirm = e.submitter?.name === 'confirm' ? s.result.kind : '';
        const r = await api('follow/check/' + s.id + '?confirm=' + confirm, 'POST', {
          ...s,
          previous: s.result?.previous,
        });
        s.result = r;
        s.saved = r.saved;
        draw();
        if (r.saved) {
          scheduleRows = null;
          await refresh();
        }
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
      await api(path, "POST", v);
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
