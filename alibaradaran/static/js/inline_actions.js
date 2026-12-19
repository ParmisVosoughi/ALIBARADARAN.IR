// جایگزین onclick / onsubmit داخل HTML: CSP سایت (default-src 'self') اسکریپت inline را مسدود می‌کند،
// برای همین دکمهٔ «پرینت» و پیام تأیید فرم‌ها کار نمی‌کرد.
//   <button data-print>  ← چاپ صفحه
//   <form data-confirm-submit="متن">  ← قبل از ارسال، پیام تأیید نشان می‌دهد
(function () {
  "use strict";
  document.addEventListener("click", function (event) {
    var btn = event.target.closest ? event.target.closest("[data-print]") : null;
    if (!btn) return;
    event.preventDefault();
    window.print();
  });
  document.addEventListener("submit", function (event) {
    var form = event.target;
    var msg = form && form.getAttribute ? form.getAttribute("data-confirm-submit") : null;
    if (msg && !window.confirm(msg)) event.preventDefault();
  }, true);
})();
