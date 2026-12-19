(function () {
  var f = document.getElementById('ue-review'), o = document.getElementById('ue-keycount');
  if (!f || !o) return;
  var D = '۰۱۲۳۴۵۶۷۸۹';
  f.addEventListener('change', function () {
    var n = f.querySelectorAll('.ue-keyrows input:checked').length;
    o.textContent = String(n).replace(/\d/g, function (d) { return D[d]; });
  });
})();
