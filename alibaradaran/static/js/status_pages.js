// صفحات وضعیت (آفلاین/کندی/خطا): تلاش دوباره، تلاش خودکار با برگشت اینترنت یا شمارش معکوس.
(function () {
  "use strict";
  var card = document.querySelector(".stp-card"), btn = document.getElementById("stp-retry"), st = document.getElementById("stp-status");
  if (!card) return;
  var secs = parseInt(card.getAttribute("data-auto-retry") || "0", 10), timer = null;
  function say(t) { if (st) st.textContent = t; }
  function retry() {
    if (btn) btn.disabled = true; say("در حال تلاش دوباره...");
    var u = new URL(location.href); if (u.pathname === "/offline") { location.href = "/"; return; }
    location.reload();
  }
  if (btn) btn.addEventListener("click", retry);
  window.addEventListener("online", function () { say("اتصال برقرار شد؛ در حال بارگذاری..."); setTimeout(retry, 600); });
  if (!navigator.onLine) say("دستگاه شما به اینترنت وصل نیست.");
  if (secs > 0) {
    var left = secs;
    timer = setInterval(function () {
      left -= 1; say("تلاش خودکار بعدی تا " + left.toLocaleString("fa-IR") + " ثانیه دیگر...");
      if (left <= 0) { clearInterval(timer); retry(); }
    }, 1000);
  }
})();
