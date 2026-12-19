// بعد از ثبت هر فرم (افزودن برنامه، تیک‌زدن، حذف، ثبت آزمون و ...) سرور کاربر را به همان صفحه
// برمی‌گرداند و مرورگر صفحه را از بالا باز می‌کند. این فایل جای اسکرول را قبل از ارسال ذخیره می‌کند
// و اگر کاربر به همان صفحه برگشت، دقیقاً همان‌جا قرار می‌دهد.
// (فایل جدا چون CSP سایت اسکریپت inline را مسدود می‌کند.)
(function () {
  "use strict";
  var KEY = "keep_scroll_v1";
  var MAX_AGE_MS = 20000;

  function save() {
    try {
      sessionStorage.setItem(KEY, JSON.stringify({ p: location.pathname, y: Math.round(window.scrollY), t: Date.now() }));
    } catch (e) { /* حالت خصوصی مرورگر */ }
  }

  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!form || event.defaultPrevented || form.hasAttribute("data-no-keep-scroll")) return;
    if ((form.method || "get").toLowerCase() !== "post") return;
    if (form.target && form.target !== "_self") return;
    save();
  });

  function restore() {
    var raw;
    try { raw = sessionStorage.getItem(KEY); } catch (e) { return; }
    if (!raw) return;
    var data;
    try { data = JSON.parse(raw); } catch (e) { data = null; }
    if (!data || data.p !== location.pathname || Date.now() - data.t > MAX_AGE_MS) {
      try { sessionStorage.removeItem(KEY); } catch (e) {}
      return;
    }
    try { sessionStorage.removeItem(KEY); } catch (e) {}
    if ("scrollRestoration" in history) history.scrollRestoration = "manual";
    var go = function () { window.scrollTo(0, data.y); };
    go();
    // بعد از لود عکس‌ها و فونت‌ها ارتفاع صفحه عوض می‌شود؛ یک بار دیگر تنظیم می‌کنیم.
    window.addEventListener("load", go);
    setTimeout(go, 250);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", restore);
  else restore();
})();
