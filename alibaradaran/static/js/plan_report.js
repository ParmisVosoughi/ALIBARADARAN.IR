/* «گزارشات»: study time + tests of one student per day / week / month, as a line
 * chart with a callout card on every point (or a table). All numbers come from
 * the JSON the page embeds; nothing is sent anywhere. */
(function () {
  "use strict";
  var dialog = document.getElementById("report-dialog");
  var dataEl = document.getElementById("report-data");
  if (!dialog || !dataEl) return;
  var DATA = JSON.parse(dataEl.textContent);
  var MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"];
  var SIZE = { day: 7, week: 8, month: 6 };
  var state = { type: "done", gran: "day", shift: 0, chart: true, subject: "", kind: "" };
  var $ = function (id) { return document.getElementById(id); };

  var fa = function (v) { return String(v).replace(/\d/g, function (d) { return "۰۱۲۳۴۵۶۷۸۹"[d]; }); };
  var clock = function (m) { return fa(Math.floor(m / 60) + ":" + ("0" + (m % 60)).slice(-2)); };
  var pad = function (n) { return ("0" + n).slice(-2); };

  function g2j(gy, gm, gd) {
    var gdm = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];
    var jy = gy <= 1600 ? 0 : 979;
    gy -= gy <= 1600 ? 621 : 1600;
    var gy2 = gm > 2 ? gy + 1 : gy;
    var days = 365 * gy + Math.floor((gy2 + 3) / 4) - Math.floor((gy2 + 99) / 100) + Math.floor((gy2 + 399) / 400) - 80 + gd + gdm[gm - 1];
    jy += 33 * Math.floor(days / 12053); days %= 12053;
    jy += 4 * Math.floor(days / 1461); days %= 1461;
    if (days > 365) { jy += Math.floor((days - 1) / 365); days = (days - 1) % 365; }
    var jm = days < 186 ? 1 + Math.floor(days / 31) : 7 + Math.floor((days - 186) / 30);
    var jd = 1 + (days < 186 ? days % 31 : (days - 186) % 30);
    return [jy, jm, jd];
  }
  var dayNum = function (iso) { var p = iso.split("-"); return Math.floor(Date.UTC(+p[0], +p[1] - 1, +p[2]) / 864e5); };
  var dateOf = function (n) { return new Date(n * 864e5); };
  function jal(n) { var d = dateOf(n); return g2j(d.getUTCFullYear(), d.getUTCMonth() + 1, d.getUTCDate()); }
  var weekStart = function (n) { return n - ((dateOf(n).getUTCDay() + 1) % 7); }; // Saturday
  var today = dayNum(DATA.today);
  var monthKey = function (n) { var j = jal(n); return j[0] * 12 + (j[1] - 1); };

  // The periods of the current window: [{from, to (day numbers), label, key}]
  function periods() {
    var N = SIZE[state.gran], out = [], i;
    if (state.gran === "day") {
      var last = today + state.shift * N;
      for (i = N - 1; i >= 0; i--) out.push({ from: last - i, to: last - i });
    } else if (state.gran === "week") {
      var lastW = weekStart(today) + state.shift * N * 7;
      for (i = N - 1; i >= 0; i--) out.push({ from: lastW - i * 7, to: lastW - i * 7 + 6 });
    } else {
      var lastM = monthKey(today) + state.shift * N;
      for (i = N - 1; i >= 0; i--) out.push({ mkey: lastM - i });
    }
    out.forEach(function (p) {
      if (p.mkey !== undefined) {
        var y = Math.floor(p.mkey / 12), m = p.mkey % 12;
        p.label = fa(pad(m + 1)) + "/" + fa(y % 100); p.title = MONTHS[m] + " " + fa(y); p.jm = m + 1; p.jy = y;
      } else {
        var j = jal(p.from);
        p.label = fa(pad(j[1])) + "/" + fa(pad(j[2]));
        p.title = fa(j[2]) + " " + MONTHS[j[1] - 1];
      }
      p.min = 0; p.tests = 0;
    });
    return out;
  }

  function collect() {
    var ps = periods();
    DATA.items.forEach(function (it) {
      if (state.subject && it.s !== state.subject) return;
      if (state.kind && it.k !== state.kind) return;
      var n = dayNum(it.d), target = null;
      ps.forEach(function (p) {
        if (p.mkey !== undefined) { if (monthKey(n) === p.mkey) target = p; }
        else if (n >= p.from && n <= p.to) target = p;
      });
      if (!target) return;
      target.min += state.type === "plan" ? it.pm : it.dm;
      target.tests += state.type === "plan" ? it.pt : it.dt;
    });
    return ps;
  }

  function rangeLabel(ps) {
    var a = ps[0], b = ps[ps.length - 1];
    if (state.gran === "month") return "از " + a.title + " تا " + b.title;
    var ja = jal(a.from), jb = jal(b.to);
    return "از " + fa(ja[2]) + " " + MONTHS[ja[1] - 1] + " تا " + fa(jb[2]) + " " + MONTHS[jb[1] - 1];
  }

  var NS = "http://www.w3.org/2000/svg";
  function chartSvg(ps, width) {
    var H = 330, padX = 10, n = ps.length, step = (width - 2 * padX) / n;
    var cw = Math.max(44, Math.min(86, step * 1.7)), ch = 62;
    var top = 8, bottom = H - 8;
    var lineTop = top + ch + 26, lineBot = bottom - ch - 26;
    var max = Math.max.apply(null, ps.map(function (p) { return p.min; })) || 1;
    var pts = ps.map(function (p, i) {
      var x = padX + step * (i + 0.5);
      var y = p.min ? lineBot - (p.min / max) * (lineBot - lineTop) : lineBot;
      return { x: x, y: y, p: p, up: i % 2 === 0 };
    });
    var s = '<svg class="rp-svg" viewBox="0 0 ' + width + " " + H + '" width="100%" height="' + H + '" role="img" aria-label="نمودار گزارش">';
    pts.forEach(function (q) {
      s += '<line class="rp-guide" x1="' + q.x + '" x2="' + q.x + '" y1="' + (q.up ? top + ch : top + 10) + '" y2="' + (q.up ? bottom - 10 : bottom - ch) + '"/>';
    });
    s += '<polyline class="rp-line" fill="none" points="' + pts.map(function (q) { return q.x.toFixed(1) + "," + q.y.toFixed(1); }).join(" ") + '"/>';
    pts.forEach(function (q) {
      s += '<circle class="rp-dot" cx="' + q.x.toFixed(1) + '" cy="' + q.y.toFixed(1) + '" r="4"/>';
      var x = Math.min(Math.max(q.x - cw / 2, 2), width - cw - 2), y = q.up ? top : bottom - ch;
      s += '<g class="rp-card"><rect x="' + x.toFixed(1) + '" y="' + y + '" width="' + cw + '" height="' + ch + '" rx="9"/>' +
        '<text class="rp-d" x="' + (x + 9).toFixed(1) + '" y="' + (y + 17) + '">' + q.p.label + "</text>" +
        '<g transform="translate(' + (x + 14).toFixed(1) + " " + (y + 37) + ')"><circle class="rp-ic" r="5"/><path class="rp-ic2" d="M0 -2.4V0l2.2 1.4"/></g>' +
        '<text class="rp-v" x="' + (x + 24).toFixed(1) + '" y="' + (y + 41) + '">' + clock(q.p.min) + "</text>" +
        '<g transform="translate(' + (x + 9).toFixed(1) + " " + (y + 47) + ')"><rect class="rp-ic" width="10" height="10" rx="2.4"/><path class="rp-ic2" d="M2.4 5.2l1.8 1.8 3.4-3.6"/></g>' +
        '<text class="rp-v" x="' + (x + 24).toFixed(1) + '" y="' + (y + 56) + '">' + fa(q.p.tests) + "</text></g>";
    });
    return s + "</svg>";
  }

  function tableHtml(ps) {
    var h = '<table class="rp-table"><thead><tr><th>' + (state.gran === "month" ? "ماه" : "تاریخ") + "</th><th>زمان مطالعه</th><th>تست</th></tr></thead><tbody>";
    ps.slice().reverse().forEach(function (p) {
      h += "<tr><td>" + p.title + "</td><td>" + clock(p.min) + "</td><td>" + fa(p.tests) + "</td></tr>";
    });
    return h + "</tbody></table>";
  }

  function render() {
    var ps = collect();
    $("rp-range").textContent = rangeLabel(ps);
    var box = $("rp-chartbox"), tbl = $("rp-table");
    box.hidden = !state.chart; tbl.hidden = state.chart;
    if (state.chart) box.innerHTML = chartSvg(ps, Math.max(280, box.clientWidth || 640));
    else tbl.innerHTML = tableHtml(ps);
    var tm = 0, tt = 0;
    ps.forEach(function (p) { tm += p.min; tt += p.tests; });
    $("rp-sum").textContent = "جمع این بازه: " + clock(tm) + " ساعت · " + fa(tt) + " تست";
  }

  function openDialog() {
    if (typeof dialog.showModal === "function") { if (!dialog.open) dialog.showModal(); } else dialog.setAttribute("open", "");
    render();
  }
  function closeDialog() {
    if (typeof dialog.close === "function") dialog.close(); else dialog.removeAttribute("open");
  }

  $("rp-type").addEventListener("change", function (e) { state.type = e.target.value; render(); });
  $("rp-gran").addEventListener("change", function (e) { state.gran = e.target.value; state.shift = 0; render(); });
  $("rp-chart").addEventListener("change", function (e) { state.chart = e.target.checked; render(); });
  $("rp-subject").addEventListener("change", function (e) { state.subject = e.target.value; render(); });
  $("rp-kind").addEventListener("change", function (e) { state.kind = e.target.value; render(); });
  $("rp-prev").addEventListener("click", function () { state.shift -= 1; render(); });
  $("rp-next").addEventListener("click", function () { state.shift += 1; render(); });
  $("rp-filter-btn").addEventListener("click", function (e) {
    var panel = $("rp-filter"), open = panel.hidden;
    panel.hidden = !open; e.currentTarget.setAttribute("aria-expanded", open ? "true" : "false");
  });
  window.addEventListener("resize", function () { if (dialog.open && state.chart) render(); });

  document.addEventListener("click", function (ev) {
    var t = ev.target;
    if (!t || !t.closest) return;
    if (t.closest("[data-report-open]")) { ev.preventDefault(); openDialog(); return; }
    if (t.closest("[data-report-close]")) { ev.preventDefault(); closeDialog(); return; }
    if (t === dialog) closeDialog();
  });
  if (/(^|[?&])report=1(&|$)/.test(window.location.search)) openDialog();
})();
