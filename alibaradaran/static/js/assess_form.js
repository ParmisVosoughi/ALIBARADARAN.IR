// UX آزمون‌های سؤال‌به‌سؤال: رفتن خودکار به سؤال بعد، شمارندهٔ پاسخ‌ها، پیش‌نویس خودکار (قطع نت/بستن تب)،
// هشدار خروج، و هدایت به اولین سؤال بی‌پاسخ هنگام ثبت. (فایل جدا چون CSP اسکریپت inline را می‌بندد.)
(function () {
  "use strict";
  var form = document.querySelector("form.assessment-form");
  if (!form) return;
  var KEY = "assess_draft_v1:" + location.pathname, TTL = 24 * 3600 * 1000;
  var cards = [].slice.call(form.querySelectorAll(".question-card"));
  var counter = form.querySelector(".assess-count");
  var submitting = false, dirty = false;

  function answered(card) { return !!card.querySelector(".q-opt:checked"); }
  function names() { var m = {}; cards.forEach(function (c) { var r = c.querySelector(".q-opt"); if (r) m[r.name] = c; }); return m; }

  function updateCount() {
    var n = cards.filter(answered).length;
    if (counter) counter.textContent = "پاسخ‌داده‌شده: " + n.toLocaleString("fa-IR") + " از " + cards.length.toLocaleString("fa-IR");
  }
  function saveDraft() {
    var d = {};
    form.querySelectorAll(".q-opt:checked").forEach(function (r) { d[r.name] = r.value; });
    try { localStorage.setItem(KEY, JSON.stringify({ t: Date.now(), d: d })); } catch (e) {}
  }
  function clearDraft() { try { localStorage.removeItem(KEY); } catch (e) {} }
  function restoreDraft() {
    var raw; try { raw = localStorage.getItem(KEY); } catch (e) { return; }
    if (!raw) return;
    var o; try { o = JSON.parse(raw); } catch (e) { return; }
    if (!o || Date.now() - o.t > TTL) { clearDraft(); return; }
    Object.keys(o.d || {}).forEach(function (name) {
      var group = form.querySelectorAll('input.q-opt[name="' + name + '"]');
      if (!group.length || form.querySelector('input.q-opt[name="' + name + '"]:checked')) return;
      group.forEach(function (r) { if (r.value === o.d[name]) r.checked = true; });
    });
  }
  function scrollToCard(card) {
    if (!card) return;
    try { card.scrollIntoView({ behavior: "smooth", inline: "center", block: "nearest" }); }
    catch (e) { card.scrollIntoView(); }
  }

  restoreDraft(); updateCount();

  form.addEventListener("change", function (e) {
    if (!e.target.classList || !e.target.classList.contains("q-opt")) return;
    dirty = true; updateCount(); saveDraft();
    var card = e.target.closest(".question-card"), i = cards.indexOf(card), next = null;
    for (var k = i + 1; k < cards.length; k++) { if (!answered(cards[k])) { next = cards[k]; break; } }
    if (next) setTimeout(function () { scrollToCard(next); }, 220);
  });

  form.addEventListener("submit", function (e) {
    if (submitting) { e.preventDefault(); return; }
    var missing = cards.filter(function (c) { return !answered(c) && c.querySelector(".q-opt[required]"); });
    var box = form.querySelector(".assess-error");
    if (missing.length) {
      e.preventDefault();
      if (!box) {
        box = document.createElement("div");
        box.className = "flash error assess-error"; box.setAttribute("role", "alert");
        form.querySelector(".sticky-actions").insertAdjacentElement("beforebegin", box);
      }
      box.textContent = missing.length.toLocaleString("fa-IR") + " سؤال بی‌پاسخ مانده است؛ به اولین مورد می‌رویم.";
      missing[0].classList.add("is-missing");
      scrollToCard(missing[0]);
      var r = missing[0].querySelector(".q-opt"); if (r) try { r.focus({ preventScroll: true }); } catch (x) {}
      return;
    }
    submitting = true; clearDraft();
  });

  form.addEventListener("change", function (e) {
    var c = e.target.closest && e.target.closest(".is-missing"); if (c) c.classList.remove("is-missing");
  });
  window.addEventListener("beforeunload", function (e) {
    if (dirty && !submitting) { e.preventDefault(); e.returnValue = ""; }
  });
  window.addEventListener("pageshow", function (e) { if (e.persisted) { submitting = false; updateCount(); } });
})();
