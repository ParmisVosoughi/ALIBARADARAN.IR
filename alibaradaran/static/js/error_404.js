// Builds the pixel-art "404" digits and walking-cat sprite from simple
// data-bitmap grids (rows of 0/1, comma-separated), then layers on two
// interactive touches: the digit blocks shy away from the cursor (magnetic
// repel) and a spotlight sweeps a hidden dot-grid out of the dark as the
// pointer moves. Lives in its own external file for the same CSP reason as
// page_transition.js (default-src 'self', no 'unsafe-inline' for scripts).
(function () {
  "use strict";

  function ready(fn) {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", fn);
    } else {
      fn();
    }
  }

  function buildPixelGrid(el) {
    var bitmap = el.getAttribute("data-bitmap");
    if (!bitmap) return;
    var rows = bitmap.split(",");
    var frag = document.createDocumentFragment();
    rows.forEach(function (row, r) {
      for (var c = 0; c < row.length; c++) {
        if (row[c] !== "1") continue;
        var px = document.createElement("span");
        px.style.gridColumn = String(c + 1);
        px.style.gridRow = String(r + 1);
        frag.appendChild(px);
      }
    });
    el.appendChild(frag);
  }

  ready(function () {
    var body = document.querySelector("body.err404-body");
    if (!body) return;

    // Pixel art is built regardless of motion/pointer support -- only the
    // interactive extras below are gated behind those checks.
    var pixelEls = Array.prototype.slice.call(document.querySelectorAll("[data-bitmap]"));
    pixelEls.forEach(buildPixelGrid);

    var digitWrappers = Array.prototype.slice.call(document.querySelectorAll(".err404-pixel-digit"));
    if (!digitWrappers.length) return;

    var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var pointerFine = window.matchMedia && window.matchMedia("(pointer: fine)").matches;
    if (reduceMotion || !pointerFine) return; // static, calm fallback for touch/reduced-motion

    var REPEL_RADIUS = 220; // px
    var MAX_PUSH = 34; // px
    var raf = null;
    var lastX = null, lastY = null;

    function updateSpotlight(x, y) {
      body.style.setProperty("--err404-mx", x + "px");
      body.style.setProperty("--err404-my", y + "px");
    }

    function updateDigits(x, y) {
      digitWrappers.forEach(function (el) {
        var rect = el.getBoundingClientRect();
        var cx = rect.left + rect.width / 2;
        var cy = rect.top + rect.height / 2;
        var dx = cx - x;
        var dy = cy - y;
        var dist = Math.sqrt(dx * dx + dy * dy);
        if (dist < REPEL_RADIUS) {
          var strength = (1 - dist / REPEL_RADIUS) * MAX_PUSH;
          var angle = Math.atan2(dy, dx);
          var tx = Math.cos(angle) * strength;
          var ty = Math.sin(angle) * strength;
          el.style.transform = "translate(" + tx.toFixed(1) + "px, " + ty.toFixed(1) + "px)";
        } else {
          el.style.transform = "";
        }
      });
    }

    function tick() {
      raf = null;
      if (lastX === null) return;
      updateSpotlight(lastX, lastY);
      updateDigits(lastX, lastY);
    }

    function onPointerMove(event) {
      lastX = event.clientX;
      lastY = event.clientY;
      if (!raf) raf = requestAnimationFrame(tick);
    }

    function onPointerLeave() {
      lastX = null;
      lastY = null;
      digitWrappers.forEach(function (el) { el.style.transform = ""; });
    }

    document.addEventListener("mousemove", onPointerMove);
    document.addEventListener("mouseleave", onPointerLeave);
  });
})();
