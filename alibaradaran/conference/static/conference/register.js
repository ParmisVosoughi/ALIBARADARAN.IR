(function () {
  var form = document.getElementById("cf-reg-form");
  if (!form) return;
  var sel = document.getElementById("cf_count"), code = document.getElementById("cf_code");
  var msg = document.getElementById("cf-code-msg"), line = document.getElementById("cf-price-line");
  var rbox = document.getElementById("cf-receipt-box");
  var FA = "۰۱۲۳۴۵۶۷۸۹", timer = 0;
  function fa(n) { return String(n).replace(/\d/g, function (d) { return FA[d]; }); }
  function money(n) { return fa(String(n).replace(/\B(?=(\d{3})+(?!\d))/g, "٬")); }
  function people() {
    var n = parseInt(sel.value, 10) || 1;
    form.querySelectorAll("[data-person]").forEach(function (b) {
      var on = parseInt(b.getAttribute("data-person"), 10) <= n;
      b.hidden = !on; b.disabled = !on;
    });
    return n;
  }
  function price() {
    var n = people();
    window.clearTimeout(timer);
    timer = window.setTimeout(function () {
      var url = form.getAttribute("data-price-url") + "?n=" + n + "&code=" + encodeURIComponent(code.value.trim());
      fetch(url, { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (d) {
        if (d.error) return;
        if (msg) msg.textContent = !d.code_entered ? "" : (d.valid ? "کد معتبر است: " + fa(d.percent) + "٪ تخفیف" : "کد تخفیف معتبر نیست.");
        if (rbox) { rbox.hidden = !d.total; }
        if (line) {
          line.textContent = "مبلغ قابل پرداخت برای " + fa(d.n) + " نفر: " + (d.total ? money(d.total) + " تومان" : "رایگان")
            + (d.percent ? " (از " + money(d.base_total) + " تومان، با " + fa(d.percent) + "٪ تخفیف)" : "");
        }
      }).catch(function () {});
    }, 250);
  }
  sel.addEventListener("change", price);
  code.addEventListener("input", price);
  price();
})();
