(function () {
  "use strict";
  var form = document.getElementById("ue-setup");
  if (!form) return;
  function boxes(sel) { return Array.prototype.slice.call(form.querySelectorAll(sel)); }
  function selectable(c) { return !c.disabled; }
  // «همهٔ دانش‌آموزان من»
  var all = document.getElementById("ue-all");
  if (all) all.addEventListener("change", function () {
    boxes('input[name="student_ids"][data-mine="1"]').filter(selectable).forEach(function (c) { c.checked = all.checked; });
    boxes(".ue-group-all").forEach(sync);
  });
  // انتخاب همهٔ دانش‌آموزان هر مشاور
  function members(g) { return boxes('input[name="student_ids"][data-group="' + g + '"]').filter(selectable); }
  function sync(head) {
    var m = members(head.getAttribute("data-group"));
    head.checked = m.length > 0 && m.every(function (c) { return c.checked; });
  }
  boxes(".ue-group-all").forEach(function (head) {
    sync(head);
    head.addEventListener("change", function () {
      members(head.getAttribute("data-group")).forEach(function (c) { c.checked = head.checked; });
    });
  });
  form.addEventListener("change", function (e) {
    if (e.target.name === "student_ids") boxes(".ue-group-all").forEach(sync);
  });
})();
