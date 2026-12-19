/* Counselor home: the ⋮ on a student card opens a bottom sheet (profile, plan,
 * report, exams, instant session, parent SMS, delete + a quick reaction to the
 * student). Progressive enhancement; every entry is a real link or form. */
(function () {
  "use strict";
  function open(d) {
    if (!d) return;
    if (typeof d.showModal === "function") { if (!d.open) d.showModal(); } else d.setAttribute("open", "");
  }
  function close(d) {
    if (!d) return;
    if (typeof d.close === "function") d.close(); else d.removeAttribute("open");
  }
  document.addEventListener("click", function (ev) {
    var t = ev.target;
    if (!t || !t.closest) return;
    var opener = t.closest("[data-sheet]");
    if (opener) { ev.preventDefault(); open(document.getElementById(opener.getAttribute("data-sheet"))); return; }
    var closer = t.closest("[data-sheet-close]");
    if (closer) { ev.preventDefault(); close(closer.closest("dialog")); return; }
    var chip = t.closest("[data-react]");
    if (chip) {
      var input = chip.closest("dialog").querySelector('input[name="text"]');
      input.value = chip.getAttribute("data-react");
      input.focus();
      return;
    }
    if (t.tagName === "DIALOG" && t.classList.contains("cd-sheet")) close(t); // backdrop
  });
  document.addEventListener("submit", function (ev) {
    var msg = ev.target.getAttribute && ev.target.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) ev.preventDefault();
  });
})();
