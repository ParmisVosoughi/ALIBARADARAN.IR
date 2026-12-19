// منوی موبایل صفحه معرفی: با کلیک روی هر لینک بسته می‌شود و aria-expanded هماهنگ می‌ماند.
// فایل بیرونی است چون CSP سایت اسکریپت inline را می‌بندد.
(function () {
  "use strict";
  var toggle = document.getElementById("lp-nav-toggle");
  var burger = document.querySelector(".lp-burger");
  var nav = document.getElementById("lp-nav");
  if (!toggle || !burger || !nav) return;

  function sync() { burger.setAttribute("aria-expanded", toggle.checked ? "true" : "false"); }
  toggle.addEventListener("change", sync);
  nav.addEventListener("click", function (e) {
    if (e.target.closest("a")) { toggle.checked = false; sync(); }
  });
  burger.addEventListener("keydown", function (e) {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle.checked = !toggle.checked; sync(); }
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && toggle.checked) { toggle.checked = false; sync(); burger.focus(); }
  });
})();

// بخش‌های کاتالوگ مؤسسه: پنجره سوابق مشاور، فیلتر مشاوران و افتخارآفرینان، شمارنده‌ها.
// بدون JavaScript هم همه محتوا دیده می‌شود (فقط حرکت ثابت می‌ماند و فیلترها پنهان‌اند).
(function () {
  "use strict";
  document.body.classList.add("lp-js");
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // --- پنجره سوابق مشاور
  var dlg = document.getElementById("tm-dialog");
  var data = document.getElementById("tm-data");
  if (dlg && data && typeof dlg.showModal === "function") {
    var img = document.getElementById("tm-dlg-img");
    var nameEl = document.getElementById("tm-dlg-name");
    var roleEl = document.getElementById("tm-dlg-role");
    var listEl = document.getElementById("tm-dlg-list");
    var lastBtn = null;
    document.addEventListener("click", function (e) {
      var btn = e.target.closest(".lp-tm-btn");
      if (!btn) return;
      var art = data.querySelector('article[data-tm="' + btn.getAttribute("data-tm") + '"]');
      if (!art) return;
      lastBtn = btn;
      img.src = art.getAttribute("data-photo");
      img.alt = art.querySelector("h3").textContent + "، مشاور مؤسسه آموزشی برادران اصفهان | دکتر علی برادران";
      nameEl.textContent = art.querySelector("h3").textContent;
      img.alt = nameEl.textContent + "، " + art.querySelector(".lp-dlg-role").textContent + " مؤسسه آموزشی برادران (آکادمی برادران) اصفهان";
      roleEl.textContent = art.querySelector(".lp-dlg-role").textContent;
      listEl.innerHTML = art.querySelector("ul").innerHTML;
      dlg.showModal();
    });
    document.getElementById("tm-close").addEventListener("click", function () { dlg.close(); });
    dlg.addEventListener("click", function (e) { if (e.target === dlg) dlg.close(); });
    dlg.addEventListener("close", function () { if (lastBtn) lastBtn.focus(); });
  }

  // --- فیلتر گروه + «نمایش همه» (مشاوران و افتخارآفرینان)
  function setupFilter(o) {
    var grid = document.getElementById(o.grid);
    var chips = document.querySelectorAll(o.chips);
    var more = document.getElementById(o.more);
    if (!grid || !chips.length || !more) return;
    var group = "all", expanded = false;
    var items = Array.prototype.slice.call(grid.children);
    var fa = function (n) { return Number(n).toLocaleString("fa-IR"); };
    function render() {
      var shown = 0, matched = 0;
      items.forEach(function (li) {
        var ok = group === "all" || li.getAttribute("data-g") === group;
        if (ok) matched++;
        var vis = ok && (expanded || shown < o.limit);
        if (vis) shown++;
        var wasHidden = li.hidden;
        li.hidden = !vis;
        li.classList.remove("is-in");
        if (vis && wasHidden && !reduce) { void li.offsetWidth; li.classList.add("is-in"); }
      });
      if (matched > o.limit) { more.hidden = false; more.textContent = expanded ? "نمایش کمتر" : o.label; }
      else { more.hidden = true; }
    }
    chips.forEach(function (c) {
      c.addEventListener("click", function () {
        group = c.getAttribute("data-g"); expanded = false;
        chips.forEach(function (x) { var on = x === c; x.classList.toggle("is-on", on); x.setAttribute("aria-pressed", on ? "true" : "false"); });
        render();
      });
    });
    more.addEventListener("click", function () { expanded = !expanded; render(); });
    render();
  }
  setupFilter({ grid: "honor-grid", chips: "#honor-filters .lp-fchip", more: "honor-more", limit: 12, label: "نمایش همه" });

  // --- کاروسل استوانه‌ای قبولی‌ها (بیشتر قبولی‌ها): شعاع از تعداد و عرض کارت محاسبه می‌شود
  var cyl = document.getElementById("honor-cyl"), ct = document.getElementById("cyl-toggle");
  if (cyl) {
    var cn = Number(cyl.getAttribute("data-n")) || 0;
    var sizeCyl = function () {
      var w = parseFloat(getComputedStyle(cyl).getPropertyValue("--w")) || 170;
      var r = (w * 1.12) / 2 / Math.tan(Math.PI / Math.max(cn, 3));
      cyl.style.setProperty("--n", cn);
      cyl.style.setProperty("--r", Math.round(r) + "px");
      cyl.style.setProperty("--dur", Math.max(60, Math.round(cn * 1.15)) + "s");
    };
    Array.prototype.forEach.call(cyl.querySelectorAll(".lp-cyl-card"), function (el, i) { el.style.setProperty("--i", i); });
    sizeCyl();
    window.addEventListener("resize", sizeCyl);
    if (ct) {
      ct.hidden = false;
      var setCyl = function (paused) {
        cyl.classList.toggle("is-paused", paused);
        ct.setAttribute("aria-pressed", paused ? "true" : "false");
        ct.textContent = paused ? "ادامه چرخش" : "توقف چرخش";
      };
      if (reduce) setCyl(true);
      ct.addEventListener("click", function () { setCyl(!cyl.classList.contains("is-paused")); });
    }
  }

  // --- توقف و ادامه حرکت مشاوران
  var marq = document.getElementById("team-marq"), tg = document.getElementById("team-toggle");
  if (marq && tg) {
    tg.addEventListener("click", function () {
      var paused = marq.classList.toggle("is-paused");
      tg.setAttribute("aria-pressed", paused ? "true" : "false");
      tg.textContent = paused ? "ادامه حرکت" : "توقف حرکت";
    });
  }

  // --- حرکت خودکار مشاوران با قابلیت کشیدن (انگشت/ماوس).
  // اسکرول صفحه حرکت را متوقف نمی‌کند؛ فقط ماوسِ روی نوار یا دکمه‌ی «توقف حرکت» آن را نگه می‌دارد.
  if (marq && !reduce) {
    var rows = [];
    marq.querySelectorAll(".lp-marq").forEach(function (row) {
      var track = row.querySelector(".lp-marq-track");
      if (!track) return;
      rows.push({ row: row, track: track, dir: row.classList.contains("lp-marq--b") ? -1 : 1,
                  period: row.classList.contains("lp-marq--b") ? 84 : 70, t: 0, half: 0 });
    });
    if (rows.length) {
      marq.classList.add("is-js");
      var hoverPause = false, last = 0;
      var measure = function () { rows.forEach(function (r) { r.half = r.track.scrollWidth / 2; }); };
      var wrap = function (r) { if (r.half > 0) r.t = ((r.t % r.half) + r.half) % r.half; };
      var paint = function (r) { r.track.style.transform = "translate3d(" + r.t + "px,0,0)"; };
      measure();
      window.addEventListener("resize", measure);
      window.addEventListener("load", measure);
      rows.forEach(function (r) {
        var down = false, moved = false, sx = 0, st = 0, id = null;
        r.row.addEventListener("pointerdown", function (e) {
          if (e.pointerType === "mouse" && e.button !== 0) return;
          down = true; moved = false; sx = e.clientX; st = r.t; id = e.pointerId;
        });
        r.row.addEventListener("pointermove", function (e) {
          if (!down || e.pointerId !== id) return;
          var dx = e.clientX - sx;
          if (!moved && Math.abs(dx) > 6) { moved = true; r.row.classList.add("is-drag"); try { r.row.setPointerCapture(id); } catch (_) {} }
          if (moved) { r.t = st + dx; wrap(r); paint(r); }
        });
        var end = function (e) {
          if (!down || (e && e.pointerId !== id)) return;
          down = false; r.row.classList.remove("is-drag");
          try { r.row.releasePointerCapture(id); } catch (_) {}
        };
        r.row.addEventListener("pointerup", end);
        r.row.addEventListener("pointercancel", end);
        // اگر کاربر کشیده، کلیک آخرِ کشیدن نباید پنجره‌ی مشاور را باز کند
        r.row.addEventListener("click", function (e) { if (moved) { e.preventDefault(); e.stopPropagation(); moved = false; } }, true);
        r.row.addEventListener("pointerenter", function (e) { if (e.pointerType === "mouse") hoverPause = true; });
        r.row.addEventListener("pointerleave", function (e) { if (e.pointerType === "mouse") hoverPause = false; });
        r.isDragging = function () { return down && moved; };
      });
      var frame = function (now) {
        var dt = last ? Math.min(now - last, 64) / 1000 : 0; last = now;
        var stopped = marq.classList.contains("is-paused") || hoverPause || document.hidden;
        rows.forEach(function (r) {
          if (!stopped && !r.isDragging() && r.half > 0) { r.t += r.dir * (r.half / r.period) * dt; wrap(r); }
          paint(r);
        });
        requestAnimationFrame(frame);
      };
      requestAnimationFrame(frame);
    }
  }

  // --- ظاهر شدن آرام بخش‌ها هنگام اسکرول + نوار پیشرفت
  var rvSel = ".lp-sec-head, .lp-team-head, .lp-duo > div > h2, .lp-tags li, .lp-feats li, .lp-faq details, .lp-cta-in, .lp-marq-wrap, .lp-stats li, .lp-honor-more, .lp-filters, .lp-steps li, .lp-bento li, .lp-why, .lp-contact-card, .lp-about-copy";
  var rvEls = document.querySelectorAll(rvSel);
  if (!reduce && "IntersectionObserver" in window) {
    var ioReveal = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        if (!e.isIntersecting) return;
        var el = e.target; el.classList.add("is-vis"); ioReveal.unobserve(el);
        setTimeout(function () { el.classList.add("lp-done"); }, 1400);
      });
    }, { threshold: 0.12, rootMargin: "0px 0px -6% 0px" });
    rvEls.forEach(function (el) { el.classList.add("lp-rv"); ioReveal.observe(el); });
  }
  var bar = document.getElementById("lp-progress");
  if (bar) {
    var barTick = false;
    var upd = function () {
      var h = document.documentElement.scrollHeight - window.innerHeight;
      bar.style.transform = "scaleX(" + (h > 0 ? Math.min(1, window.scrollY / h) : 0) + ")";
      barTick = false;
    };
    window.addEventListener("scroll", function () { if (!barTick) { barTick = true; requestAnimationFrame(upd); } }, { passive: true });
    upd();
  }

  // --- شمارنده آمار: وقتی بخش دیده شد از صفر بالا می‌رود
  var counters = document.querySelectorAll(".js-count");
  if (counters.length && "IntersectionObserver" in window && !reduce) {
    var ioCount = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        ioCount.unobserve(en.target);
        var el = en.target, to = parseInt(el.getAttribute("data-to"), 10), t0 = null, dur = 1400;
        function step(t) {
          if (t0 === null) t0 = t;
          var p = Math.min((t - t0) / dur, 1), e = 1 - Math.pow(1 - p, 3);
          el.textContent = Math.round(to * e).toLocaleString("fa-IR");
          if (p < 1) requestAnimationFrame(step);
        }
        requestAnimationFrame(step);
      });
    }, { threshold: .4 });
    counters.forEach(function (c) { ioCount.observe(c); });
  }
})();

// هایلایت لینک بخش فعال در هدر (فقط لینک‌های درون‌صفحه‌ای)
(function () {
  "use strict";
  if (!("IntersectionObserver" in window)) return;
  var links = Array.prototype.slice.call(document.querySelectorAll('#lp-nav a[href^="#"]'));
  if (!links.length) return;
  var map = {};
  links.forEach(function (a) {
    var el = document.getElementById(a.getAttribute("href").slice(1));
    if (el) map[el.id] = a;
  });
  var ids = Object.keys(map);
  if (!ids.length) return;
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (en) {
      if (!en.isIntersecting) return;
      links.forEach(function (a) { a.classList.remove("is-current"); a.removeAttribute("aria-current"); });
      var a = map[en.target.id];
      if (a) { a.classList.add("is-current"); a.setAttribute("aria-current", "true"); }
    });
  }, { rootMargin: "-30% 0px -60% 0px" });
  ids.forEach(function (id) { io.observe(document.getElementById(id)); });
})();
