(function () {
  var box = document.getElementById('chat-box');
  if (!box) return;
  var mode = box.dataset.mode || 'empty';

  /* ---------- ستون گفتگوها: تب‌ها و جستجو (همه‌ی حالت‌ها) ---------- */
  var tabs = Array.prototype.slice.call(box.querySelectorAll('.msgr-tabs [data-tab]'));
  var items = Array.prototype.slice.call(box.querySelectorAll('#chat-list > li'));
  var none = document.getElementById('chat-none');
  var searchBtn = document.getElementById('chat-search-btn');
  var searchBox = document.getElementById('chat-search');
  var searchInput = document.getElementById('chat-search-input');
  var tab = 'all';

  function applyFilter() {
    var q = (searchInput && searchInput.value || '').trim();
    var shown = 0;
    items.forEach(function (li) {
      var okTab = tab === 'all' || li.dataset.kind === tab;
      var okQ = !q || (li.dataset.name || '').indexOf(q) !== -1;
      li.hidden = !(okTab && okQ);
      if (!li.hidden) shown++;
    });
    if (none) none.hidden = shown > 0;
  }
  tabs.forEach(function (b) {
    b.addEventListener('click', function () {
      tab = b.dataset.tab;
      tabs.forEach(function (x) { var on = x === b; x.classList.toggle('is-on', on); x.setAttribute('aria-selected', on ? 'true' : 'false'); });
      applyFilter();
    });
  });
  if (searchBtn && searchBox) {
    searchBtn.addEventListener('click', function () {
      searchBox.hidden = !searchBox.hidden;
      searchBtn.setAttribute('aria-expanded', searchBox.hidden ? 'false' : 'true');
      if (!searchBox.hidden) searchInput.focus(); else { searchInput.value = ''; applyFilter(); }
    });
  }
  if (searchInput) searchInput.addEventListener('input', applyFilter);

  /* ---------- پنجرهٔ گفتگو (شخصی / پشتیبانی) ---------- */
  var stream = document.getElementById('chat-stream');
  var form = document.getElementById('chat-form');
  if (stream) stream.scrollTop = stream.scrollHeight;
  if (!form || (mode !== 'dm' && mode !== 'support')) return;

  var input = document.getElementById('chat-input');
  var errBox = document.getElementById('chat-error');
  var dot = document.getElementById('chat-dot');
  var sendUrl = box.dataset.sendUrl, pollUrl = box.dataset.pollUrl, csrf = box.dataset.csrf;
  var last = parseInt(box.dataset.last || '0', 10);
  var seen = {};
  Array.prototype.forEach.call(stream.querySelectorAll('[data-id]'), function (n) { seen[n.dataset.id] = 1; });
  var busy = false;

  function fa(s) { return String(s).replace(/\d/g, function (d) { return '۰۱۲۳۴۵۶۷۸۹'[d]; }); }
  function atBottom() { return stream.scrollHeight - stream.scrollTop - stream.clientHeight < 80; }
  function toBottom() { stream.scrollTop = stream.scrollHeight; }
  function showError(t) { errBox.textContent = t || ''; errBox.hidden = !t; }

  function add(m) {
    if (seen[m.id]) return;
    seen[m.id] = 1;
    var empty = stream.querySelector('.chat-empty');
    if (empty) empty.remove();
    var el = document.createElement('div');
    el.className = 'msgr-msg' + (m.mine ? ' is-mine' : '');
    el.dataset.id = m.id;
    el.appendChild(document.createTextNode(m.body));   // متن خام؛ هرگز innerHTML
    var t = document.createElement('time');
    t.textContent = fa(m.at);
    el.appendChild(t);
    stream.appendChild(el);
    if (m.id > last) last = m.id;
  }

  /* پشتیبانی: سرور کل تیکت را برمی‌گرداند؛ پیام‌ها بر اساس ترتیبشان شماره می‌خورند. */
  function hhmm(iso) {
    var d = new Date(iso);
    if (isNaN(d.getTime())) return '';
    return ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
  }
  function addTicket(d) {
    if (!d || !d.messages) return;
    d.messages.forEach(function (m, i) {
      add({ id: i + 1, mine: m.sender === 'USER', body: m.body, at: hhmm(m.created_at) });
    });
  }

  function poll() {
    if (document.hidden) return;
    var url = mode === 'dm' ? pollUrl + '?after=' + last : pollUrl;
    fetch(url, { credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch' } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d) return;
        var stick = atBottom();
        var before = stream.childElementCount;
        if (mode === 'dm') {
          d.messages.forEach(add);
          if (dot) dot.classList.toggle('is-online', !!d.online);
        } else {
          addTicket(d);
        }
        if (stream.childElementCount !== before && stick) toBottom();
      }).catch(function () {});
  }

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var text = input.value.trim();
    if (!text || busy) return;
    busy = true; showError('');
    var body = new URLSearchParams();
    body.set('message', text); body.set('csrf_token', csrf);
    if (mode === 'support') { body.set('role', box.dataset.role || 'OTHER'); body.set('full_name', box.dataset.name || ''); }
    fetch(sendUrl, { method: 'POST', credentials: 'same-origin', body: body, headers: { 'X-Requested-With': 'fetch' } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        if (!res.ok) { showError(res.d.detail || 'ارسال پیام ناموفق بود.'); return; }
        input.value = '';
        if (mode === 'dm') add(res.d.message); else addTicket(res.d);
        toBottom();
      })
      .catch(function () { showError('ارتباط با سرور برقرار نشد.'); })
      .then(function () { busy = false; input.focus(); });
  });

  input.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
  });

  // تب پنهان درخواست نمی‌فرستد (بار سرور کمتر)؛ با برگشتن به تب فوراً به‌روز می‌شود.
  setInterval(function () { if (!document.hidden) poll(); }, 4000);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) poll(); });
})();
