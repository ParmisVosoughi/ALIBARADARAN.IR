/* صفحهٔ آزمون مشاور: کپی لینک ورود مستقیم دانش‌آموز */
(function () {
  var b = document.getElementById("ue-copy"), i = document.getElementById("ue-link");
  if (!b || !i) return;
  function done() {
    var t = b.textContent; b.textContent = "کپی شد ✓";
    setTimeout(function () { b.textContent = t; }, 1800);
  }
  function legacy() { i.select(); try { document.execCommand("copy"); } catch (e) {} done(); }
  b.addEventListener("click", function () {
    i.select();
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(i.value).then(done, legacy);
    else legacy();
  });
  i.addEventListener("focus", function () { i.select(); });
})();
