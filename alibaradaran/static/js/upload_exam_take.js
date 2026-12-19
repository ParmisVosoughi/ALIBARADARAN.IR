(function () {
  var root = document.getElementById('ue-take');
  if (!root) return;
  var form = document.getElementById('ue-form');
  var timerEl = document.getElementById('ue-timer');
  var countEl = document.getElementById('ue-count');
  var saveUrl = root.dataset.saveUrl, csrf = root.dataset.csrf;
  var remaining = parseInt(root.dataset.remaining || '0', 10);
  var DIG = '۰۱۲۳۴۵۶۷۸۹';
  function fa(s) { return String(s).replace(/\d/g, function (d) { return DIG[d]; }); }
  var submitted = false;

  function answered() { return form.querySelectorAll('input[type=radio]:checked').length; }
  function total() { return form.querySelectorAll('.ue-q').length; }
  var curEl = document.getElementById('ue-cur');
  var heads = form.querySelectorAll('.ue-sec-h');
  function refresh() {
    countEl.textContent = fa(answered()) + ' از ' + fa(total()) + ' سوال پاسخ داده شد';
    Array.prototype.forEach.call(heads, function (h) {
      var n = form.querySelectorAll('.ue-q[data-sec="' + h.dataset.sec + '"] input[type=radio]:checked').length;
      h.querySelector('.ue-sec-p').textContent = fa(n) + ' از ' + fa(h.dataset.total);
    });
  }
  function setCur(sec) {
    if (!curEl || !sec) return;
    var h = form.querySelector('.ue-sec-h[data-sec="' + sec + '"]');
    if (h) curEl.textContent = 'درس ' + h.dataset.name;
  }
  if (curEl) {
    var first = form.querySelector('.ue-q[data-sec]'); if (first) setCur(first.dataset.sec);
    form.addEventListener('change', function (e) { var q = e.target.closest('.ue-q'); if (q) setCur(q.dataset.sec); });
    if ('IntersectionObserver' in window) {
      var io = new IntersectionObserver(function (es) {
        es.forEach(function (en) { if (en.isIntersecting) setCur(en.target.dataset.sec); });
      }, { rootMargin: '-120px 0px -70% 0px' });
      Array.prototype.forEach.call(form.querySelectorAll('.ue-q[data-sec]'), function (q) { io.observe(q); });
    }
  }

  var pending = {};
  function save(q, v, tries) {
    tries = tries || 0;
    pending[q] = v;
    var body = new URLSearchParams();
    body.set('q', q); body.set('v', v); body.set('csrf_token', csrf);
    return fetch(saveUrl, { method: 'POST', credentials: 'same-origin', body: body, headers: { 'X-Requested-With': 'fetch' } })
      .then(function (r) {
        if (r.status === 409) { finish(); return; }
        if (r.ok && !r.redirected) { if (pending[q] === v) delete pending[q]; return; }
        throw new Error('save');
      })
      .catch(function () { if (tries < 5) setTimeout(function () { if (pending[q] === v) save(q, v, tries + 1); }, 1500 * (tries + 1)); });
  }
  window.addEventListener('online', function () { Object.keys(pending).forEach(function (q) { save(q, pending[q], 3); }); });

  form.addEventListener('change', function (e) {
    if (e.target.matches('input[type=radio]')) { save(e.target.dataset.q, e.target.value); refresh(); }
  });
  form.addEventListener('click', function (e) {
    var b = e.target.closest('.ue-clear');
    if (!b) return;
    var q = b.dataset.q;
    Array.prototype.forEach.call(form.querySelectorAll('input[name="a_' + q + '"]'), function (r) { r.checked = false; });
    save(q, 0); refresh();
  });

  function finish() {
    if (submitted) return;
    submitted = true;
    form.submit();
  }
  form.addEventListener('submit', function (e) {
    if (submitted) return;
    var left = total() - answered();
    if (left > 0 && remaining > 0 && !window.confirm(fa(left) + ' سوال را بی‌پاسخ گذاشته‌اید. آزمون پایان یابد؟')) { e.preventDefault(); return; }
    submitted = true;
  });

  // تایمر بر پایهٔ ساعت مرورگر ولی با مبدأ زمان باقی‌ماندهٔ سرور
  var endAt = Date.now() + remaining * 1000;
  function tick() {
    var s = Math.max(0, Math.round((endAt - Date.now()) / 1000));
    remaining = s;
    var h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
    timerEl.textContent = fa((h ? h + ':' : '') + String(m).padStart(2, '0') + ':' + String(sec).padStart(2, '0'));
    timerEl.classList.toggle('is-low', s <= 300);
    if (s <= 0) finish();
  }
  tick(); refresh();
  setInterval(tick, 1000);
})();
