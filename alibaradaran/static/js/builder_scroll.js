// Preserves scroll position across form submits on the assessment builder
// page (a long single-page form with many independent save/delete actions),
// so submitting one small form doesn't jump the admin back to the top.
// Moved out of an inline <script> because the site's CSP is
// "default-src 'self'" with no 'unsafe-inline' for scripts, which silently
// blocks inline script bodies. The scroll key is derived from the current
// URL path instead of a server-rendered template variable, so this file
// needs no per-page interpolation and can stay purely static.
(function () {
  "use strict";

  var SCROLL_KEY = "builder_scroll_" + window.location.pathname;

  function ready(fn) {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", fn);
    } else {
      fn();
    }
  }

  ready(function () {
    // Restore scroll if we just submitted a form.
    var saved = sessionStorage.getItem(SCROLL_KEY);
    if (saved !== null) {
      sessionStorage.removeItem(SCROLL_KEY);
      window.scrollTo(0, parseInt(saved, 10));
    }

    // Intercept every builder form submit: save scroll, then let POST happen normally.
    document.querySelectorAll('form[action*="/builder"]').forEach(function (form) {
      var action = form.querySelector('input[name="action"]');
      if (!action) return;
      // Don't intercept delete_version -- full navigation is fine there.
      if (action.value === "delete_version") return;
      form.addEventListener("submit", function () {
        sessionStorage.setItem(SCROLL_KEY, String(Math.round(window.scrollY)));
      });
    });
  });
})();
