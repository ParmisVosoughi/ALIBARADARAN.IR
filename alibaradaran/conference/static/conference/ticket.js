(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var stage = $("cf-stage"), ticket = $("cf-ticket"), feed = $("cf-feed"), pctEl = $("cf-pct"), lcd = $("cf-lcd");
  var timer = 0, FA = "۰۱۲۳۴۵۶۷۸۹";
  function fa(n) { return String(n).replace(/\d/g, function (d) { return FA[d]; }); }

  function drawQR() {
    var host = $("cf-qr"), url = ticket.getAttribute("data-qr");
    if (!host || !url || !window.ConferenceQR) return;
    var m = window.ConferenceQR.matrix(url), n = m.length, q = 2, ns = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 " + (n + 2 * q) + " " + (n + 2 * q));
    svg.setAttribute("shape-rendering", "crispEdges");
    var bg = document.createElementNS(ns, "rect");
    bg.setAttribute("width", n + 2 * q); bg.setAttribute("height", n + 2 * q); bg.setAttribute("fill", "#fff");
    var path = document.createElementNS(ns, "path"), d = "";
    for (var r = 0; r < n; r++) {
      for (var c = 0; c < n; c++) {
        if (!m[r][c]) continue;
        var s = c; while (c + 1 < n && m[r][c + 1]) c++;
        d += "M" + (s + q) + " " + (r + q) + "h" + (c - s + 1) + "v1h-" + (c - s + 1) + "z";
      }
    }
    path.setAttribute("d", d); path.setAttribute("fill", "#000");
    svg.appendChild(bg); svg.appendChild(path);
    host.textContent = ""; host.appendChild(svg);
  }

  function finish(skipText) {
    window.clearTimeout(timer);
    stage.classList.remove("is-printing"); stage.classList.add("is-done");
    ticket.style.transform = ""; feed.style.height = "";
    if (!skipText) { lcd.textContent = "بلیط آماده شد"; pctEl.textContent = fa(100) + "٪"; }
  }

  function run() {
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) { finish(true); return; }
    stage.classList.remove("is-done"); stage.classList.add("is-printing");
    ticket.style.transform = "translateY(-100%)"; feed.style.height = "";
    var H = ticket.offsetHeight + 26; feed.style.height = H + "px";
    lcd.textContent = "در حال چاپ بلیط…"; pctEl.textContent = fa(0) + "٪";
    var STEPS = 18, TOTAL = 5200, t0 = null;
    function ease(x) { return 1 - Math.pow(1 - x, 3); }
    function frame(ts) {
      if (t0 === null) t0 = ts;
      var t = Math.min((ts - t0) / TOTAL, 1), s = t * STEPS, i = Math.floor(s), f = s - i;
      var p = Math.min((i + ease(Math.min(f / 0.5, 1))) / STEPS, 1);
      ticket.style.transform = "translateY(" + (-(1 - p) * 100).toFixed(2) + "%)";
      pctEl.textContent = fa(Math.round(p * 100)) + "٪";
      if (t < 1) { window.requestAnimationFrame(frame); }
      else { ticket.style.transform = "translateY(0)"; timer = window.setTimeout(finish, 650); lcd.textContent = "بلیط آماده شد"; }
    }
    window.requestAnimationFrame(frame);
  }

  drawQR();
  if (document.body.getAttribute("data-animate") === "1") { run(); } else { finish(true); }
  $("cf-replay").addEventListener("click", function () { window.clearTimeout(timer); run(); });
  $("cf-download").addEventListener("click", function () { window.print(); });
  $("cf-share").addEventListener("click", function (e) {
    var btn = e.currentTarget, url = location.origin + location.pathname, title = btn.getAttribute("data-title") || document.title;
    if (navigator.share) { navigator.share({ title: title, url: url }).catch(function () {}); return; }
    if (navigator.clipboard) {
      navigator.clipboard.writeText(url).then(function () { var old = btn.lastChild.textContent; btn.lastChild.textContent = "لینک کپی شد"; window.setTimeout(function () { btn.lastChild.textContent = old; }, 1800); });
    }
  });
})();
