// کارت سه‌بعدی شماره کارت: واکنش به ماوس/لمس و دکمهٔ کپی. (CSP سایت اسکریپت inline را می‌بندد.)
(function () {
  "use strict";
  var MAX_TILT = 14;

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      var area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.className = "pay-card__sr";
      document.body.appendChild(area);
      area.select();
      area.setSelectionRange(0, text.length);
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      document.body.removeChild(area);
      ok ? resolve() : reject(new Error("copy failed"));
    });
  }

  function init(stage) {
    var card = stage.querySelector("[data-pay-card]");
    if (!card) return;
    var btn = stage.querySelector("[data-pay-copy]");
    var label = stage.querySelector("[data-pay-copy-label]");
    var status = stage.querySelector("[data-pay-status]");
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var timer = null;

    function reset() {
      stage.classList.remove("is-active");
      stage.style.setProperty("--rx", "0deg");
      stage.style.setProperty("--ry", "0deg");
    }

    function move(event) {
      if (reduce) return;
      var rect = card.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      var px = Math.min(Math.max((event.clientX - rect.left) / rect.width, 0), 1);
      var py = Math.min(Math.max((event.clientY - rect.top) / rect.height, 0), 1);
      stage.classList.add("is-active");
      stage.style.setProperty("--ry", ((px - 0.5) * 2 * MAX_TILT).toFixed(2) + "deg");
      stage.style.setProperty("--rx", ((0.5 - py) * 2 * MAX_TILT).toFixed(2) + "deg");
      stage.style.setProperty("--mx", (px * 100).toFixed(1) + "%");
      stage.style.setProperty("--my", (py * 100).toFixed(1) + "%");
    }

    stage.addEventListener("pointermove", move);
    stage.addEventListener("pointerdown", move);
    stage.addEventListener("pointerleave", reset);
    stage.addEventListener("pointercancel", reset);
    stage.addEventListener("pointerup", function (event) { if (event.pointerType !== "mouse") reset(); });

    if (!btn) return;
    btn.addEventListener("click", function () {
      var digits = (card.getAttribute("data-card") || "").replace(/\D/g, "");
      if (!digits) return;
      copyText(digits).then(function () {
        btn.classList.add("is-done");
        if (label) label.textContent = "کپی شد";
        if (status) status.textContent = "شماره کارت کپی شد";
      }, function () {
        if (label) label.textContent = "کپی نشد";
        if (status) status.textContent = "کپی انجام نشد؛ شماره را به‌صورت دستی انتخاب کنید";
        var num = stage.querySelector("[data-pay-number]");
        if (num && window.getSelection) {
          var range = document.createRange();
          range.selectNodeContents(num);
          var sel = window.getSelection();
          sel.removeAllRanges();
          sel.addRange(range);
        }
      }).then(function () {
        window.clearTimeout(timer);
        timer = window.setTimeout(function () {
          btn.classList.remove("is-done");
          if (label) label.textContent = "کپی";
        }, 1800);
      });
    });
  }

  function boot() {
    Array.prototype.forEach.call(document.querySelectorAll("[data-pay-card-stage]"), init);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
