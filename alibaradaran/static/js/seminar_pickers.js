/* انتخابگر تاریخ شمسی و ساعت برای فرم سمینار — بدون وابستگی؛ کاربر لازم نیست تایپ کند.
   روی input هایی با data-picker="date" یا data-picker="time" سوار می‌شود. */
(function () {
  var FA = "۰۱۲۳۴۵۶۷۸۹";
  var MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"];
  var WEEK = ["ش", "ی", "د", "س", "چ", "پ", "ج"];
  function fa(n) { return String(n).replace(/\d/g, function (d) { return FA[d]; }); }
  function en(s) { return String(s || "").replace(/[۰-۹]/g, function (d) { return FA.indexOf(d); }).replace(/[٠-٩]/g, function (d) { return d.charCodeAt(0) - 1632; }); }
  function pad(n) { return (n < 10 ? "0" : "") + n; }

  /* ---- تبدیل شمسی/میلادی (همان الگوریتم jalaali) ---- */
  function div(a, b) { return ~~(a / b); }
  function jalCal(jy) {
    var br = [-61, 9, 38, 199, 426, 686, 756, 818, 1111, 1181, 1210, 1635, 2060, 2097, 2192, 2262, 2324, 2394, 2456, 3178];
    var bl = br.length, gy = jy + 621, leapJ = -14, jp = br[0], jm, jump = 0, leap, n, i;
    for (i = 1; i < bl; i += 1) {
      jm = br[i]; jump = jm - jp;
      if (jy < jm) break;
      leapJ = leapJ + div(jump, 33) * 8 + div(jump % 33, 4); jp = jm;
    }
    n = jy - jp; leapJ = leapJ + div(n, 33) * 8 + div(n % 33 + 3, 4);
    if (jump % 33 === 4 && jump - n === 4) leapJ += 1;
    var leapG = div(gy, 4) - div((div(gy, 100) + 1) * 3, 4) - 150, march = 20 + leapJ - leapG;
    if (jump - n < 6) n = n - jump + div(jump + 4, 33) * 33;
    leap = (((n + 1) % 33) - 1) % 4; if (leap === -1) leap = 4;
    return { leap: leap, gy: gy, march: march };
  }
  function g2d(gy, gm, gd) {
    var d = div((gy + div(gm - 8, 6) + 100100) * 1461, 4) + div(153 * ((gm + 9) % 12) + 2, 5) + gd - 34840408;
    return d - div(div(gy + 100100 + div(gm - 8, 6), 100) * 3, 4) + 752;
  }
  function d2g(jdn) {
    var j = 4 * jdn + 139361631; j += div(div(4 * jdn + 183187720, 146097) * 3, 4) * 4 - 3908;
    var i = div(j % 1461, 4) * 5 + 308, gd = div(i % 153, 5) + 1, gm = (div(i, 153) % 12) + 1, gy = div(j, 1461) - 100100 + div(8 - gm, 6);
    return { gy: gy, gm: gm, gd: gd };
  }
  function j2d(jy, jm, jd) { var r = jalCal(jy); return g2d(r.gy, 3, r.march) + (jm - 1) * 31 - div(jm, 7) * (jm - 7) + jd - 1; }
  function d2j(jdn) {
    var gy = d2g(jdn).gy, jy = gy - 621, r = jalCal(jy), jdn1f = g2d(gy, 3, r.march), jm, jd, k = jdn - jdn1f;
    if (k >= 0) { if (k <= 185) { jm = 1 + div(k, 31); jd = (k % 31) + 1; return { jy: jy, jm: jm, jd: jd }; } k -= 186; }
    else { jy -= 1; k += 179; if (r.leap === 1) k += 1; }
    jm = 7 + div(k, 30); jd = (k % 30) + 1;
    return { jy: jy, jm: jm, jd: jd };
  }
  function monthLen(jy, jm) { return jm <= 6 ? 31 : jm <= 11 ? 30 : (jalCal(jy).leap === 0 ? 30 : 29); }
  function weekdayIdx(jy, jm, jd) { return (j2d(jy, jm, jd) + 2) % 7; } /* 0 = شنبه */
  function today() { var n = new Date(); return d2j(g2d(n.getFullYear(), n.getMonth() + 1, n.getDate())); }

  /* ---- پنجرهٔ شناور مشترک ---- */
  var pop = document.createElement("div");
  pop.className = "pk-pop"; pop.hidden = true; pop.setAttribute("role", "dialog");
  document.body.appendChild(pop);
  var active = null;

  function close() { pop.hidden = true; active = null; }
  function place(input) {
    pop.hidden = false;
    var r = input.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
    var left = Math.min(Math.max(8, r.right - w + window.pageXOffset), document.documentElement.clientWidth - w - 8 + window.pageXOffset);
    var top = r.bottom + window.pageYOffset + 6;
    if (r.bottom + h + 12 > window.innerHeight && r.top > h + 12) top = r.top + window.pageYOffset - h - 6;
    pop.style.left = left + "px"; pop.style.top = top + "px";
  }
  function btn(text, cls, fn) {
    var b = document.createElement("button"); b.type = "button"; b.className = cls || ""; b.textContent = text; b.onclick = function (e) { e.preventDefault(); e.stopPropagation(); fn(); }; return b;
  }
  function fire(input) { input.dispatchEvent(new Event("input", { bubbles: true })); input.dispatchEvent(new Event("change", { bubbles: true })); }

  /* ---- تقویم شمسی ---- */
  function openDate(input) {
    var t = today(), cur = null, m = /^(\d{4})\/(\d{1,2})\/(\d{1,2})$/.exec(en(input.value).trim());
    if (m) cur = { jy: +m[1], jm: +m[2], jd: +m[3] };
    var view = { jy: (cur || t).jy, jm: (cur || t).jm };
    function draw() {
      pop.textContent = ""; pop.className = "pk-pop pk-date";
      var head = document.createElement("div"); head.className = "pk-head";
      head.appendChild(btn("›", "pk-nav", function () { view.jm += 1; if (view.jm > 12) { view.jm = 1; view.jy += 1; } draw(); }));
      var title = document.createElement("b"); title.textContent = MONTHS[view.jm - 1] + " " + fa(view.jy); head.appendChild(title);
      head.appendChild(btn("‹", "pk-nav", function () { view.jm -= 1; if (view.jm < 1) { view.jm = 12; view.jy -= 1; } draw(); }));
      pop.appendChild(head);
      var grid = document.createElement("div"); grid.className = "pk-grid";
      WEEK.forEach(function (w) { var s = document.createElement("span"); s.className = "pk-wd"; s.textContent = w; grid.appendChild(s); });
      var off = weekdayIdx(view.jy, view.jm, 1), len = monthLen(view.jy, view.jm), i;
      for (i = 0; i < off; i += 1) grid.appendChild(document.createElement("span"));
      for (i = 1; i <= len; i += 1) (function (day) {
        var cls = "pk-day" + (cur && cur.jy === view.jy && cur.jm === view.jm && cur.jd === day ? " is-sel" : "") + (t.jy === view.jy && t.jm === view.jm && t.jd === day ? " is-today" : "");
        grid.appendChild(btn(fa(day), cls, function () { input.value = view.jy + "/" + pad(view.jm) + "/" + pad(day); fire(input); close(); }));
      })(i);
      pop.appendChild(grid);
      var foot = document.createElement("div"); foot.className = "pk-foot";
      foot.appendChild(btn("امروز", "pk-link", function () { input.value = t.jy + "/" + pad(t.jm) + "/" + pad(t.jd); fire(input); close(); }));
      if (!input.required) foot.appendChild(btn("پاک کردن", "pk-link", function () { input.value = ""; fire(input); close(); }));
      pop.appendChild(foot);
      place(input);
    }
    active = input; draw();
  }

  function attach(input) {
        input.setAttribute("inputmode", "none"); input.setAttribute("autocomplete", "off"); input.classList.add("pk-input");
    if (!input.placeholder) input.placeholder = "برای انتخاب تاریخ بزنید";
    function open(e) { if (e) e.preventDefault(); if (active === input && !pop.hidden) return close(); openDate(input); }
    input.addEventListener("click", open);
    input.addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === " " || e.key === "ArrowDown") open(e);
      else if (e.key === "Escape") close();
      else if (e.key !== "Tab" && !e.ctrlKey && !e.metaKey && e.key.indexOf("F") !== 0) e.preventDefault();
    });
    input.addEventListener("paste", function (e) { e.preventDefault(); });
  }
  [].slice.call(document.querySelectorAll('[data-picker="date"]')).forEach(attach);
  document.addEventListener("mousedown", function (e) { if (!pop.hidden && !pop.contains(e.target) && !(active && active === e.target)) close(); });
  window.addEventListener("resize", close);
})();
