// پنل پیامک: شمارندهٔ کاراکتر/بخش، انتخاب گیرندگان، جستجو و تأیید پیش از ارسال.
// عمداً فایل جدا (نه inline) است چون CSP سایت اسکریپت inline را می‌بندد.
(function () {
  "use strict";

  var ZW = /[\u200b\u200e\u200f\ufeff]/g;
  var FA = "۰۱۲۳۴۵۶۷۸۹";

  function fa(n) {
    return String(n).replace(/\d/g, function (d) { return FA.charAt(+d); });
  }

  function norm(text) {
    return (text || "").replace(ZW, "").trim().toLowerCase();
  }

  // همان الگوریتم سمت سرور (platform_core/sms.py: count_segments)
  function utf16Len(text) {
    return text.length; // طول رشتهٔ جاوااسکریپت همان واحد UTF-16 است
  }

  function isUnicode(text) {
    for (var i = 0; i < text.length; i++) {
      var c = text.charCodeAt(i);
      if (c > 126 || (c < 32 && c !== 10)) return true;
    }
    return false;
  }

  function segments(text) {
    var len = utf16Len(text);
    var uni = isUnicode(text);
    var single = uni ? 70 : 160;
    var multi = uni ? 67 : 153;
    var parts = len === 0 ? 0 : (len <= single ? 1 : Math.ceil(len / multi));
    return { length: len, parts: parts };
  }

  document.addEventListener("DOMContentLoaded", function () {
    var form = document.querySelector("[data-sms-form]");
    if (!form) return;

    var body = form.querySelector("[data-sms-body]");
    var charsEl = form.querySelector("[data-sms-chars]");
    var partsEl = form.querySelector("[data-sms-parts]");
    var countEl = form.querySelector("[data-sms-count]");
    var submit = form.querySelector("[data-sms-submit]");
    var pick = form.querySelector("[data-sms-pick]");
    var search = form.querySelector("[data-sms-search]");
    var counselorSel = form.querySelector("[data-sms-counselor]");
    var radios = form.querySelectorAll("[data-sms-audience]");
    var students = Array.prototype.slice.call(form.querySelectorAll(".sms-student"));
    var maxLen = parseInt(form.getAttribute("data-max-len"), 10) || 500;

    function audience() {
      for (var i = 0; i < radios.length; i++) if (radios[i].checked) return radios[i].value;
      return "selected";
    }

    function validRows() {
      return students.filter(function (row) { return row.getAttribute("data-valid") === "1"; });
    }

    function recipientCount() {
      var mode = audience();
      if (mode === "all") return validRows().length;
      if (mode === "counselor") {
        var cid = counselorSel ? counselorSel.value : "";
        if (!cid) return 0;
        return validRows().filter(function (row) { return row.getAttribute("data-counselor") === cid; }).length;
      }
      return form.querySelectorAll("input[name=recipients]:checked").length;
    }

    function refresh() {
      var text = body ? body.value : "";
      var info = segments(text);
      if (charsEl) charsEl.textContent = fa(info.length);
      if (partsEl) partsEl.textContent = fa(info.parts);
      if (charsEl && charsEl.parentNode) charsEl.parentNode.classList.toggle("is-over", info.length > maxLen);
      if (pick) pick.hidden = audience() !== "selected";
      if (counselorSel) counselorSel.disabled = audience() !== "counselor";
      if (countEl) countEl.textContent = fa(recipientCount());
    }

    function visibleBoxes() {
      return students
        .filter(function (row) { return !row.hidden && row.getAttribute("data-valid") === "1"; })
        .map(function (row) { return row.querySelector("input[type=checkbox]"); });
    }

    if (body) body.addEventListener("input", refresh);
    radios.forEach(function (r) { r.addEventListener("change", refresh); });
    if (counselorSel) counselorSel.addEventListener("change", refresh);
    form.addEventListener("change", function (event) {
      if (event.target && event.target.name === "recipients") refresh();
    });

    if (search) {
      search.addEventListener("input", function () {
        var q = norm(search.value);
        students.forEach(function (row) {
          var hay = norm(row.getAttribute("data-name")) + " " + norm(row.getAttribute("data-phone"));
          row.hidden = q !== "" && hay.indexOf(q) === -1;
        });
      });
    }

    var selectAll = form.querySelector("[data-sms-select-all]");
    var clearAll = form.querySelector("[data-sms-clear]");
    if (selectAll) selectAll.addEventListener("click", function () {
      visibleBoxes().forEach(function (box) { box.checked = true; });
      refresh();
    });
    if (clearAll) clearAll.addEventListener("click", function () {
      form.querySelectorAll("input[name=recipients]").forEach(function (box) { box.checked = false; });
      refresh();
    });

    form.addEventListener("submit", function (event) {
      var n = recipientCount();
      if (n === 0) {
        event.preventDefault();
        window.alert("هیچ گیرنده‌ای انتخاب نشده است.");
        return;
      }
      if (!window.confirm("پیامک برای " + fa(n) + " نفر ارسال شود؟ این کار قابل بازگشت نیست.")) {
        event.preventDefault();
        return;
      }
      if (submit) {
        // بعد از ثبت فرم، دکمه را غیرفعال می‌کنیم تا دابل‌کلیک پیامک تکراری نفرستد.
        window.setTimeout(function () { submit.disabled = true; }, 0);
      }
    });

    // اگر کاربر با دکمهٔ «بازگشت» برگشت، دکمه دوباره فعال شود.
    window.addEventListener("pageshow", function () { if (submit) submit.disabled = false; });

    refresh();
  });
})();
