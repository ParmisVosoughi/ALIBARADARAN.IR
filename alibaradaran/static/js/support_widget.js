(function () {
  "use strict";
  var root = document.getElementById("support-widget-root");
  if (!root) return;

  var csrfToken = root.dataset.csrf || "";
  var isAuthenticated = root.dataset.authenticated === "1";
  var knownRole = root.dataset.role || "";
  var knownName = root.dataset.name || "";
  var knownRoles = ["COUNSELOR", "SUPERVISOR", "SUPERVISOR_MANAGER", "STUDENT"];

  var fab = document.getElementById("sw-fab");
  var badge = document.getElementById("sw-fab-badge");
  var panel = document.getElementById("sw-panel");
  var closeBtn = document.getElementById("sw-close");
  var startView = document.getElementById("sw-start-view");
  var chatView = document.getElementById("sw-chat-view");
  var startForm = document.getElementById("sw-start-form");
  var chatForm = document.getElementById("sw-chat-form");
  var chatInput = document.getElementById("sw-chat-input");
  var messagesEl = document.getElementById("sw-messages");
  var errorEl = document.getElementById("sw-start-error");
  var closedNote = document.getElementById("sw-closed-note");

  var roleField = startForm.querySelector('[name="role"]');
  var nameField = startForm.querySelector('[name="full_name"]');
  var nameFieldWrap = nameField.closest(".sw-field");
  var roleFieldWrap = roleField.closest(".sw-field");

  if (isAuthenticated && knownRoles.indexOf(knownRole) !== -1) {
    roleField.value = knownRole;
    nameField.value = knownName;
    roleFieldWrap.hidden = true;
    nameFieldWrap.hidden = true;
  }

  var isOpen = false;
  var pollTimer = null;

  function seenKey(ticketId) {
    return "support_widget_seen_" + ticketId;
  }

  function escapeAndBubble(text) {
    var div = document.createElement("div");
    div.className = "sw-bubble";
    div.textContent = text;
    return div;
  }

  function renderMessages(list) {
    messagesEl.innerHTML = "";
    if (!list || !list.length) {
      var empty = document.createElement("div");
      empty.className = "sw-msg-empty";
      empty.textContent = "پیامی هنوز ثبت نشده است.";
      messagesEl.appendChild(empty);
      return;
    }
    list.forEach(function (m) {
      var row = document.createElement("div");
      row.className = "sw-msg " + (m.sender === "STAFF" ? "sw-msg--staff" : "sw-msg--user");
      row.appendChild(escapeAndBubble(m.body));
      messagesEl.appendChild(row);
    });
    messagesEl.scrollTop = messagesEl.scrollHeight;
    requestAnimationFrame(function () {
      messagesEl.scrollTop = messagesEl.scrollHeight;
    });
  }

  function showChat(data) {
    startView.hidden = true;
    chatView.hidden = false;
    renderMessages(data.messages);
    closedNote.hidden = data.status !== "CLOSED";
    chatForm.hidden = data.status === "CLOSED";
    if (data.ticket_id) {
      localStorage.setItem(seenKey(data.ticket_id), String((data.messages || []).length));
    }
    setBadge(0);
  }

  function showStart() {
    startView.hidden = false;
    chatView.hidden = true;
  }

  function setBadge(n) {
    if (n > 0) {
      badge.hidden = false;
      badge.textContent = n > 9 ? "۹+" : String(n);
    } else {
      badge.hidden = true;
    }
  }

  function checkUnread() {
    fetch("/support/thread", { credentials: "same-origin" })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (!data.ticket_id) return;
        if (isOpen) {
          showChat(data);
          return;
        }
        var seen = parseInt(localStorage.getItem(seenKey(data.ticket_id)) || "0", 10);
        var total = (data.messages || []).length;
        setBadge(Math.max(0, total - seen));
      })
      .catch(function () {});
  }

  function openPanel() {
    isOpen = true;
    panel.hidden = false;
    fab.setAttribute("aria-expanded", "true");
    fetch("/support/thread", { credentials: "same-origin" })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.ticket_id) {
          showChat(data);
        } else {
          showStart();
        }
      })
      .catch(showStart);
    // تب پنهان درخواست نمی‌فرستد؛ با برگشتن به تب، فوراً بررسی می‌شود.
    if (!pollTimer) pollTimer = setInterval(function () { if (!document.hidden) checkUnread(); }, 3000);
  }

  function closePanel() {
    isOpen = false;
    panel.hidden = true;
    fab.setAttribute("aria-expanded", "false");
  }

  fab.addEventListener("click", function () {
    if (isOpen) closePanel();
    else openPanel();
  });
  closeBtn.addEventListener("click", closePanel);

  function postForm(fields) {
    var body = new URLSearchParams(fields);
    body.set("csrf_token", csrfToken);
    return fetch("/support/send", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: body.toString(),
    }).then(function (r) {
      return r.json().then(function (data) {
        return { ok: r.ok, data: data };
      });
    });
  }

  startForm.addEventListener("submit", function (e) {
    e.preventDefault();
    errorEl.hidden = true;
    var role = roleField.value;
    var fullName = nameField.value.trim();
    var message = startForm.querySelector('[name="message"]').value.trim();
    if (!role || !fullName || !message) {
      errorEl.textContent = "لطفاً همه فیلدها را تکمیل کنید.";
      errorEl.hidden = false;
      return;
    }
    var btn = startForm.querySelector('button[type="submit"]');
    btn.disabled = true;
    postForm({ role: role, full_name: fullName, message: message })
      .then(function (res) {
        btn.disabled = false;
        if (!res.ok) {
          errorEl.textContent = (res.data && res.data.detail) || "خطایی رخ داد، لطفاً دوباره تلاش کنید.";
          errorEl.hidden = false;
          return;
        }
        startForm.querySelector('[name="message"]').value = "";
        showChat(res.data);
      })
      .catch(function () {
        btn.disabled = false;
        errorEl.textContent = "ارتباط با سرور برقرار نشد.";
        errorEl.hidden = false;
      });
  });

  chatForm.addEventListener("submit", function (e) {
    e.preventDefault();
    var message = chatInput.value.trim();
    if (!message) return;
    chatInput.value = "";
    var btn = chatForm.querySelector('button[type="submit"]');
    btn.disabled = true;
    postForm({ message: message })
      .then(function (res) {
        btn.disabled = false;
        if (!res.ok) {
          if (res.data && res.data.detail) {
            closedNote.hidden = false;
            closedNote.textContent = res.data.detail;
          }
          return;
        }
        showChat(res.data);
      })
      .catch(function () {
        btn.disabled = false;
      });
  });

  // Lightweight check on page load so the unread badge can show up without
  // requiring the visitor to open the panel first.
  checkUnread();
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden && pollTimer) checkUnread();
  });
})();
