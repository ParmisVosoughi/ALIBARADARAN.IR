// فرم ساخت/ویرایش «آموزش صفحه»: افزودن، حذف و جابه‌جایی مرحله‌ها.
// (اسکریپت بیرونی است چون CSP سایت اسکریپت inline را نمی‌پذیرد.)
(function () {
  "use strict";
  var box = document.getElementById("gf-steps");
  var tpl = document.getElementById("gf-tpl");
  var add = document.getElementById("gf-add");
  if (!box || !tpl) return;

  function rows() { return Array.prototype.slice.call(box.querySelectorAll(".gf-row")); }
  function faNum(n) { return String(n).replace(/\d/g, function (d) { return "۰۱۲۳۴۵۶۷۸۹"[d]; }); }
  function renumber() {
    var all = rows();
    all.forEach(function (row, i) {
      var num = row.querySelector(".gf-num");
      if (num) num.textContent = "مرحلهٔ " + faNum(i + 1);
      var up = row.querySelector('[data-gf="up"]'), down = row.querySelector('[data-gf="down"]'), del = row.querySelector('[data-gf="del"]');
      if (up) up.disabled = i === 0;
      if (down) down.disabled = i === all.length - 1;
      if (del) del.disabled = all.length === 1;
    });
  }
  function addRow() {
    var node = tpl.content.firstElementChild.cloneNode(true);
    box.appendChild(node);
    renumber();
    var first = node.querySelector("input");
    if (first) first.focus();
  }
  if (add) add.addEventListener("click", addRow);
  // «انتخاب از روی صفحه»: صفحهٔ مقصد در پنجرهٔ جدید باز می‌شود و انتخابگرِ دکمه/آیکون با postMessage برمی‌گردد
  var pending = {};
  window.addEventListener("message", function (e) {
    if (e.origin !== location.origin || !e.data || e.data.type !== "pg-pick") return;
    var row = pending[e.data.token];
    if (!row) return;
    var input = row.querySelector('input[name="step_target"]');
    if (input) { input.value = String(e.data.selector || "").slice(0, 200); input.focus(); }
    delete pending[e.data.token];
  });
  function pickFor(row) {
    var pathInput = document.querySelector('input[name="path"]');
    var url = (pathInput && pathInput.value || "").trim();
    if (!url || url.indexOf("*") !== -1) {
      url = (window.prompt("آدرس دقیق یک نمونه از این صفحه را بنویسید (مثلاً /counselor/quizzes/upload/12/edit):", url.replace(/\*/g, "1")) || "").trim();
      if (!url) return;
    }
    if (url.charAt(0) !== "/") url = "/" + url;
    var token = "t" + Date.now().toString(36) + Math.floor(Math.random() * 1e4);
    pending[token] = row;
    var w = window.open(url + (url.indexOf("?") === -1 ? "?" : "&") + "pg_pick=" + token, "pgpick", "width=1200,height=820");
    if (!w) { delete pending[token]; window.alert("پنجرهٔ جدید مسدود شد؛ اجازهٔ باز شدن پنجره (popup) را برای سایت فعال کنید."); }
  }
  box.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-gf]");
    if (!btn || btn.disabled) return;
    var row = btn.closest(".gf-row"), kind = btn.getAttribute("data-gf");
    if (kind === "pick") { pickFor(row); return; }
    if (kind === "del") {
      if (rows().length > 1) row.remove();
    } else if (kind === "up" && row.previousElementSibling) {
      box.insertBefore(row, row.previousElementSibling);
    } else if (kind === "down" && row.nextElementSibling) {
      box.insertBefore(row.nextElementSibling, row);
    }
    renumber();
  });
  renumber();
})();
