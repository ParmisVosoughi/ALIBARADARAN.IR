// کرونومتر خانهٔ دانش‌آموز: فقط در مرورگر کار می‌کند و چیزی ذخیره نمی‌شود.
(function () {
  "use strict";
  var root = document.querySelector("[data-chrono]");
  if (!root) return;
  var el = { h: root.querySelector('[data-ch="h"]'), m: root.querySelector('[data-ch="m"]'), s: root.querySelector('[data-ch="s"]') };
  var toggle = root.querySelector("[data-ch-toggle]"), reset = root.querySelector("[data-ch-reset]");
  var elapsed = 0, startedAt = 0, timer = null;
  function two(n) { return String(n).padStart(2, "0"); }
  function render() {
    var total = Math.floor((elapsed + (timer ? Date.now() - startedAt : 0)) / 1000);
    el.h.textContent = two(Math.floor(total / 3600));
    el.m.textContent = two(Math.floor(total / 60) % 60) + "'";
    el.s.textContent = two(total % 60) + '"';
  }
  toggle.addEventListener("click", function () {
    if (timer) { elapsed += Date.now() - startedAt; clearInterval(timer); timer = null; toggle.textContent = "\u25B6"; }
    else { startedAt = Date.now(); timer = setInterval(render, 250); toggle.textContent = "\u275A\u275A"; }
    render();
  });
  reset.addEventListener("click", function () { elapsed = 0; startedAt = Date.now(); render(); });
  render();
})();

// برگهٔ روز: با کلیک روی درس، پاپ‌آپ همان روز باز می‌شود (بدون JS لینک به صفحهٔ خود درس می‌رود).
(function () {
  "use strict";
  var sheets = {};
  Array.prototype.forEach.call(document.querySelectorAll("dialog[data-sheet]"), function (d) {
    if (typeof d.showModal !== "function") return;
    sheets[d.getAttribute("data-sheet")] = d;
    d.addEventListener("click", function (e) { if (e.target === d || e.target.closest("[data-sheet-close]")) d.close(); });
  });
  document.addEventListener("click", function (e) {
    var a = e.target.closest("[data-day]");
    if (!a || e.ctrlKey || e.metaKey || e.shiftKey) return;
    var d = sheets[a.getAttribute("data-day")];
    if (!d) return;
    e.preventDefault();
    d.showModal();
  });
})();
