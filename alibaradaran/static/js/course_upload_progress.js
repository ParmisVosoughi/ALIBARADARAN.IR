(function () {
  "use strict";
  var form = document.getElementById("crs-vform");
  var fileInput = document.getElementById("crs-file");
  if (!form || !fileInput || !window.XMLHttpRequest || !window.FormData) return;

  var box = document.getElementById("crs-up");
  var bar = document.getElementById("crs-up-bar");
  var pct = document.getElementById("crs-up-pct");
  var info = document.getElementById("crs-up-info");
  var cancelBtn = document.getElementById("crs-up-cancel");
  var submitBtn = form.querySelector('button[type="submit"]');
  var MAX = parseInt(form.getAttribute("data-max-bytes") || "0", 10);
  var xhr = null;

  function fa(n) { return String(n).replace(/\d/g, function (d) { return "۰۱۲۳۴۵۶۷۸۹"[d]; }); }
  function mb(b) { return fa((b / 1048576).toFixed(1)); }
  function dur(s) {
    s = Math.max(0, Math.round(s));
    var m = Math.floor(s / 60), r = s % 60;
    return m ? fa(m) + " دقیقه و " + fa(r) + " ثانیه" : fa(r) + " ثانیه";
  }

  function setBusy(busy) {
    if (submitBtn) { submitBtn.disabled = busy; }
    box.hidden = !busy;
  }

  function onBeforeUnload(e) { e.preventDefault(); e.returnValue = ""; }

  form.addEventListener("submit", function (ev) {
    var f = fileInput.files && fileInput.files[0];
    if (!f) return;                       // بدون فایل جدید: ارسال عادی فرم
    if (MAX && f.size > MAX) {
      ev.preventDefault();
      alert("حجم ویدیو (" + mb(f.size) + " مگابایت) بیشتر از حد مجاز (" + mb(MAX) + " مگابایت) است.");
      return;
    }
    ev.preventDefault();
    if (typeof form.reportValidity === "function" && !form.reportValidity()) return;

    xhr = new XMLHttpRequest();
    var started = Date.now();
    bar.value = 0; pct.textContent = "۰٪";
    info.textContent = "در حال آماده‌سازی…";
    setBusy(true);
    window.addEventListener("beforeunload", onBeforeUnload);

    xhr.upload.addEventListener("progress", function (e) {
      if (!e.lengthComputable) return;
      var p = Math.floor((e.loaded / e.total) * 100);
      bar.value = p; pct.textContent = fa(p) + "٪";
      var secs = (Date.now() - started) / 1000;
      var speed = secs > 0 ? e.loaded / secs : 0;
      var left = speed > 0 ? (e.total - e.loaded) / speed : 0;
      info.textContent = mb(e.loaded) + " از " + mb(e.total) + " مگابایت" +
        (speed ? " — " + mb(speed) + " مگابایت بر ثانیه" : "") +
        (e.loaded < e.total && left ? " — حدود " + dur(left) + " مانده" : "");
    });
    xhr.upload.addEventListener("load", function () {
      bar.value = 100; pct.textContent = "۱۰۰٪";
      info.textContent = "ارسال کامل شد؛ در حال پردازش و ذخیره روی سرور… لطفاً صفحه را نبندید.";
      if (cancelBtn) cancelBtn.hidden = true;
    });

    function done() {
      window.removeEventListener("beforeunload", onBeforeUnload);
      if (cancelBtn) cancelBtn.hidden = false;
    }
    function fail(msg) { done(); setBusy(false); alert(msg); }

    xhr.addEventListener("load", function () {
      done();
      var ct = xhr.getResponseHeader("Content-Type") || "";
      if (ct.indexOf("application/json") === 0) {
        try {
          var data = JSON.parse(xhr.responseText);
          if (data && data.redirect) { window.location.href = data.redirect; return; }
        } catch (e) { /* ادامه */ }
      }
      if (xhr.status === 413) { return fail("حجم فایل از سقف مجاز سرور (nginx) بیشتر است. تنظیم client_max_body_size را بررسی کنید."); }
      if (xhr.status >= 200 && xhr.status < 300 && ct.indexOf("text/html") === 0) {
        // فرم با خطا برگشته؛ همان صفحه را جایگزین می‌کنیم تا پیام‌های خطا دیده شوند
        document.open(); document.write(xhr.responseText); document.close();
        return;
      }
      fail("ذخیره ناموفق بود (کد " + fa(xhr.status) + "). دوباره تلاش کنید.");
    });
    xhr.addEventListener("error", function () { fail("ارتباط با سرور قطع شد. اینترنت را بررسی کنید و دوباره تلاش کنید."); });
    xhr.addEventListener("timeout", function () { fail("زمان ارسال به پایان رسید."); });
    xhr.addEventListener("abort", function () { done(); setBusy(false); });

    xhr.open("POST", form.getAttribute("action") || window.location.href);
    xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");
    xhr.send(new FormData(form));
  });

  if (cancelBtn) cancelBtn.addEventListener("click", function () { if (xhr) xhr.abort(); });
})();
