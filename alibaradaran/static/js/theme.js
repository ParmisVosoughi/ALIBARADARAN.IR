/* تم روشن/تیره: پیش‌فرض تیره؛ انتخاب کاربر در localStorage می‌ماند.
   این فایل همزمان (بدون defer) درست بعد از چک‌باکس تم لود می‌شود تا صفحه چشمک نزند. */
(function () {
  var KEY = "site_theme";
  var box = document.getElementById("theme-toggle");
  if (!box) { return; }
  var saved = null;
  try { saved = localStorage.getItem(KEY); } catch (e) { /* حالت خصوصی */ }
  box.checked = saved !== "light";
  box.addEventListener("change", function () {
    try { localStorage.setItem(KEY, box.checked ? "dark" : "light"); } catch (e) { /* ignore */ }
  });
})();
