(function () {
  var box = document.getElementById("crs-player"), v = document.getElementById("crs-video");
  if (!box || !v) return;
  var msg = document.getElementById("crs-msg"), btn = document.getElementById("crs-quiz-btn");
  var played = 0, last = null, sent = false, done = box.dataset.watched === "1";
  var duration = parseInt(box.dataset.duration || "0", 10);
  v.addEventListener("timeupdate", function () {
    if (v.paused || v.seeking) { last = null; return; }
    if (last !== null) { var d = v.currentTime - last; if (d > 0 && d < 1.6) played += d; }
    last = v.currentTime;
  });
  ["pause", "seeking", "waiting"].forEach(function (e) { v.addEventListener(e, function () { last = null; }); });
  v.addEventListener("ended", function () {
    if (done || sent) return;
    sent = true;
    var fd = new FormData();
    fd.append("csrf_token", box.dataset.csrf);
    fd.append("played", Math.floor(played));
    fetch(box.dataset.watchUrl, { method: "POST", body: fd, credentials: "same-origin" })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (res) {
        if (!res.ok || !res.j.ok) { sent = false; msg.textContent = (res.j && res.j.error) || "خطا در ثبت؛ دوباره تلاش کنید."; return; }
        done = true;
        btn.hidden = false;
        msg.textContent = box.dataset.hasQuiz === "1" ? "آفرین! حالا آزمون را شروع کن." : "آفرین! این جلسه تمام شد.";
        if (res.j.passed && box.dataset.hasQuiz !== "1") { setTimeout(function () { location.href = box.dataset.doneUrl; }, 1500); }
      })
      .catch(function () { sent = false; msg.textContent = "ارتباط برقرار نشد؛ دوباره تلاش کنید."; });
  });
})();
