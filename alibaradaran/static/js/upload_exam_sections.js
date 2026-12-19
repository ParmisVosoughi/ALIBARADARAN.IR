// چند درس در یک آزمون: افزودن/حذف ردیف و نمایش جمع سوال‌ها (فایل بیرونی؛ CSP)
(function () {
  "use strict";
  var box = document.getElementById("ue-secs"), add = document.getElementById("ue-sec-add"), sum = document.getElementById("ue-sec-sum");
  if (!box || !add) return;
  var total = parseInt(sum && sum.getAttribute("data-total"), 10) || 0;
  var fa = function (n) { return String(n).replace(/\d/g, function (d) { return "۰۱۲۳۴۵۶۷۸۹"[d]; }); };
  var en = function (v) { return String(v || "").replace(/[۰-۹]/g, function (d) { return "۰۱۲۳۴۵۶۷۸۹".indexOf(d); }); };
  function update() {
    var rows = box.querySelectorAll(".ue-sec"), used = 0, many = 0;
    rows.forEach(function (r) {
      var n = parseInt(en(r.querySelector('[name="sec_count"]').value), 10) || 0;
      used += n; if (r.querySelector('[name="sec_name"]').value.trim() || n) many++;
      r.querySelector(".ue-sec-del").hidden = rows.length < 2;
    });
    if (!sum) return;
    sum.textContent = many > 1 ? fa(used) + " از " + fa(total) : fa(total) + " سوال";
    sum.className = "badge " + (many > 1 && used !== total ? "assigned" : "completed");
  }
  add.addEventListener("click", function () {
    var first = box.querySelector(".ue-sec"), row = first.cloneNode(true);
    row.querySelectorAll("input").forEach(function (i) { i.value = ""; });
    var used = 0; box.querySelectorAll('[name="sec_count"]').forEach(function (i) { used += parseInt(en(i.value), 10) || 0; });
    if (total > used) row.querySelector('[name="sec_count"]').value = total - used;
    box.appendChild(row); update(); row.querySelector("input").focus();
  });
  box.addEventListener("click", function (e) {
    var b = e.target.closest(".ue-sec-del"); if (!b) return;
    var row = b.closest(".ue-sec"); if (box.querySelectorAll(".ue-sec").length > 1) { row.remove(); update(); }
  });
  box.addEventListener("input", update); update();
})();
