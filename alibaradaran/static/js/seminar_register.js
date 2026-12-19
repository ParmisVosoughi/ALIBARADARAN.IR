/* فرم ثبت‌نام سمینار: برداشتن قاب خطا هنگام پاسخ‌دادن و دکمهٔ «پاک کردن انتخاب» */
(function () {
  document.querySelectorAll("[data-gf]").forEach(function (q) {
    function clearErr() { q.classList.remove("is-err"); }
    q.addEventListener("change", clearErr);
    q.addEventListener("input", clearErr);
    var why = q.querySelector("[data-why]");
    if (why) {
      var triggers = []; try { triggers = JSON.parse(why.getAttribute("data-why-triggers") || "[]"); } catch (e) {}
      var ctl = q.querySelectorAll("input[type=radio],input[type=checkbox],select");
      var syncWhy = function () {
        var vals = [];
        ctl.forEach(function (c) {
          if (c.tagName === "SELECT") vals.push(c.value);
          else if (c.checked) vals.push(c.value);
        });
        var open = vals.some(function (v) { return triggers.indexOf(v) !== -1; });
        var was = !why.hidden; why.hidden = !open;
        if (open && !was) { var t = why.querySelector("textarea"); if (t && window.matchMedia && !window.matchMedia("(pointer:coarse)").matches) t.focus(); }
      };
      ctl.forEach(function (c) { c.addEventListener("change", syncWhy); });
      q.addEventListener("click", function () { setTimeout(syncWhy, 0); });
      syncWhy();
    }
    var b = q.querySelector("[data-gf-clear]");
    if (!b) return;
    var radios = q.querySelectorAll("input[type=radio]");
    function sync() { b.hidden = !Array.prototype.some.call(radios, function (r) { return r.checked; }); }
    radios.forEach(function (r) { r.addEventListener("change", sync); });
    b.addEventListener("click", function () {
      radios.forEach(function (r) { r.checked = false; });
      sync(); clearErr();
    });
    sync();
  });
})();
