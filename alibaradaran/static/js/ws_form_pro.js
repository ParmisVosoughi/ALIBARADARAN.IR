// نوار پیشرفت پر کردن فرم (فایل بیرونی؛ CSP)
(function () {
  "use strict";
  var form = document.querySelector("form.ws-form");
  if (!form) return;
  var cards = [].slice.call(form.querySelectorAll(":scope > label, :scope > .gf-q"));
  if (cards.length < 2) return;
  var bar = document.createElement("div");
  bar.className = "ws-prog"; bar.setAttribute("aria-hidden", "true");
  bar.innerHTML = '<span>پیشرفت</span><span class="ws-prog-bar"><i></i></span><b></b>';
  form.insertBefore(bar, form.firstChild);
  var fill = bar.querySelector("i"), txt = bar.querySelector("b");
  var fa = function (n) { return String(n).replace(/\d/g, function (d) { return "۰۱۲۳۴۵۶۷۸۹"[d]; }); };
  function filled(c) {
    var t = c.querySelectorAll("input:not([type=hidden]), textarea, select"), ok = false;
    t.forEach(function (el) {
      if (el.type === "radio" || el.type === "checkbox") { if (el.checked) ok = true; }
      else if ((el.value || "").trim()) ok = true;
    });
    return ok;
  }
  function update() {
    var n = cards.filter(filled).length;
    fill.style.width = Math.round(n / cards.length * 100) + "%";
    txt.textContent = fa(n) + "/" + fa(cards.length);
  }
  form.addEventListener("input", update); form.addEventListener("change", update); update();
})();
