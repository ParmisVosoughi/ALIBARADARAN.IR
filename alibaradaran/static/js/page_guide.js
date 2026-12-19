// راهنمای آموزشی صفحه: اگر مدیر برای این صفحه آموزشی نوشته باشد، بار اول به‌صورت مرحله‌به‌مرحله نمایش داده می‌شود
// و بعداً با دکمهٔ «؟» دوباره باز می‌شود. متن‌ها فقط با textContent درج می‌شوند (بدون HTML)، و چون CSP سایت
// style inline را نمی‌پذیرد، موقعیت‌ها از طریق CSSOM (element.style) تنظیم می‌شوند.
(function () {
  "use strict";
  var footer = document.getElementById("app-footer");
  if (!footer) return;
  // حالت «انتخاب از روی صفحه» (از فرم مدیر باز می‌شود): فقط یک انتخابگر نشان می‌دهد، نه راهنما
  var pickParam = location.search.match(/[?&]pg_pick=([\w-]{1,40})/);
  if (pickParam && window.opener) { pickMode(pickParam[1]); return; }
  var csrf = footer.getAttribute("data-heartbeat-csrf") || "";
  var guides = [];
  var helpBtn = null, menu = null;
  var state = null; // {guide, i, root, spot, card, opener, target, onKey, onMove}

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function faNum(n) { return String(n).replace(/\d/g, function (d) { return "۰۱۲۳۴۵۶۷۸۹"[d]; }); }

  function markSeen(g) {
    if (!g || g.seen) return;
    g.seen = true;
    var fd = new FormData();
    fd.append("csrf_token", csrf);
    fetch("/guide-api/" + g.id + "/seen", { method: "POST", body: fd, credentials: "same-origin" }).catch(function () {});
  }

  function renderBody(box, text) {
    box.textContent = "";
    var list = null;
    String(text || "").split(/\r?\n/).forEach(function (raw) {
      var line = raw.trim();
      if (!line) { list = null; return; }
      var m = line.match(/^[-•]\s+(.*)$/);
      if (m) {
        if (!list) { list = el("ul", "pg-list"); box.appendChild(list); }
        list.appendChild(el("li", "", m[1]));
      } else {
        list = null;
        box.appendChild(el("p", "", line));
      }
    });
  }

  function findTarget(sel) {
    if (!sel) return null;
    try {
      var n = document.querySelector(sel);
      if (!n) return null;
      var r = n.getBoundingClientRect();
      return r.width > 0 && r.height > 0 ? n : null;
    } catch (e) { return null; }
  }

  var GAP = 14, MARGIN = 10;

  function placeSpot() {
    if (!state || !state.spot) return;
    var t = state.target;
    if (!t) { state.spot.hidden = true; return; }
    var r = t.getBoundingClientRect(), pad = 6;
    state.spot.hidden = false;
    state.spot.style.top = Math.max(0, r.top - pad) + "px";
    state.spot.style.left = Math.max(0, r.left - pad) + "px";
    state.spot.style.width = (r.width + pad * 2) + "px";
    state.spot.style.height = (r.height + pad * 2) + "px";
  }

  // کادر آموزش را کنار بخش انتخاب‌شده می‌گذارد (پایین، بالا، چپ یا راست — هرجا جا باشد) و فلشش را به مرکز آن می‌گیرد.
  function placeCard() {
    if (!state) return;
    var card = state.card, t = state.target;
    card.classList.remove("pg-card--pop", "pg-card--dock", "pg-pos-bottom", "pg-pos-top", "pg-pos-left", "pg-pos-right");
    if (!t) { state.arrow.hidden = true; return; }
    var r = t.getBoundingClientRect(), vw = window.innerWidth, vh = window.innerHeight;
    card.classList.add("pg-card--pop");
    var cw = card.offsetWidth, ch = card.offsetHeight;
    var room = { bottom: vh - r.bottom - GAP - MARGIN, top: r.top - GAP - MARGIN,
                 left: r.left - GAP - MARGIN, right: vw - r.right - GAP - MARGIN };
    var pos = null;
    if (room.bottom >= ch) pos = "bottom";
    else if (room.top >= ch) pos = "top";
    else if (room.left >= cw) pos = "left";
    else if (room.right >= cw) pos = "right";
    if (!pos) { // جایی کنارش نیست (بخش خیلی بزرگ): کادر پایین صفحه می‌نشیند
      card.classList.remove("pg-card--pop"); card.classList.add("pg-card--dock"); state.arrow.hidden = true; return;
    }
    var top, left, ax, ay;
    if (pos === "bottom" || pos === "top") {
      left = Math.min(Math.max(MARGIN, r.left + r.width / 2 - cw / 2), vw - cw - MARGIN);
      top = pos === "bottom" ? r.bottom + GAP : r.top - GAP - ch;
      ax = Math.min(Math.max(18, r.left + r.width / 2 - left), cw - 18);
    } else {
      top = Math.min(Math.max(MARGIN, r.top + r.height / 2 - ch / 2), vh - ch - MARGIN);
      left = pos === "right" ? r.right + GAP : r.left - GAP - cw;
      ay = Math.min(Math.max(18, r.top + r.height / 2 - top), ch - 18);
    }
    card.style.top = top + "px";
    card.style.left = left + "px";
    card.classList.add("pg-pos-" + pos);
    state.arrow.hidden = false;
    if (ax != null) { state.arrow.style.left = ax + "px"; state.arrow.style.top = ""; }
    else { state.arrow.style.top = ay + "px"; state.arrow.style.left = ""; }
  }

  function reposition() { placeSpot(); placeCard(); }

  function showStep() {
    var g = state.guide, step = g.steps[state.i], total = g.steps.length;
    state.target = findTarget(step.target);
    state.root.classList.toggle("pg-has-target", !!state.target);
    state.count.textContent = "مرحلهٔ " + faNum(state.i + 1) + " از " + faNum(total);
    state.title.textContent = step.title || g.title;
    renderBody(state.body, step.body);
    state.dots.textContent = "";
    for (var k = 0; k < total; k++) state.dots.appendChild(el("i", k === state.i ? "is-on" : ""));
    state.prev.hidden = state.i === 0;
    state.next.textContent = state.i === total - 1 ? "فهمیدم" : "بعدی";
    state.skip.hidden = state.i === total - 1;
    if (state.target) state.target.scrollIntoView({ block: "center", inline: "nearest" });
    reposition();
    setTimeout(reposition, 120); // بعد از پایان اسکرول / تغییر اندازهٔ کادر
    state.next.focus();
  }

  function close() {
    if (!state) return;
    markSeen(state.guide);
    document.removeEventListener("keydown", state.onKey, true);
    window.removeEventListener("resize", state.onMove);
    window.removeEventListener("scroll", state.onMove, true);
    state.root.remove();
    var opener = state.opener;
    state = null;
    if (opener && document.body.contains(opener)) opener.focus();
  }

  function open(g) {
    if (state || !g || !g.steps.length) return;
    closeMenu();
    var root = el("div", "pg-root");
    var dim = el("div", "pg-dim");
    var spot = el("div", "pg-spot"); spot.hidden = true;
    var card = el("div", "pg-card");
    var arrow = el("span", "pg-arrow"); arrow.hidden = true;
    card.setAttribute("role", "dialog");
    card.setAttribute("aria-modal", "true");
    card.setAttribute("aria-label", g.title);
    var head = el("div", "pg-head");
    var count = el("span", "pg-count");
    var x = el("button", "pg-x", "×"); x.type = "button"; x.setAttribute("aria-label", "بستن راهنما");
    head.appendChild(count); head.appendChild(x);
    var title = el("h3", "pg-title");
    var body = el("div", "pg-body");
    var dots = el("div", "pg-dots");
    var foot = el("div", "pg-foot");
    var skip = el("button", "pg-btn pg-btn--ghost", "رد کردن"); skip.type = "button";
    var prev = el("button", "pg-btn pg-btn--ghost", "قبلی"); prev.type = "button";
    var next = el("button", "pg-btn pg-btn--main", "بعدی"); next.type = "button";
    foot.appendChild(skip); foot.appendChild(prev); foot.appendChild(next);
    card.appendChild(arrow); card.appendChild(head); card.appendChild(title); card.appendChild(body); card.appendChild(dots); card.appendChild(foot);
    root.appendChild(dim); root.appendChild(spot); root.appendChild(card);
    document.body.appendChild(root);

    state = { guide: g, i: 0, root: root, spot: spot, card: card, arrow: arrow, count: count, title: title, body: body, dots: dots,
              prev: prev, next: next, skip: skip, opener: document.activeElement, target: null };
    state.onMove = function () { reposition(); };
    state.onKey = function (e) {
      if (e.key === "Escape") { e.preventDefault(); close(); return; }
      if (e.key === "Tab") {
        var f = Array.prototype.filter.call(card.querySelectorAll("button"), function (b) { return !b.hidden && !b.disabled; });
        if (!f.length) return;
        var first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener("keydown", state.onKey, true);
    window.addEventListener("resize", state.onMove);
    window.addEventListener("scroll", state.onMove, true);
    x.addEventListener("click", close);
    skip.addEventListener("click", close);
    prev.addEventListener("click", function () { if (state.i > 0) { state.i--; showStep(); } });
    next.addEventListener("click", function () {
      if (state.i < g.steps.length - 1) { state.i++; showStep(); } else { close(); }
    });
    showStep();
  }


  // ---------------------------------------------------------------- انتخاب از روی صفحه (برای مدیر)
  function cssEsc(v) { return window.CSS && CSS.escape ? CSS.escape(v) : String(v).replace(/[^\w-]/g, "\\$&"); }
  function unique(sel, node) {
    try { var f = document.querySelectorAll(sel); return f.length === 1 && f[0] === node; } catch (e) { return false; }
  }
  function stableClasses(node) {
    return Array.prototype.filter.call(node.classList || [], function (c) {
      return c && !/^(is-|has-|active|open|hover|focus|pg-)/.test(c) && !/\d{3,}/.test(c);
    });
  }
  function buildSelector(node) {
    var tag = node.tagName.toLowerCase(), s;
    if (node.id && unique("#" + cssEsc(node.id), node)) return "#" + cssEsc(node.id);
    var attrs = ["data-testid", "aria-label", "title", "name", "href"];
    for (var i = 0; i < attrs.length; i++) {
      var v = node.getAttribute(attrs[i]);
      if (v && v.length < 70) { s = tag + "[" + attrs[i] + '="' + v.replace(/(["\\])/g, "\\$1") + '"]'; if (unique(s, node)) return s; }
    }
    var cls = stableClasses(node);
    if (cls.length) { s = tag + "." + cls.map(cssEsc).join("."); if (unique(s, node)) return s; }
    // مسیر از نزدیک‌ترین والدی که شناسه یا کلاس پایدار دارد
    var parts = [], cur = node;
    for (var depth = 0; cur && cur.nodeType === 1 && cur !== document.body && depth < 6; depth++) {
      var seg = cur.tagName.toLowerCase();
      if (cur.id) { parts.unshift("#" + cssEsc(cur.id)); break; }
      var c2 = stableClasses(cur);
      if (c2.length) seg += "." + cssEsc(c2[0]);
      var sib = cur.parentElement ? Array.prototype.filter.call(cur.parentElement.children, function (x) { return x.tagName === cur.tagName; }) : [];
      if (sib.length > 1) seg += ":nth-of-type(" + (sib.indexOf(cur) + 1) + ")";
      parts.unshift(seg);
      s = parts.join(" > ");
      if (unique(s, node)) return s;
      cur = cur.parentElement;
    }
    return parts.join(" > ") || tag;
  }

  function pickMode(token) {
    var bar = el("div", "pg-pick-bar");
    var msg = el("span", "pg-pick-msg", "روی دکمه یا آیکونی که می‌خواهید راهنما کنارش باز شود کلیک کنید.");
    var code = el("code", "pg-pick-code"); code.setAttribute("dir", "ltr");
    var ok = el("button", "pg-btn pg-btn--main", "تأیید و بازگشت"); ok.type = "button"; ok.hidden = true;
    var cancel = el("button", "pg-btn pg-btn--ghost", "لغو"); cancel.type = "button";
    var flip = el("button", "pg-btn pg-btn--ghost", "↕ جابه‌جایی کادر"); flip.type = "button";
    flip.title = "اگر این کادر روی دکمهٔ موردنظر افتاده، آن را به بالا/پایین ببرید";
    var row = el("div", "pg-pick-row");
    row.appendChild(ok); row.appendChild(flip); row.appendChild(cancel);
    bar.appendChild(msg); bar.appendChild(code); bar.appendChild(row);
    flip.addEventListener("click", function () { bar.classList.toggle("pg-pick-bar--top"); });
    document.body.appendChild(bar);
    document.documentElement.classList.add("pg-picking");
    var hover = null, chosen = null, selector = "";
    function mark(node, cls) { if (node && node.classList) node.classList.add(cls); }
    function unmark(node, cls) { if (node && node.classList) node.classList.remove(cls); }
    document.addEventListener("mouseover", function (e) {
      if (bar.contains(e.target)) return;
      unmark(hover, "pg-pick-hover"); hover = e.target; mark(hover, "pg-pick-hover");
    }, true);
    document.addEventListener("click", function (e) {
      if (bar.contains(e.target)) return;
      e.preventDefault(); e.stopPropagation();
      unmark(chosen, "pg-pick-chosen"); unmark(hover, "pg-pick-hover");
      var n = e.target;
      if (n.closest) n = n.closest("a,button,[role=button],input,select,summary,label") || n.closest("svg") || n;
      chosen = n; mark(chosen, "pg-pick-chosen");
      selector = buildSelector(chosen).slice(0, 190);
      code.textContent = selector; ok.hidden = false;
      msg.textContent = "بخش انتخاب‌شد. اگر درست است تأیید کنید، وگرنه دوباره کلیک کنید:";
    }, true);
    ok.addEventListener("click", function () {
      try { window.opener.postMessage({ type: "pg-pick", token: token, selector: selector }, location.origin); } catch (e) {}
      window.close();
    });
    cancel.addEventListener("click", function () { window.close(); });
  }

  function closeMenu() { if (menu) { menu.remove(); menu = null; if (helpBtn) helpBtn.setAttribute("aria-expanded", "false"); } }

  function openMenu() {
    closeMenu();
    menu = el("div", "pg-menu");
    menu.setAttribute("role", "menu");
    guides.forEach(function (g) {
      var b = el("button", "pg-menu-item", g.title); b.type = "button"; b.setAttribute("role", "menuitem");
      b.addEventListener("click", function () { open(g); });
      menu.appendChild(b);
    });
    document.body.appendChild(menu);
    helpBtn.setAttribute("aria-expanded", "true");
  }

  function addHelpButton() {
    helpBtn = el("button", "pg-help", "؟");
    helpBtn.type = "button";
    helpBtn.title = "راهنمای این صفحه";
    helpBtn.setAttribute("aria-label", "راهنمای این صفحه");
    helpBtn.setAttribute("aria-haspopup", "true");
    helpBtn.setAttribute("aria-expanded", "false");
    helpBtn.addEventListener("click", function () {
      if (guides.length === 1) { open(guides[0]); }
      else if (menu) { closeMenu(); } else { openMenu(); }
    });
    document.addEventListener("click", function (e) {
      if (menu && !menu.contains(e.target) && e.target !== helpBtn) closeMenu();
    });
    document.body.appendChild(helpBtn);
  }

  function start() {
    fetch("/guide-api/page?path=" + encodeURIComponent(location.pathname), {
      credentials: "same-origin", headers: { Accept: "application/json" }
    }).then(function (r) { return r.ok ? r.json() : null; }).then(function (data) {
      if (!data || !data.guides || !data.guides.length) return;
      guides = data.guides;
      addHelpButton();
      var first = guides.filter(function (g) { return g.auto && !g.seen; })[0];
      if (first) setTimeout(function () { open(first); }, 500);
    }).catch(function () {});
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
