// ثبت گزارش دانش‌آموز در پاپ‌آپ وسط صفحه (بدون JS لینک‌ها همچنان به صفحهٔ کامل می‌روند).
(function () {
  "use strict";
  if (typeof HTMLDialogElement === "undefined") return;
  var RE = /^\/student\/plan\/(\d+)\/?$/;
  var dlg = null, body = null, current = null;

  function build() {
    if (dlg) return;
    dlg = document.createElement("dialog");
    dlg.className = "sr";
    dlg.setAttribute("aria-labelledby", "sr-title");
    dlg.innerHTML = '<div class="sr-bar"><strong>ثبت گزارش</strong><button class="sr-x" type="button" data-sr-close aria-label="بستن">×</button></div>' +
      '<div class="sr-body" aria-live="polite"></div>';
    document.body.appendChild(dlg);
    body = dlg.querySelector(".sr-body");
    dlg.addEventListener("click", function (e) {
      if (e.target === dlg || (e.target.closest && e.target.closest("[data-sr-close]"))) dlg.close();
    });
    dlg.addEventListener("submit", onSubmit);
  }

  function showError(list) {
    var box = body.querySelector(".sr-errors");
    if (!box) {
      box = document.createElement("div");
      box.className = "sr-errors flash error";
      box.setAttribute("role", "alert");
      body.insertBefore(box, body.firstChild);
    }
    box.innerHTML = "";
    list.forEach(function (t) { var p = document.createElement("p"); p.textContent = t; box.appendChild(p); });
    body.scrollTop = 0;
  }

  function onSubmit(e) {
    var form = e.target;
    if (!form || form.tagName !== "FORM") return;
    e.preventDefault();
    var btn = form.querySelector('button[type="submit"]');
    if (btn) btn.disabled = true;
    fetch(form.getAttribute("action"), {
      method: "POST", body: new FormData(form), credentials: "same-origin",
      headers: { "X-Requested-With": "XMLHttpRequest", "Accept": "application/json" }
    }).then(function (r) {
      return r.json().then(function (j) { return { ok: r.ok, j: j }; });
    }).then(function (res) {
      if (res.ok && res.j.ok) { dlg.close(); window.location.reload(); return; }
      showError((res.j && res.j.errors) || ["ذخیره انجام نشد؛ دوباره تلاش کن."]);
      if (btn) btn.disabled = false;
    }).catch(function () {
      showError(["ارتباط با سرور برقرار نشد؛ دوباره تلاش کن."]);
      if (btn) btn.disabled = false;
    });
  }

  function open(a, id) {
    build();
    current = id;
    body.innerHTML = '<p class="muted sr-loading">در حال بارگذاری…</p>';
    if (!dlg.open) dlg.showModal();
    fetch("/student/plan/" + id + "/modal", { credentials: "same-origin", headers: { "X-Requested-With": "XMLHttpRequest" } })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
      .then(function (html) { if (current === id) body.innerHTML = html; })
      .catch(function () { dlg.close(); window.location.href = a.href; }); // fallback: full page
  }

  document.addEventListener("click", function (e) {
    if (e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    var a = e.target.closest && e.target.closest("a[href]");
    if (!a || a.hasAttribute("data-day")) return; // data-day = opens the day sheet (student_home.js)
    var m = RE.exec(a.getAttribute("href"));
    if (!m) return;
    e.preventDefault();
    open(a, m[1]);
  });
})();
