/* Weekly plan board (counselor): «+» on a day opens the add-plan dialog with that
 * day's date filled in. Plain progressive enhancement; the form posts as before. */
(function () {
  "use strict";
  var dialog = document.getElementById("plan-dialog");
  var dateInput = document.getElementById("id_plan_date");
  var dayLabel = document.getElementById("plan-dialog-day");

  function openDialog() {
    if (!dialog) return;
    if (typeof dialog.showModal === "function") { if (!dialog.open) dialog.showModal(); }
    else dialog.setAttribute("open", "");
    var first = document.getElementById("id_duration");
    if (first) { try { first.focus({ preventScroll: true }); } catch (e) { first.focus(); } }
  }
  function closeDialog(d) {
    d = d || dialog;
    if (!d) return;
    if (typeof d.close === "function") d.close();
    else d.removeAttribute("open");
  }
  var copyDialog = document.getElementById("copy-dialog");
  function openCopy(btn) {
    if (!copyDialog) return;
    var form = document.getElementById("copy-form");
    form.setAttribute("action", btn.getAttribute("data-action"));
    form.reset();
    var label = document.getElementById("copy-dialog-subject");
    if (label) label.textContent = "· " + (btn.getAttribute("data-subject") || "");
    if (typeof copyDialog.showModal === "function") { if (!copyDialog.open) copyDialog.showModal(); }
    else copyDialog.setAttribute("open", "");
  }

  document.addEventListener("click", function (ev) {
    var add = ev.target.closest && ev.target.closest("[data-plan-add]");
    if (add && dialog) {
      ev.preventDefault();
      if (dateInput && add.getAttribute("data-date")) dateInput.value = add.getAttribute("data-date");
      var kind = add.getAttribute("data-kind") || "study";
      var radio = dialog.querySelector('input[name="kind"][value="' + kind + '"]');
      if (radio) radio.checked = true;
      if (dayLabel) dayLabel.textContent = add.getAttribute("data-day") ? "· " + add.getAttribute("data-day") : "";
      openDialog();
      return;
    }
    var cp = ev.target.closest && ev.target.closest("[data-plan-copy]");
    if (cp) { ev.preventDefault(); openCopy(cp); return; }
    var closer = ev.target.closest && ev.target.closest("[data-plan-close]");
    if (closer) { ev.preventDefault(); closeDialog(closer.closest("dialog")); return; }
    if (ev.target && ev.target.tagName === "DIALOG") closeDialog(ev.target); // click on the backdrop
  });

  document.addEventListener("submit", function (ev) {
    var form = ev.target;
    var msg = form && form.getAttribute && form.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) ev.preventDefault();
  });

  if (dialog && dialog.hasAttribute("data-autoopen")) openDialog(); // validation error: keep the form open

  // ---- table / week / three-day views of the board ----
  var board = document.querySelector(".wk");
  if (board) {
    var offset = null;
    var days = Array.prototype.slice.call(board.querySelectorAll(".wk-day"));
    var buttons = board.querySelectorAll("[data-view]");
    var applyThree = function () {
      if (offset === null) {
        var t = days.findIndex(function (d) { return d.classList.contains("is-today"); });
        offset = Math.min(Math.max((t < 0 ? 1 : t) - 1, 0), days.length - 3);
      }
      days.forEach(function (d, i) { d.hidden = !(i >= offset && i < offset + 3); });
    };
    var setView = function (view, save) {
      board.setAttribute("data-view", view);
      Array.prototype.forEach.call(buttons, function (b) { b.classList.toggle("is-active", b.getAttribute("data-view") === view); });
      if (view === "three") applyThree(); else days.forEach(function (d) { d.hidden = false; });
      if (save) { try { window.localStorage.setItem("plan_view", view); } catch (e) { /* private mode */ } }
    };
    board.addEventListener("click", function (ev) {
      var b = ev.target.closest && ev.target.closest("[data-view]");
      if (b) { setView(b.getAttribute("data-view"), true); return; }
      var pg = ev.target.closest && ev.target.closest("[data-three]");
      if (pg && board.getAttribute("data-view") === "three") {
        offset = Math.min(Math.max((offset || 0) + parseInt(pg.getAttribute("data-three"), 10), 0), days.length - 3);
        applyThree();
      }
    });
    var saved = "table";
    try { saved = window.localStorage.getItem("plan_view") || "table"; } catch (e) { /* ignore */ }
    if (saved === "week" || saved === "three") setView(saved, false);
  }
})();
