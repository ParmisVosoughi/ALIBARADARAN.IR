// Client-side "جستجوی نام کاربر" search for user-management tables (Admin
// panel, Supervisor Manager panel, ...). Lives in its own static file
// (instead of an inline <script> or inline oninput="") because the site's
// Content-Security-Policy is "default-src 'self'" with no 'unsafe-inline'
// for scripts, so inline script content is silently blocked by the
// browser. An external same-origin file like this one is allowed.
//
// Any <input data-user-search-target="TABLE_ID"> is wired up to filter the
// rows of #TABLE_ID that carry [data-user-name]/[data-user-email], matching
// partial, case-insensitive names -- including partial Persian names, since
// substring matching on normalized text works the same regardless of
// script/alphabet.
(function () {
  "use strict";

  var ZERO_WIDTH_RE = /[\u200b\u200c\u200d\ufeff]/g;

  function normalize(text) {
    return (text || "")
      .replace(ZERO_WIDTH_RE, "")
      .trim()
      .toLowerCase();
  }

  function filterRows(table, query) {
    var q = normalize(query);
    var rows = table.querySelectorAll("tbody tr[data-user-name]");
    rows.forEach(function (row) {
      var haystack = normalize(row.getAttribute("data-user-name")) + " " + normalize(row.getAttribute("data-user-email"));
      row.style.display = haystack.indexOf(q) !== -1 ? "" : "none";
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    var inputs = document.querySelectorAll("input[data-user-search-target]");
    inputs.forEach(function (input) {
      var table = document.getElementById(input.getAttribute("data-user-search-target"));
      if (!table) return;
      input.addEventListener("input", function () {
        filterRows(table, input.value);
      });
    });
  });
})();
