/* پاپ‌آپ اعلان‌ها (وسط صفحه) برای همهٔ نقش‌ها.
 * هر عنصری با data-notif-open آن را باز می‌کند؛ با باز شدن، اعلان‌ها خوانده‌شده می‌شوند. */
(function () {
  "use strict";
  var d = document.getElementById("notif-drawer");
  if (!d) return;
  var marked = false;

  function open() {
    if (typeof d.showModal === "function") { if (!d.open) d.showModal(); } else d.setAttribute("open", "");
    if (marked) return;
    marked = true;
    var fd = new FormData();
    fd.append("csrf_token", d.getAttribute("data-csrf") || "");
    fetch(d.getAttribute("data-read-url"), { method: "POST", body: fd, credentials: "same-origin" })
      .then(function () {
        document.querySelectorAll(".notif-badge").forEach(function (b) { b.remove(); });
      }).catch(function () { marked = false; });
  }
  function close() {
    if (typeof d.close === "function") d.close(); else d.removeAttribute("open");
  }

  document.addEventListener("click", function (ev) {
    var t = ev.target;
    if (!t || !t.closest) return;
    if (t.closest("[data-notif-open]")) { ev.preventDefault(); open(); return; }
    if (t.closest("[data-notif-close]")) { ev.preventDefault(); close(); return; }
    if (t === d) close(); // backdrop
  });
})();
