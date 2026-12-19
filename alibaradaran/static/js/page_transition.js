// Shows a brief "در حال انتقال..." overlay whenever the user clicks something
// that leaves the current page (a link, or a form submit) so navigation
// never feels like a dead click. Lives in its own external file -- like
// user_search.js -- because the site's CSP is "default-src 'self'" with no
// 'unsafe-inline' for scripts, so an inline <script> would be silently
// blocked by the browser.
(function () {
  "use strict";

  var OVERLAY_ID = "page-transition-overlay";
  var SAFETY_TIMEOUT_MS = 30000; // never leave the user stuck if something goes wrong
  var SHOW_DELAY_MS = 300; // ناوبری سریع اورلی نمی‌پراند
  var SLOW_MS = 8000;
  var DOWNLOAD_HIDE_MS = 1200; // export links don't navigate away, so auto-hide

  var overlay = null;
  var textEl = null;
  var safetyTimer = null, showTimer = null, slowTimer = null, slowEl = null, closeEl = null;

  function ready(fn) {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", fn);
    } else {
      fn();
    }
  }

  function ensureSlowUi() {
    if (slowEl || !overlay) return;
    var box = overlay.querySelector(".page-transition-box") || overlay;
    slowEl = document.createElement("div"); slowEl.className = "page-transition-slow";
    slowEl.textContent = "اتصال شما کند است. اگر وی‌پی‌ان یا فیلترشکن روشن است خاموش کنید یا اینترنت دیگری امتحان کنید؛ ما همچنان منتظر پاسخ سرور هستیم.";
    closeEl = document.createElement("button"); closeEl.type = "button"; closeEl.className = "page-transition-close"; closeEl.textContent = "بستن این پیام";
    closeEl.addEventListener("click", hide);
    box.appendChild(slowEl); box.appendChild(closeEl);
  }

  function show(message) {
    if (!overlay) return;
    if (textEl && message) textEl.textContent = message;
    clearTimeout(showTimer); clearTimeout(slowTimer); clearTimeout(safetyTimer);
    showTimer = setTimeout(function () {
      overlay.classList.add("is-visible");
      overlay.setAttribute("aria-hidden", "false");
    }, SHOW_DELAY_MS);
    slowTimer = setTimeout(function () {
      ensureSlowUi(); overlay.classList.add("is-visible", "is-slow");
      try { window.dispatchEvent(new Event("app:slow")); } catch (e) {}
    }, SLOW_MS);
    safetyTimer = setTimeout(hide, SAFETY_TIMEOUT_MS);
  }

  function hide() {
    if (!overlay) return;
    overlay.classList.remove("is-visible", "is-slow");
    overlay.setAttribute("aria-hidden", "true");
    clearTimeout(showTimer); clearTimeout(slowTimer); clearTimeout(safetyTimer);
  }

  function isModifiedClick(event) {
    return event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey;
  }

  function isDownloadLink(href) {
    return /\.(xlsx|pdf|csv|zip)(\?|$)/.test(href) || /[?&](dl|download|export)=/.test(href) || /\/export(\/|\?|$)/.test(href);
  }

  function shouldSkipLink(link) {
    if (link.hasAttribute("data-no-transition")) return true;
    if (link.target && link.target !== "" && link.target !== "_self") return true;
    if (link.hasAttribute("download")) return true;
    var href = link.getAttribute("href") || "";
    if (href === "" || href.charAt(0) === "#") return true;
    if (/^(javascript:|mailto:|tel:)/i.test(href)) return true;
    return false;
  }

  function onClick(event) {
    if (isModifiedClick(event)) return;
    var link = event.target.closest ? event.target.closest("a[href]") : null;
    if (!link || shouldSkipLink(link)) return;
    var href = link.getAttribute("href") || "";
    if (isDownloadLink(href)) {
      show("در حال آماده‌سازی فایل...");
      setTimeout(hide, DOWNLOAD_HIDE_MS);
      return;
    }
    show("در حال انتقال...");
  }

  function onSubmit(event) {
    var form = event.target;
    if (event.defaultPrevented || !form || form.hasAttribute("data-no-transition")) return;
    show("در حال ارسال...");
  }

  ready(function () {
    overlay = document.getElementById(OVERLAY_ID);
    if (!overlay) return;
    textEl = overlay.querySelector(".page-transition-text");

    document.addEventListener("click", onClick);
    document.addEventListener("submit", onSubmit);

    // Back/forward (bfcache) navigation: the old page can reappear with the
    // overlay still visible, so always hide it once a page is actually shown.
    window.addEventListener("pageshow", hide);
  });
})();
