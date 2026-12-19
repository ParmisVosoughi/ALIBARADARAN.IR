// Right-side dashboard.
//  - Desktop (>= 900px): docked; the toggle expands / collapses it to an icon
//    rail and the choice is remembered in localStorage.
//  - Mobile  (<  900px): off-canvas sliding drawer; it always starts closed,
//    opens with the hamburger, closes on backdrop / X / Esc / link tap.
// The visual state is pure CSS on the #nav-toggle checkbox; this file only
// applies the initial state, remembers the desktop choice and adds keyboard
// support. Loaded synchronously right after the drawer markup (external file:
// the CSP forbids inline scripts) so the state is set before the first paint.
(function () {
  "use strict";
  var KEY = "sidebar-state";
  var toggle = document.getElementById("nav-toggle");
  if (!toggle) return;
  var desktop = window.matchMedia("(min-width: 900px)");
  var buttons = document.querySelectorAll('label[for="nav-toggle"][role="button"]');

  function syncAria() {
    buttons.forEach(function (b) {
      b.setAttribute("aria-expanded", toggle.checked ? "true" : "false");
    });
  }

  function applyInitial() {
    if (desktop.matches) {
      // Desktop: docked; open by default, remembers the last choice.
      var saved = null;
      try { saved = localStorage.getItem(KEY); } catch (e) {}
      toggle.checked = saved !== "collapsed";
    } else {
      toggle.checked = false; // mobile: always closed until opened
    }
    syncAria();
  }

  applyInitial();

  toggle.addEventListener("change", function () {
    if (desktop.matches) {
      try { localStorage.setItem(KEY, toggle.checked ? "expanded" : "collapsed"); } catch (e) {}
    }
    syncAria();
  });

  // Crossing the breakpoint (rotate phone / resize window): re-apply.
  var onBreakpoint = function () { applyInitial(); };
  if (desktop.addEventListener) desktop.addEventListener("change", onBreakpoint);
  else if (desktop.addListener) desktop.addListener(onBreakpoint);

  function flip() {
    toggle.checked = !toggle.checked;
    toggle.dispatchEvent(new Event("change"));
  }

  // Keyboard: Enter / Space on the label buttons.
  buttons.forEach(function (label) {
    label.addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        flip();
      }
    });
  });

  // Mobile: Esc closes, tapping a link closes (also covers same-page links).
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && !desktop.matches && toggle.checked) {
      toggle.checked = false;
      toggle.dispatchEvent(new Event("change"));
      var btn = document.querySelector(".dock-menu, .nav-toggle-btn");
      if (btn && btn.offsetParent !== null) btn.focus();
    }
  });
  var drawer = document.getElementById("side-drawer");
  if (drawer) {
    drawer.addEventListener("click", function (e) {
      if (desktop.matches || !toggle.checked) return;
      var a = e.target.closest ? e.target.closest("nav a") : null;
      if (a) {
        toggle.checked = false;
        toggle.dispatchEvent(new Event("change"));
      }
    });
  }
})();
