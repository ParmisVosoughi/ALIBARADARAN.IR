(function () {
  var root = document.getElementById("sem-form");
  if (!root) return;
  var TYPES = JSON.parse(root.getAttribute("data-types"));
  var fields = JSON.parse(document.getElementById("sem-fields-data").textContent);
  var hidden = document.getElementById("form_fields_json");
  var list = document.getElementById("sem-list");
  var steps = [].slice.call(root.querySelectorAll(".sem-step"));
  var dots = [].slice.call(document.querySelectorAll(".sem-steps li"));
  var sel = 0, cur = 0;
  var sid = root.getAttribute("data-sid");
  var filesBox = document.getElementById("fd-files");
  var fileInputs = {}, previews = {};
  function newUid() { return "p" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4); }
  fields.forEach(function (f) { if (f.type === "product") { f.items = f.items || []; f.items.forEach(function (it) { it.uid = it.uid || newUid(); }); } });
  var el = function (id) { return document.getElementById(id); };
  var inp = { type: el("fd-type"), label: el("fd-label"), help: el("fd-help"), req: el("fd-req"), opts: el("fd-opts") };
  var CHOICE = { select: 1, radio: 1, checkbox: 1 };
  var OPTS_HELP = { select: "هر گزینه در یک خط", radio: "هر گزینه در یک خط؛ حداقل دو گزینه (کاربر فقط یکی را انتخاب می‌کند)", checkbox: "هر گزینه در یک خط؛ حداقل دو گزینه (کاربر می‌تواند چند گزینه انتخاب کند)" };
  function optsUi(type) { el("fd-opts-wrap").hidden = !CHOICE[type]; if (CHOICE[type]) el("fd-opts-help").textContent = OPTS_HELP[type]; }
  var itemsWrap = el("fd-items-wrap"), itemsList = el("fd-items");
  // کادر «دلیل/توضیح»: با انتخاب گزینه‌های تعیین‌شده، یک کادر متن زیر سؤال باز می‌شود
  var why = { wrap: el("fd-why-wrap"), on: el("fd-why-on"), box: el("fd-why"), prompt: el("fd-why-prompt"), trig: el("fd-why-trig"), req: el("fd-why-req") };
  function renderTrig(f) {
    why.trig.textContent = "";
    var fu = f.followup || {}, tr = fu.triggers || [];
    (f.options || []).forEach(function (o) {
      var lab = make("label"), cb = make("input"); cb.type = "checkbox"; cb.checked = tr.indexOf(o) !== -1;
      cb.addEventListener("change", function () {
        var fu2 = f.followup = f.followup || { enabled: true, prompt: "", required: true, triggers: [] };
        fu2.triggers = (f.options || []).filter(function (x) { return x === o ? cb.checked : (fu2.triggers || []).indexOf(x) !== -1; });
        sync();
      });
      lab.appendChild(cb); lab.appendChild(make("span", "", o)); why.trig.appendChild(lab);
    });
  }
  function whyUi(f) {
    var isC = !!CHOICE[f.type], fu = f.followup || {};
    why.wrap.hidden = !isC || !!root.getAttribute("data-conf");
    why.on.checked = !!fu.enabled; why.box.hidden = !isC || !why.on.checked;
    why.prompt.value = fu.prompt || ""; why.req.checked = fu.required !== false;
    renderTrig(f);
  }

  function go(n) {
    cur = Math.max(0, Math.min(steps.length - 1, n));
    steps.forEach(function (s, i) { s.classList.toggle("is-active", i === cur); });
    dots.forEach(function (d, i) { d.classList.toggle("is-active", i === cur); d.classList.toggle("is-done", i < cur); });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  function sync() { hidden.value = JSON.stringify(fields); }
  function make(tag, cls, txt) { var e = document.createElement(tag); if (cls) e.className = cls; if (txt) e.textContent = txt; return e; }
  function render() {
    list.textContent = "";
    fields.forEach(function (f, i) {
      var li = make("li", "sem-field" + (i === sel ? " is-selected" : ""));
      var m = make("div", "sem-field-main");
      m.appendChild(make("b", "", f.label));
      m.appendChild(make("small", "", TYPES[f.type] + " • " + (f.required ? "اجباری" : "اختیاری")));
      var a = make("div", "sem-field-acts");
      [["↑", -1], ["↓", 1]].forEach(function (d) {
        var b = make("button", "", d[0]); b.type = "button"; b.setAttribute("aria-label", d[1] < 0 ? "بالا" : "پایین");
        b.onclick = function (e) { e.stopPropagation(); var j = i + d[1]; if (j < 0 || j >= fields.length) return; var t = fields[i]; fields[i] = fields[j]; fields[j] = t; sel = j; render(); };
        a.appendChild(b);
      });
      var del = make("button", "danger", "حذف"); del.type = "button";
      del.onclick = function (e) { e.stopPropagation(); if (fields.length < 2 && !root.getAttribute("data-conf")) return; fields.splice(i, 1); sel = Math.max(0, Math.min(sel, fields.length - 1)); render(); };
      a.appendChild(del);
      li.appendChild(m); li.appendChild(a);
      li.onclick = function () { sel = i; render(); };
      list.appendChild(li);
    });
    var f = fields[sel] || { type: "short_text", label: "", help: "", required: false, options: [] };
    inp.type.value = f.type; inp.label.value = f.label; inp.help.value = f.help || "";
    inp.req.checked = !!f.required; inp.opts.value = (f.options || []).join("\n");
    optsUi(f.type); whyUi(f);
    itemsWrap.hidden = f.type !== "product";
    renderItems();
    sync();
  }
  function imgUrl(it) {
    if (previews[it.uid]) return previews[it.uid];
    return it.image && sid ? "/seminars/" + sid + "/product/" + it.image : "";
  }
  function renderItems() {
    itemsList.textContent = "";
    var f = fields[sel];
    if (!f || f.type !== "product") return;
    f.items = f.items || [];
    f.items.forEach(function (it, i) {
      var li = make("li", "sem-item");
      var pic = make("button", "sem-item-pic"); pic.type = "button"; pic.setAttribute("aria-label", "انتخاب عکس برای " + (it.name || "گزینه"));
      var url = imgUrl(it);
      if (url) { var im = make("img"); im.src = url; im.alt = ""; pic.appendChild(im); } else { pic.appendChild(make("span", "", "+ عکس")); }
      pic.onclick = function () {
        var inp = fileInputs[it.uid];
        if (!inp) {
          inp = document.createElement("input"); inp.type = "file"; inp.name = "pimg_" + it.uid; inp.accept = "image/jpeg,image/png";
          filesBox.appendChild(inp); fileInputs[it.uid] = inp;
          inp.addEventListener("change", function () {
            if (inp.files && inp.files[0]) {
              // CSP فقط data: را برای عکس مجاز می‌داند، پس blob: استفاده نمی‌شود
              var rd = new FileReader();
              rd.onload = function () { previews[it.uid] = rd.result; renderItems(); };
              rd.readAsDataURL(inp.files[0]);
            }
          });
        }
        inp.click();
      };
      var name = make("input"); name.type = "text"; name.maxLength = 80; name.placeholder = "نام جزوه / کتاب"; name.value = it.name || "";
      name.addEventListener("input", function () { it.name = name.value; sync(); });
      var del = make("button", "danger", "حذف"); del.type = "button";
      del.onclick = function () { f.items.splice(i, 1); var inp = fileInputs[it.uid]; if (inp) { inp.remove(); delete fileInputs[it.uid]; } renderItems(); sync(); };
      li.appendChild(pic); li.appendChild(name); li.appendChild(del); itemsList.appendChild(li);
    });
  }
  el("fd-item-add").onclick = function () {
    var f = fields[sel]; if (!f || f.type !== "product" || (f.items || []).length >= 12) return;
    f.items = f.items || []; f.items.push({ uid: newUid(), name: "", image: "" }); renderItems(); sync();
  };
  function edit() {
    var f = fields[sel]; if (!f) return;
    f.type = inp.type.value; f.label = inp.label.value; f.help = inp.help.value; f.required = inp.req.checked;
    f.options = CHOICE[f.type] ? inp.opts.value.split("\n").map(function (x) { return x.trim(); }).filter(Boolean) : [];
    optsUi(f.type);
    if (CHOICE[f.type] && root.getAttribute("data-conf")) { delete f.followup; why.wrap.hidden = true; }
    else if (CHOICE[f.type]) {
      var old = f.followup || {};
      f.followup = { enabled: why.on.checked, prompt: why.prompt.value, required: why.req.checked,
                     triggers: (old.triggers || []).filter(function (t) { return f.options.indexOf(t) !== -1; }) };
      why.wrap.hidden = false; why.box.hidden = !why.on.checked; renderTrig(f);
    } else { delete f.followup; why.wrap.hidden = true; }
    if (f.type !== "product") f.items = []; else f.items = f.items || [];
    var wasHidden = itemsWrap.hidden; itemsWrap.hidden = f.type !== "product";
    if (wasHidden && !itemsWrap.hidden) renderItems();
    var b = list.children[sel];
    if (b) { b.querySelector("b").textContent = f.label; b.querySelector("small").textContent = TYPES[f.type] + " • " + (f.required ? "اجباری" : "اختیاری"); }
    sync();
  }
  ["input", "change"].forEach(function (ev) { [inp.type, inp.label, inp.help, inp.req, inp.opts, why.on, why.prompt, why.req].forEach(function (x) { x.addEventListener(ev, edit); }); });
  var MAX_FIELDS = parseInt(root.getAttribute("data-max-fields"), 10) || 200;
  el("fd-add").onclick = function () {
    if (fields.length >= MAX_FIELDS) return;
    fields.push({ label: "فیلد جدید", type: "short_text", required: false, help: "", options: [], items: [] });
    sel = fields.length - 1; render();
  };

  // ───── اعتبارسنجی سمت کاربر: نمایش دقیق فیلدهای خالی ─────
  var summary = el("sem-summary");
  function val(name) { var x = root.querySelector('[name="' + name + '"]'); return x ? x.value.trim() : ""; }
  function clearErrors() {
    root.querySelectorAll(".sem-err[data-js]").forEach(function (e) { e.remove(); });
    root.querySelectorAll(".sem-invalid").forEach(function (e) { e.classList.remove("sem-invalid"); });
    summary.hidden = true; summary.textContent = "";
  }
  function flag(target, msg, list, step) {
    if (target) {
      target.classList.add("sem-invalid");
      var host = target.closest("label, fieldset, .sem-time") || target.parentNode;
      var err = make("span", "sem-err", msg); err.setAttribute("data-js", "1");
      host.appendChild(err);
    }
    list.push({ msg: msg, step: step, target: target });
  }
  function validate() {
    clearErrors();
    var bad = [], q = function (n) { return root.querySelector('[name="' + n + '"]'); };
    // بخش‌های اختیاری فقط وقتی کلیدشان روشن است بررسی می‌شوند (قبلاً فیلدِ پنهان خطا می‌داد و فرم هرگز منتشر نمی‌شد)
    var useOn = function (k) { var c = q("use_" + k); return !!(c && c.checked); };
    [["title", "عنوان فرم"], ["description", "توضیحات و معرفی"]].forEach(function (a) {
      if (!val(a[0])) flag(q(a[0]), a[1] + " را وارد کنید.", bad, 0);
    });
    if (useOn("date") && !val("event_date")) flag(q("event_date"), "تاریخ برگزاری را انتخاب کنید یا کلید «نمایش تاریخ» را خاموش کنید.", bad, 0);
    if (useOn("time")) {
      if (!val("start_time")) flag(q("start_time"), "ساعت شروع را وارد کنید یا کلید «نمایش ساعت» را خاموش کنید.", bad, 0);
      if (val("end_time") && val("start_time") && val("end_time") <= val("start_time")) flag(q("end_time"), "ساعت پایان باید بعد از ساعت شروع باشد.", bad, 0);
    }
    if (useOn("capacity")) {
      var cap = parseInt(val("capacity").replace(/[۰-۹]/g, function (d) { return "۰۱۲۳۴۵۶۷۸۹".indexOf(d); }), 10);
      if (!val("capacity")) flag(q("capacity"), "ظرفیت ثبت‌نام را وارد کنید یا محدودیت ظرفیت را خاموش کنید.", bad, 0);
      else if (!(cap >= 1)) flag(q("capacity"), "ظرفیت باید یک عدد معتبر باشد.", bad, 0);
    }
    if (useOn("deadline") && !val("registration_deadline")) flag(q("registration_deadline"), "مهلت ثبت‌نام را انتخاب کنید یا آن را خاموش کنید.", bad, 0);
    // مرحله ۲: عنوان تک‌تک فیلدهای فرم ثبت‌نام
    edit();
    fields.forEach(function (f, i) {
      if (!(f.label || "").trim()) {
        var li = list.children[i];
        if (li) li.classList.add("sem-invalid");
        bad.push({ msg: "عنوان فیلد شماره " + (i + 1) + " در طراحی فرم خالی است.", step: 1, field: i });
      } else if (CHOICE[f.type] && !(f.options || []).length) {
        bad.push({ msg: "فیلد «" + f.label + "» حداقل یک گزینه لازم دارد.", step: 1, field: i });
      } else if ((f.type === "radio" || f.type === "checkbox") && f.options.length < 2) {
        bad.push({ msg: "سؤال چندگزینه‌ای «" + f.label + "» حداقل دو گزینه لازم دارد.", step: 1, field: i });
      } else if (CHOICE[f.type] && f.options.filter(function (o, k) { return f.options.indexOf(o) !== k; }).length) {
        bad.push({ msg: "گزینه‌های «" + f.label + "» باید تکراری نباشند.", step: 1, field: i });
      } else if (CHOICE[f.type] && f.followup && f.followup.enabled && !(f.followup.triggers || []).length) {
        bad.push({ msg: "برای «" + f.label + "» مشخص کنید با انتخاب کدام گزینه‌ها کادر دلیل باز شود.", step: 1, field: i });
      } else if (f.type === "product") {
        var its = f.items || [], seen = {};
        if (!its.length) bad.push({ msg: "فیلد «" + f.label + "» حداقل یک گزینه (عکس + نام) لازم دارد.", step: 1, field: i });
        its.forEach(function (it, k) {
          var nm = (it.name || "").trim();
          if (!nm) bad.push({ msg: "نام گزینهٔ " + (k + 1) + " در «" + f.label + "» خالی است.", step: 1, field: i });
          else if (seen[nm]) bad.push({ msg: "نام گزینه‌ها در «" + f.label + "» باید یکتا باشد.", step: 1, field: i });
          seen[nm] = 1;
          var inp = fileInputs[it.uid];
          if (!it.image && !(inp && inp.files && inp.files.length)) bad.push({ msg: "برای گزینهٔ «" + (nm || k + 1) + "» عکس بارگذاری کنید.", step: 1, field: i });
        });
      }
    });
    // مرحله ۳: هزینه
    if (feeToggle && feeToggle.checked) {
      if (!val("fee_amount")) flag(q("fee_amount"), "مبلغ هزینه را وارد کنید.", bad, 2);
      var ci = q("card_image");
      var hasImg = !!(ci && ci.files.length) || !!root.querySelector(".sem-card-img");
      if (!val("card_number") && !hasImg) flag(q("card_number"), "شماره کارت را بنویسید یا عکس کارت را بارگذاری کنید.", bad, 2);
    }
    // مرحله ۳: پیامک خودکار
    var smsToggle = el("sms-toggle");
    if (smsToggle && smsToggle.checked) {
      var anyOn = false;
      root.querySelectorAll(".sms-ev-toggle").forEach(function (cb) {
        if (!cb.checked) return;
        anyOn = true;
        var ev = cb.name.replace("sms_on_", "");
        if (!val("sms_text_" + ev)) flag(q("sms_text_" + ev), "متن پیامک را بنویسید.", bad, 2);
      });
      if (!anyOn) flag(smsToggle, "حداقل یک زمان ارسال پیامک را انتخاب کنید.", bad, 2);
    }
    return bad;
  }
  function showSummary(bad) {
    summary.textContent = "";
    summary.appendChild(make("b", "", "این موارد را تکمیل کنید:"));
    var ul = make("ul");
    bad.forEach(function (b) { ul.appendChild(make("li", "", b.msg)); });
    summary.appendChild(ul);
    summary.hidden = false;
  }
  function jumpToFirst(bad) {
    var first = bad[0]; go(first.step);
    if (first.field !== undefined) { sel = first.field; render(); inp.label.focus(); }
    else if (first.target && first.target.focus) setTimeout(function () { first.target.focus(); }, 50);
  }
  var gAdd = el("grade-add"), gNew = el("grade-new");
  function addGrade() {
    var t = (gNew.value || "").replace(/[,،]+/g, " ").trim(); if (!t) return;
    var box = root.querySelector(".sem-grades"), dup = false;
    [].forEach.call(box.querySelectorAll('input[name="grades"]'), function (c) { if (c.value === t) { c.checked = true; dup = true; } });
    if (!dup) {
      var lab = make("label", "option"), cb = make("input"); cb.type = "checkbox"; cb.name = "grades"; cb.value = t; cb.checked = true;
      lab.appendChild(cb); lab.appendChild(document.createTextNode(" " + t)); box.appendChild(lab);
    }
    gNew.value = ""; gNew.focus();
  }
  if (gAdd) { gAdd.onclick = addGrade; gNew.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); addGrade(); } }); }
  var feeToggle = el("fee-toggle"), feeBox = el("fee-box");
  root.querySelectorAll("[data-go]").forEach(function (b) { b.onclick = function () {
    var d = parseInt(b.getAttribute("data-go"), 10);
    if (d > 0) {
      var bad = validate().filter(function (x) { return x.step === cur; });
      if (bad.length) { showSummary(bad); jumpToFirst(bad); return; }
    }
    clearErrors(); go(cur + d);
  }; });
  var firstErr = root.querySelector(".sem-err");
  if (firstErr) { var s = firstErr.closest(".sem-step"); go(steps.indexOf(s)); }
  var smsTg = el("sms-toggle"), smsBox = el("sms-box");
  if (smsTg && smsBox) smsTg.addEventListener("change", function () { smsBox.hidden = !smsTg.checked; });
  root.querySelectorAll(".sms-ev-toggle").forEach(function (cb) {
    cb.addEventListener("change", function () {
      var t = el(cb.getAttribute("data-sms-target"));
      if (t) { t.hidden = !cb.checked; if (cb.checked) { var ta = t.querySelector("textarea"); if (ta) ta.focus(); } }
    });
  });
  if (feeToggle && feeBox) feeToggle.addEventListener("change", function () { feeBox.hidden = !feeToggle.checked; });
  root.addEventListener("submit", function (e) {
    edit(); sync();
    var bad = validate();
    if (bad.length) { e.preventDefault(); showSummary(bad); jumpToFirst(bad); }
  });
  render(); go(cur);
})();
