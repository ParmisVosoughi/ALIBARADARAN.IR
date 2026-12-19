/* دک پایین: آیتم فعال را روی موبایل به نمای دک می‌آورد (بدون اسکرول صفحه). */
(function () {
  function run() {
    var dock = document.querySelector('.app-dock');
    if (!dock || dock.scrollWidth <= dock.clientWidth + 1) return;
    var a = dock.querySelector('a.is-active');
    if (!a) return;
    var d = dock.getBoundingClientRect(), r = a.getBoundingClientRect();
    dock.scrollLeft += (r.left + r.width / 2) - (d.left + d.width / 2);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', run); else run();
})();
