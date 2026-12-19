// جلوگیری از ثبت دوباره با دوبار کلیک/ضربهٔ سریع روی دکمهٔ ارسال (دو بار ثبت‌نام، دو بار ثبت آزمون و ...).
(function () {
  "use strict";
  var LOCK_MS = 12000;
  function unlock(form) {
    delete form.dataset.submitting;
    form.removeAttribute("aria-busy");
    form.querySelectorAll("[data-guard-locked]").forEach(function (b) { b.disabled = false; b.removeAttribute("data-guard-locked"); });
  }
  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (!form || !form.tagName || form.tagName !== "FORM" || form.hasAttribute("data-no-guard")) return;
    if ((form.method || "get").toLowerCase() !== "post") return;
    if (form.dataset.submitting) { e.preventDefault(); return; }
    setTimeout(function () {
      if (e.defaultPrevented) return;
      form.dataset.submitting = "1"; form.setAttribute("aria-busy", "true");
      form.querySelectorAll('button[type="submit"],button:not([type]),input[type="submit"]').forEach(function (b) {
        if (!b.disabled) { b.disabled = true; b.setAttribute("data-guard-locked", "1"); }
      });
      setTimeout(function () { unlock(form); }, LOCK_MS);
    }, 0);
  });
  window.addEventListener("pageshow", function () {
    document.querySelectorAll("form[data-submitting]").forEach(unlock);
  });
})();
