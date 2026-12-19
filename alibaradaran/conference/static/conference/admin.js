(function () {
  var row = document.querySelector("tr[data-hl]") || document.getElementById("cf-selected");
  if (row && row.scrollIntoView) row.scrollIntoView({ block: "center", behavior: "smooth" });
})();
