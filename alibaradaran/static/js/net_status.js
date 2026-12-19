// نوار وضعیت اتصال (قطع/وصل/کند) + ثبت Service Worker برای نمایش صفحهٔ «آفلاین» به‌جای صفحهٔ خطای مرورگر.
(function () {
  "use strict";
  var bar = null, hideT = null;
  function ensure() {
    if (bar) return bar;
    bar = document.createElement("div");
    bar.className = "net-banner"; bar.setAttribute("role", "status"); bar.setAttribute("aria-live", "polite"); bar.hidden = true;
    var span = document.createElement("span"), x = document.createElement("button");
    x.type = "button"; x.className = "net-banner-x"; x.setAttribute("aria-label", "بستن"); x.textContent = "×";
    x.addEventListener("click", hide);
    bar.appendChild(span); bar.appendChild(x); document.body.appendChild(bar); return bar;
  }
  function show(msg, cls, autoHideMs) {
    var b = ensure(); clearTimeout(hideT);
    b.className = "net-banner " + (cls || ""); b.firstChild.textContent = msg; b.hidden = false;
    if (autoHideMs) hideT = setTimeout(hide, autoHideMs);
  }
  function hide() { if (bar) bar.hidden = true; }
  var OFFLINE_MSG = "اینترنت شما قطع است. صفحه را نبندید؛ بعد از وصل شدن دوباره ادامه می‌دهیم. اگر وی‌پی‌ان روشن است، خاموشش کنید.";
  window.addEventListener("offline", function () { show(OFFLINE_MSG, "is-offline"); });
  window.addEventListener("online", function () { show("اتصال برقرار شد ✓", "is-online", 3000); });
  window.addEventListener("app:slow", function () {
    show("اتصال شما کند است. اگر وی‌پی‌ان یا فیلترشکن روشن است خاموش کنید یا به وای‌فای/اینترنت دیگری وصل شوید.", "is-slow", 12000);
  });
  function init() {
    if (!navigator.onLine) show(OFFLINE_MSG, "is-offline");
    var c = navigator.connection, key = "net_slow_seen";
    if (c && (c.saveData || /^(slow-2g|2g)$/.test(c.effectiveType || ""))) {
      try { if (sessionStorage.getItem(key)) return; sessionStorage.setItem(key, "1"); } catch (e) {}
      window.dispatchEvent(new Event("app:slow"));
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
  if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost")) {
    window.addEventListener("load", function () { navigator.serviceWorker.register("/sw.js").catch(function () {}); });
  }
})();
