// نمای «هفتگی» / «سه روزه» کارت‌های روزِ دانش‌آموز؛ نمای پیش‌فرض همان شبکهٔ ماه است.
(function () {
  "use strict";
  var KEY = "sd_view";
  Array.prototype.forEach.call(document.querySelectorAll("[data-sd]"), function (root) {
    var cards = Array.prototype.slice.call(root.querySelectorAll(".sd-card"));
    var buttons = root.querySelectorAll("[data-sd-view]");
    if (!cards.length) return;
    var anchor = cards.findIndex(function (c) { return c.hasAttribute("data-today"); });
    if (anchor < 0) anchor = 0;
    var week = cards[anchor].getAttribute("data-wk");

    function apply(view) {
      var start = Math.min(Math.max(anchor - 1, 0), Math.max(cards.length - 3, 0));
      cards.forEach(function (c, i) {
        var show = view === "week" ? c.getAttribute("data-wk") === week
          : view === "three" ? (i >= start && i < start + 3) : true;
        c.hidden = !show;
      });
      Array.prototype.forEach.call(buttons, function (b) {
        b.setAttribute("aria-pressed", b.getAttribute("data-sd-view") === view ? "true" : "false");
      });
    }
    function save(view) { try { window.localStorage.setItem(KEY, view); } catch (e) { /* private mode */ } }

    Array.prototype.forEach.call(buttons, function (b) {
      b.addEventListener("click", function () {
        var v = b.getAttribute("data-sd-view");
        if (b.getAttribute("aria-pressed") === "true") v = "month"; // دوباره زدن = برگشت به شبکهٔ ماه
        apply(v); save(v);
      });
    });
    var saved = "month";
    try { saved = window.localStorage.getItem(KEY) || "month"; } catch (e) { /* ignore */ }
    apply(saved === "week" || saved === "three" ? saved : "month");
  });
})();
