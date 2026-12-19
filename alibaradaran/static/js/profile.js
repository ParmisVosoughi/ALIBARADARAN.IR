/* پروفایل: پیش‌نمایش عکس قبل از ذخیره و شمارندهٔ هدف. بدون این فایل هم همه‌چیز کار می‌کند. */
(function () {
  "use strict";
  var MAX = 5 * 1024 * 1024;
  var file = document.getElementById("pf-file");
  var avatar = document.getElementById("pf-avatar");
  var actions = document.getElementById("pf-photo-actions");
  var cancel = document.getElementById("pf-photo-cancel");
  var form = document.getElementById("pf-avatar-form");
  if (file && avatar && actions && form) {
    form.classList.add("js");
    var original = avatar.innerHTML;
    var reset = function () { file.value = ""; avatar.innerHTML = original; actions.classList.remove("is-open"); };
    file.addEventListener("change", function () {
      var f = file.files && file.files[0];
      if (!f) { reset(); return; }
      if (f.size > MAX) { window.alert("حجم عکس نباید بیشتر از ۵ مگابایت باشد."); reset(); return; }
      if (!/^image\/(jpeg|png|webp)$/.test(f.type)) { window.alert("فقط عکس JPG، PNG یا WEBP انتخاب کنید."); reset(); return; }
      var reader = new FileReader();
      reader.onload = function () {
        var img = document.createElement("img");
        img.alt = "پیش‌نمایش عکس جدید";
        img.src = reader.result;
        avatar.innerHTML = "";
        avatar.appendChild(img);
        actions.classList.add("is-open");
      };
      reader.readAsDataURL(f);
    });
    if (cancel) { cancel.addEventListener("click", reset); }
  }
  var goal = document.getElementById("id_goal");
  var count = document.getElementById("pf-goal-count");
  if (goal && count) {
    var digits = "۰۱۲۳۴۵۶۷۸۹";
    var fa = function (n) { return String(n).replace(/\d/g, function (d) { return digits[+d]; }); };
    goal.addEventListener("input", function () { count.textContent = fa(goal.value.length); });
  }
})();
