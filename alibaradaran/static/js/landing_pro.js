// لندینگ پرو: تایپ چرخشی، پارالکس عکس، نورافکن کارت‌ها، ورود پلکانی. فایل بیرونی (CSP).
(function () {
  "use strict";
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // --- تایپ چرخشی
  var el = document.querySelector(".lp-rot-w");
  if (el) {
    var words = (el.getAttribute("data-words") || "").split("|").filter(Boolean);
    if (!words.length) return;
    if (reduce) { el.textContent = words[0]; }
    else {
      var wi = 0, ci = 0, del = false;
      (function tick() {
        var w = words[wi];
        el.textContent = w.slice(0, ci);
        var d = del ? 38 : 85;
        if (!del && ci === w.length) { del = true; d = 1500; }
        else if (del && ci === 0) { del = false; wi = (wi + 1) % words.length; d = 350; }
        else ci += del ? -1 : 1;
        setTimeout(tick, d);
      })();
    }
  }

  // --- پارالکس عکس با ماوس
  var hero = document.querySelector(".lp-hero"), stage = document.getElementById("lp-stage");
  if (hero && stage && !reduce && window.matchMedia("(hover: hover)").matches) {
    hero.addEventListener("mousemove", function (e) {
      var r = hero.getBoundingClientRect();
      stage.style.setProperty("--mx", ((e.clientX - r.left) / r.width - .5).toFixed(3));
      stage.style.setProperty("--my", ((e.clientY - r.top) / r.height - .5).toFixed(3));
    });
    hero.addEventListener("mouseleave", function () { stage.style.setProperty("--mx", 0); stage.style.setProperty("--my", 0); });
  }

  // --- نورافکن روی کارت‌ها
  document.querySelectorAll(".lp-svc li, .lp-steps li").forEach(function (li) {
    li.addEventListener("pointermove", function (e) {
      var r = li.getBoundingClientRect();
      li.style.setProperty("--px", (e.clientX - r.left) + "px"); li.style.setProperty("--py", (e.clientY - r.top) + "px");
    });
  });

  // --- ورود پلکانی کارت‌ها
  var items = document.querySelectorAll(".lp-svc li, .lp-honor li");
  if (!reduce && "IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("lp-in"); io.unobserve(e.target); } });
    }, { threshold: .15 });
    var groups = new Map();
    items.forEach(function (it) {
      var p = it.parentNode, n = groups.get(p) || 0; groups.set(p, n + 1);
      it.style.setProperty("--i", Math.min(n, 12)); it.classList.add("lp-pre"); io.observe(it);
    });
  }
})();
