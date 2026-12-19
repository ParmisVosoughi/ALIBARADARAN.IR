// Keeps User.last_seen fresh by pinging /heartbeat on an interval and after
// user activity. Moved out of an inline <script> in _footer.html into this
// external file because the site's CSP is "default-src 'self'" with no
// 'unsafe-inline' for scripts, which silently blocks inline script bodies --
// the same reason user_search.js and page_transition.js are external files.
// The CSRF token is passed in via a data attribute (data-heartbeat-csrf on
// #app-footer) instead of being interpolated into inline JS.
(function () {
  "use strict";

  var PING_INTERVAL_MS = 120000;
  var ACTIVITY_DEBOUNCE_MS = 5000;

  function ready(fn) {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", fn);
    } else {
      fn();
    }
  }

  ready(function () {
    var footer = document.getElementById("app-footer");
    if (!footer) return;
    var csrfVal = footer.getAttribute("data-heartbeat-csrf") || "";

    function ping() {
      var fd = new FormData();
      fd.append("csrf_token", csrfVal);
      fetch("/heartbeat", { method: "POST", body: fd, credentials: "same-origin" }).catch(function () {});
    }

    setInterval(ping, PING_INTERVAL_MS);

    var activityTimer;
    ["click", "keydown", "scroll"].forEach(function (evt) {
      document.addEventListener(
        evt,
        function () {
          clearTimeout(activityTimer);
          activityTimer = setTimeout(ping, ACTIVITY_DEBOUNCE_MS);
        },
        { passive: true }
      );
    });
  });
})();
