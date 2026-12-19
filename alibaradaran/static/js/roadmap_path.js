(function () {
  var dlg = document.getElementById('rmp-dlg');
  if (!dlg) return;
  var body = document.getElementById('rmp-dlg-body');
  function close() { if (dlg.open) dlg.close(); }
  document.querySelectorAll('[data-rmp]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var src = document.getElementById(btn.getAttribute('data-rmp'));
      if (!src) return;
      body.innerHTML = src.innerHTML;
      var h = body.querySelector('h3'); if (h) h.id = 'rmp-dlg-t';
      if (dlg.showModal) dlg.showModal(); else dlg.setAttribute('open', '');
    });
  });
  dlg.querySelector('.rmp-x').addEventListener('click', close);
  dlg.addEventListener('click', function (e) { if (e.target === dlg) close(); });
})();
