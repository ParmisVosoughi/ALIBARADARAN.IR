(function () {
  var els = document.querySelectorAll("[data-daily]");
  if (!els.length) return;
  function show(el) { el.classList.add("in"); }
  if (!("IntersectionObserver" in window)) { els.forEach(show); return; }
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) { if (e.isIntersecting) { show(e.target); io.unobserve(e.target); } });
  }, { threshold: 0.25 });
  els.forEach(function (el) { io.observe(el); });
})();
