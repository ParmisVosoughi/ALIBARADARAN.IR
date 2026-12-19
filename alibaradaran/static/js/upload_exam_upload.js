/* آپلود آزمون: چند درس (هر درس فایل سوال و پاسخ‌نامهٔ جدا) + کوچک‌کردن عکس‌های بزرگ گوشی قبل از ارسال
   (آیفون/اندروید) تا آپلود سریع باشد و Safari به‌خاطر حجم زیاد قطع نشود. PDF دست‌نخورده می‌رود.
   اگر مرورگر پشتیبانی نکند فایل اصلی ارسال می‌شود. (فایل بیرونی؛ CSP) */
(function () {
  "use strict";
  var form = document.getElementById("ue-upload-form");
  if (!form) return;
  var box = document.getElementById("ue-blocks"), add = document.getElementById("ue-block-add"), total = document.getElementById("ue-total");
  var btn = document.getElementById("ue-submit");
  var MAX_SIDE = 2000, QUALITY = 0.82, SKIP_BELOW = 700 * 1024, busy = false, done = false;
  var fa = function (n) { return String(n).replace(/\d/g, function (d) { return "۰۱۲۳۴۵۶۷۸۹"[d]; }); };
  var en = function (v) { return String(v || "").replace(/[۰-۹]/g, function (d) { return "۰۱۲۳۴۵۶۷۸۹".indexOf(d); }); };

  function blocks() { return Array.prototype.slice.call(box.querySelectorAll(".ue-block")); }
  // نام فیلدهای فایل باید به ترتیب بلوک‌ها شماره‌گذاری شود (questions_0, answers_0, questions_1, …)
  function renumber() {
    var all = blocks(), sum = 0;
    all.forEach(function (b, i) {
      b.querySelector(".ue-block-title").textContent = "درس " + fa(i + 1);
      b.querySelectorAll('input[type=file]').forEach(function (f) { f.name = f.getAttribute("data-kind") + "_" + i; });
      b.querySelector(".ue-block-del").hidden = all.length < 2;
      sum += parseInt(en(b.querySelector('[name="sec_count"]').value), 10) || 0;
    });
    if (total) total.textContent = fa(sum) + " سوال در " + fa(all.length) + " درس";
  }
  if (add) add.addEventListener("click", function () {
    var row = blocks()[0].cloneNode(true);
    row.querySelectorAll("input").forEach(function (i) { if (i.type !== "hidden") i.value = ""; });
    box.appendChild(row); renumber();
    var first = row.querySelector("input"); if (first) first.focus();
  });
  box.addEventListener("click", function (e) {
    var d = e.target.closest(".ue-block-del"); if (!d) return;
    if (blocks().length > 1) { d.closest(".ue-block").remove(); renumber(); }
  });
  box.addEventListener("input", renumber);
  renumber();

  function load(file) {
    return new Promise(function (res, rej) {
      var url = URL.createObjectURL(file), img = new Image();
      img.onload = function () { URL.revokeObjectURL(url); res(img); };
      img.onerror = function () { URL.revokeObjectURL(url); rej(); };
      img.src = url;
    });
  }
  function shrink(file) {
    if (!/^image\/(jpeg|png|webp)$/.test(file.type) || file.size < SKIP_BELOW) return Promise.resolve(file);
    return load(file).then(function (img) {
      var k = Math.min(1, MAX_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
      var c = document.createElement("canvas");
      c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
      var ctx = c.getContext("2d"); ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height); ctx.drawImage(img, 0, 0, c.width, c.height);
      return new Promise(function (res) {
        c.toBlob(function (b) {
          if (!b || b.size >= file.size) return res(file);
          res(new File([b], file.name.replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" }));
        }, "image/jpeg", QUALITY);
      });
    }).catch(function () { return file; });
  }
  function shrinkInput(input) {
    var files = input && input.files ? Array.prototype.slice.call(input.files) : [];
    if (!files.length) return Promise.resolve();
    return Promise.all(files.map(shrink)).then(function (out) {
      try {
        if (typeof DataTransfer !== "undefined") {
          var dt = new DataTransfer(); out.forEach(function (f) { dt.items.add(f); }); input.files = dt.files;
        }
      } catch (_) { /* همان فایل‌های اصلی ارسال می‌شود */ }
    });
  }

  form.addEventListener("submit", function (e) {
    if (done) return;               // ارسال نهایی بعد از کوچک‌کردن
    e.preventDefault();
    if (busy) return;               // جلوگیری از دوبار کلیک
    busy = true;
    var label = btn ? btn.textContent : "";
    if (btn) { btn.disabled = true; btn.textContent = "در حال آماده‌سازی و آپلود…"; }
    Promise.all(Array.prototype.map.call(form.querySelectorAll("input[type=file]"), shrinkInput)).then(function () {
      done = true;
      form.submit();
    });
    window.addEventListener("pageshow", function () { busy = false; done = false; if (btn) { btn.disabled = false; btn.textContent = label; } });
  });
})();
