// جستجوی کارت‌ها در «مدیریت مشاوران». فایل جدا چون CSP اسکریپت درون‌صفحه‌ای را مسدود می‌کند.
(function () {
  "use strict";
  document.addEventListener("DOMContentLoaded", function () {
    var input = document.querySelector("[data-sa-search]");
    if (!input) return;
    var cards = document.querySelectorAll(".sa-card[data-user-name]");
    var clean = function (t) { return (t || "").replace(/[​‌‍﻿]/g, "").trim().toLowerCase(); };
    input.addEventListener("input", function () {
      var q = clean(input.value);
      cards.forEach(function (c) {
        var hay = clean(c.getAttribute("data-user-name")) + " " + clean(c.getAttribute("data-user-email"));
        c.hidden = hay.indexOf(q) === -1;
      });
    });
  });
})();
