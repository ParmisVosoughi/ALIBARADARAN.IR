/* Study-plan form (counselor): پایه → (رشته) → درس → فصل → مبحث.
 * Data comes from static/data/study_catalog.json (Lernito topic tree).
 * Progressive enhancement: the original text inputs (#id_chapter, #id_topic)
 * remain the submitted fields; without JS or a catalog they work as before. */
(function () {
  "use strict";
  var script = document.currentScript;
  var catalogUrl = script && script.getAttribute("data-catalog");
  var grade = document.getElementById("id_grade");
  var subject = document.getElementById("id_subject");
  var fieldSel = document.getElementById("id_field");
  var fieldWrap = document.getElementById("plan_field_wrap");
  var chapterInput = document.getElementById("id_chapter");
  var topicInput = document.getElementById("id_topic");
  if (!catalogUrl || !grade || !subject || !fieldSel || !chapterInput || !topicInput) return;

  var chapterLabel = chapterInput.closest("label");
  var topicLabel = topicInput.closest("label");
  var OTHER = "سایر";
  var TOPIC_SEP = "، ";
  var CHAPTER_MAX = 200, TOPIC_MAX = 300;
  var catalog = null;
  var defaultSubjectOptions = Array.prototype.map.call(subject.options, function (o) {
    return { value: o.value, text: o.textContent };
  });
  var chapterSelect = null, topicBox = null, pendingInitial = true;

  function el(tag, attrs, text) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    if (text != null) n.textContent = text;
    return n;
  }
  function setOptions(select, options, placeholder) {
    select.textContent = "";
    select.appendChild(el("option", { value: "" }, placeholder));
    options.forEach(function (o) {
      var value = typeof o === "string" ? o : o.value;
      var text = typeof o === "string" ? o : o.text;
      select.appendChild(el("option", { value: value }, text));
    });
  }
  function fieldsForGrade(g) {
    return Object.keys(catalog).filter(function (f) { return catalog[f][g]; });
  }
  function scopedFields(g) {
    return fieldSel.value && catalog[fieldSel.value] && catalog[fieldSel.value][g] ? [fieldSel.value] : fieldsForGrade(g);
  }
  function subjectsFor(g) {
    var seen = {}, out = [];
    scopedFields(g).forEach(function (f) {
      Object.keys(catalog[f][g]).forEach(function (s) { if (!seen[s]) { seen[s] = 1; out.push(s); } });
    });
    return out;
  }
  function chaptersFor(g, s) { // {chapter: [topics]} merged over the selected رشته(s)
    var out = {};
    scopedFields(g).forEach(function (f) {
      var chapters = (catalog[f][g] || {})[s] || {};
      Object.keys(chapters).forEach(function (c) {
        var list = out[c] || (out[c] = []);
        chapters[c].forEach(function (t) { if (list.indexOf(t) < 0) list.push(t); });
      });
    });
    return out;
  }

  function clearPicker() {
    if (chapterSelect) { chapterSelect.parentNode.remove(); chapterSelect = null; }
    if (topicBox) { topicBox.remove(); topicBox = null; }
    chapterLabel.hidden = false;
    topicLabel.hidden = false;
  }

  function renderChapters(keepInitial) {
    var g = grade.value, s = subject.value;
    var chapters = catalog && g && s && s !== OTHER ? chaptersFor(g, s) : {};
    var names = Object.keys(chapters);
    clearPicker();
    if (!names.length) return; // free-text inputs stay visible
    var initialChapter = keepInitial ? chapterInput.value : "";
    chapterLabel.hidden = true;
    var wrap = el("label", { "for": "plan_chapter_select" }, "فصل");
    chapterSelect = el("select", { id: "plan_chapter_select" });
    setOptions(chapterSelect, names, "انتخاب فصل / درس (اختیاری)");
    wrap.appendChild(chapterSelect);
    chapterLabel.parentNode.insertBefore(wrap, chapterLabel);
    if (initialChapter && names.indexOf(initialChapter) >= 0) chapterSelect.value = initialChapter;
    chapterInput.value = chapterSelect.value;
    chapterSelect.addEventListener("change", function () {
      chapterInput.value = chapterSelect.value;
      topicInput.value = "";
      renderTopics(chapters, false);
    });
    renderTopics(chapters, keepInitial);
  }

  function renderTopics(chapters, keepInitial) {
    if (topicBox) { topicBox.remove(); topicBox = null; }
    var topics = chapters[chapterSelect ? chapterSelect.value : ""] || [];
    if (!topics.length) { // nothing to pick: let the counselor type a topic
      topicLabel.hidden = false;
      return;
    }
    topicLabel.hidden = true;
    var chosen = keepInitial && topicInput.value ? topicInput.value.split(TOPIC_SEP) : [];
    topicBox = el("fieldset", { "class": "plan-topics" });
    topicBox.appendChild(el("legend", {}, "مبحث‌ها (می‌توانید چند مورد انتخاب کنید)"));
    var hint = el("span", { "class": "helper" }, "");
    topics.forEach(function (t, i) {
      var id = "plan_topic_" + i;
      var row = el("label", { "for": id, "class": "plan-check" });
      var box = el("input", { type: "checkbox", id: id });
      box.value = t;
      box.checked = chosen.indexOf(t) >= 0;
      row.appendChild(box);
      row.appendChild(document.createTextNode(" " + t));
      topicBox.appendChild(row);
    });
    topicBox.appendChild(hint);
    topicBox.addEventListener("change", function (ev) {
      var picked = Array.prototype.map.call(topicBox.querySelectorAll("input:checked"), function (b) { return b.value; });
      if (picked.join(TOPIC_SEP).length > TOPIC_MAX) {
        ev.target.checked = false;
        picked = picked.filter(function (v) { return v !== ev.target.value; });
        hint.textContent = "حداکثر طول مبحث‌ها پر شد؛ برای بقیه یک برنامهٔ جدید ثبت کنید.";
      } else {
        hint.textContent = "";
      }
      topicInput.value = picked.join(TOPIC_SEP);
    });
    topicInput.value = chosen.filter(function (v) { return topics.indexOf(v) >= 0; }).join(TOPIC_SEP);
    topicLabel.parentNode.parentNode.insertBefore(topicBox, topicLabel.parentNode.nextSibling);
  }

  function renderSubjects(keepInitial) {
    var g = grade.value;
    var initial = keepInitial ? subject.getAttribute("data-initial") : "";
    if (!catalog || !fieldsForGrade(g).length) { // هفتم–نهم or nothing chosen: original list
      fieldWrap.hidden = true;
      fieldSel.value = "";
      setOptions(subject, defaultSubjectOptions.slice(1), "انتخاب درس");
    } else {
      fieldWrap.hidden = false;
      var subjects = subjectsFor(g);
      setOptions(subject, subjects.concat([OTHER]), "انتخاب درس");
    }
    if (initial) subject.value = initial;
    if (subject.value !== initial && initial) subject.value = "";
    renderChapters(keepInitial);
  }

  function renderFields(keepInitial) {
    var g = grade.value;
    var current = keepInitial ? fieldSel.getAttribute("data-initial") : "";
    setOptions(fieldSel, catalog ? fieldsForGrade(g) : [], "همهٔ رشته‌ها");
    if (current) fieldSel.value = current;
  }

  function onGradeChange(keepInitial) {
    renderFields(keepInitial);
    renderSubjects(keepInitial);
  }

  grade.addEventListener("change", function () { onGradeChange(false); });
  fieldSel.addEventListener("change", function () {
    var keep = subject.value;
    renderSubjects(false);
    if (keep) { subject.value = keep; if (subject.value) renderChapters(false); }
  });
  subject.addEventListener("change", function () {
    chapterInput.value = "";
    topicInput.value = "";
    renderChapters(false);
  });

  fetch(catalogUrl, { credentials: "same-origin" })
    .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(function (data) {
      catalog = data;
      onGradeChange(pendingInitial);
      pendingInitial = false;
    })
    .catch(function () { /* keep the plain inputs */ });
})();
