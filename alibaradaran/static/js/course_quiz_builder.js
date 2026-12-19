(function () {
  var hidden = document.getElementById("questions_json"), list = document.getElementById("crs-qlist"),
      addBtn = document.getElementById("crs-qadd"), form = document.getElementById("crs-vform");
  if (!hidden || !list) return;
  var qs = [];
  try { qs = JSON.parse(hidden.value || "[]"); } catch (e) { qs = []; }
  if (!Array.isArray(qs)) qs = [];

  function el(tag, attrs, text) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    if (text) n.textContent = text;
    return n;
  }
  function render() {
    list.textContent = "";
    qs.forEach(function (q, qi) {
      q.options = Array.isArray(q.options) ? q.options : ["", ""];
      var box = el("fieldset", { "class": "panel crs-qb" });
      var head = el("div", { "class": "crs-qb-head" });
      head.appendChild(el("b", {}, "سوال " + (qi + 1)));
      var rm = el("button", { type: "button", "class": "button sm danger" }, "حذف سوال");
      rm.onclick = function () { qs.splice(qi, 1); render(); };
      head.appendChild(rm);
      box.appendChild(head);
      var t = el("textarea", { rows: "2", maxlength: "500", placeholder: "متن سوال" });
      t.value = q.text || "";
      t.oninput = function () { q.text = t.value; };
      box.appendChild(t);
      q.options.forEach(function (o, oi) {
        var row = el("div", { "class": "crs-opt" });
        var r = el("input", { type: "radio", name: "correct" + qi, title: "گزینهٔ صحیح" });
        r.checked = Number(q.correct) === oi;
        r.onchange = function () { q.correct = oi; };
        var i = el("input", { type: "text", maxlength: "300", placeholder: "گزینه " + (oi + 1) });
        i.value = o;
        i.oninput = function () { q.options[oi] = i.value; };
        row.appendChild(r); row.appendChild(i);
        if (q.options.length > 2) {
          var x = el("button", { type: "button", "class": "button sm", "aria-label": "حذف گزینه" }, "×");
          x.onclick = function () { q.options.splice(oi, 1); if (Number(q.correct) === oi) q.correct = -1; else if (Number(q.correct) > oi) q.correct -= 1; render(); };
          row.appendChild(x);
        }
        box.appendChild(row);
      });
      if (q.options.length < 6) {
        var ao = el("button", { type: "button", "class": "button sm" }, "+ گزینه");
        ao.onclick = function () { q.options.push(""); render(); };
        box.appendChild(ao);
      }
      var ex = el("input", { type: "text", maxlength: "500", placeholder: "توضیح پاسخ درست (اختیاری)" });
      ex.value = q.explanation || "";
      ex.oninput = function () { q.explanation = ex.value; };
      box.appendChild(ex);
      box.appendChild(el("p", { "class": "helper" }, "دکمهٔ رادیویی کنار هر گزینه = پاسخ صحیح"));
      list.appendChild(box);
    });
  }
  addBtn.onclick = function () { qs.push({ text: "", options: ["", "", "", ""], correct: -1, explanation: "" }); render(); };
  form.addEventListener("submit", function () {
    var sb = form.querySelector("button[type=submit]");
    if (sb) { setTimeout(function () { sb.disabled = true; sb.textContent = "در حال ذخیره/آپلود… لطفاً صبر کنید"; }, 0); }
    hidden.value = JSON.stringify(qs.filter(function (q) { return (q.text || "").trim() || (q.options || []).some(function (o) { return (o || "").trim(); }); }).map(function (q) {
      var map = [], opts = [];
      q.options.forEach(function (o, i) { if ((o || "").trim()) { map[i] = opts.length; opts.push(o.trim()); } });
      return { text: (q.text || "").trim(), options: opts, correct: map[Number(q.correct)] === undefined ? -1 : map[Number(q.correct)], explanation: (q.explanation || "").trim() };
    }));
  });
  render();
})();
