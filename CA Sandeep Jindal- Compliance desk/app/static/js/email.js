// Compliance Desk – Email to client screen (plain JavaScript).
// The draft itself is always written by the server (POST /email/preview), so the preview
// and the email that is sent are word-for-word the same. This file only collects the choices.

(function () {
  "use strict";

  var form = document.getElementById("email-form");
  if (!form) return;

  var templates = JSON.parse(document.getElementById("templates-data").textContent);
  var checklist = form.querySelector("[data-checklist]");
  var periodInput = form.elements.period;
  var periodTyped = false;          // once the person types a period, topic changes no longer replace it
  var lastMail = null;

  function $(selector) { return form.querySelector(selector); }
  function boxes() { return Array.prototype.slice.call(checklist.querySelectorAll('input[name="item"]')); }

  // ---------- Checklist ----------
  function addItem(text, checked, custom) {
    var label = document.createElement("label");
    label.className = "check-item" + (custom ? " custom" : "");
    var box = document.createElement("input");
    box.type = "checkbox";
    box.name = "item";
    box.value = text;
    box.checked = checked;
    var span = document.createElement("span");
    span.textContent = text;                 // textContent: typed text is never treated as HTML
    label.appendChild(box);
    label.appendChild(document.createTextNode(" "));
    label.appendChild(span);
    checklist.appendChild(label);
  }

  function updateCount() {
    var all = boxes();
    var ticked = all.filter(function (b) { return b.checked; }).length;
    $("[data-item-count]").textContent = "(" + ticked + " of " + all.length + " selected)";
  }

  function chooseTopic(id) {
    var t = templates.filter(function (x) { return String(x.id) === String(id); })[0];
    if (!t) return;
    checklist.innerHTML = "";
    t.items.forEach(function (item) { addItem(item, true, false); });
    if (!periodTyped) periodInput.value = t.period;
    var head = $("[data-preview-head]");
    head.style.background = t.colour;
    head.style.color = t.text_colour;
    $("[data-preview-topic]").textContent = t.topic;
    updateCount();
  }

  $("[data-select-all]").addEventListener("click", function () {
    boxes().forEach(function (b) { b.checked = true; });
    updateCount();
    schedulePreview();
  });
  $("[data-clear-all]").addEventListener("click", function () {
    boxes().forEach(function (b) { b.checked = false; });
    updateCount();
    schedulePreview();
  });

  var customInput = document.getElementById("custom-item");
  function addCustom() {
    var text = customInput.value.trim();
    if (!text) return;
    addItem(text, true, true);
    customInput.value = "";
    updateCount();
    schedulePreview();
  }
  $("[data-add-item]").addEventListener("click", addCustom);
  customInput.addEventListener("keydown", function (event) {
    if (event.key === "Enter") { event.preventDefault(); addCustom(); }   // Enter adds, it does not send
  });

  // ---------- Reply by: show the date box only for "Pick a date" ----------
  var replySelect = form.elements.reply;
  var replyDate = document.getElementById("reply_date");
  replySelect.addEventListener("change", function () { replyDate.hidden = replySelect.value !== "date"; });

  // ---------- Live preview (asks the server a moment after the last change) ----------
  var timer = null;
  function schedulePreview() {
    clearTimeout(timer);
    timer = setTimeout(refreshPreview, 250);
  }

  function setButtons(mail) {
    var ready = !!(mail && mail.ready);
    $("[data-send]").disabled = !(ready && mail.can_send);
    $("[data-draft]").disabled = !(ready && mail.can_send);
    $("[data-whatsapp]").disabled = !ready;
    $("[data-copy]").disabled = !ready;
  }

  function refreshPreview() {
    fetch(form.dataset.previewUrl, {
      method: "POST",
      body: new FormData(form),
      headers: { "X-CSRF-Token": form.elements.csrf_token.value }
    })
      .then(function (response) { return response.json(); })
      .then(function (mail) {
        lastMail = mail;
        setButtons(mail);
        if (!mail.ready) {
          $("[data-preview-to]").textContent = "Choose a client";
          $("[data-preview-cc]").textContent = "—";
          $("[data-preview-subject]").textContent = "";
          $("[data-preview-text]").textContent = "";
          return;
        }
        $("[data-preview-to]").textContent = mail.to_name + " <" + (mail.to_email || "no email address") + ">";
        $("[data-preview-cc]").textContent = mail.cc_email ? mail.cc_name + " (assigned staff)" : "—";
        $("[data-preview-subject]").innerHTML = "";
        var strong = document.createElement("strong");
        strong.textContent = mail.subject;
        $("[data-preview-subject]").appendChild(strong);
        $("[data-preview-text]").textContent = mail.body;
        var note = $("[data-preview-test]");
        note.textContent = mail.test_note;
        note.hidden = !mail.test_note;
        var list = $("[data-preview-problems]");
        list.innerHTML = "";
        mail.problems.forEach(function (p) {
          var li = document.createElement("li");
          li.textContent = p;
          list.appendChild(li);
        });
        form.querySelector("[data-whatsapp-note]").hidden = mail.has_mobile;
      })
      .catch(function () {
        $("[data-preview-problems]").innerHTML = "<li>Could not refresh the preview. Check the connection to the server.</li>";
      });
  }

  form.addEventListener("change", function (event) {
    if (event.target.name === "topic") chooseTopic(event.target.value);
    if (event.target.name === "item") updateCount();
    schedulePreview();
  });
  periodInput.addEventListener("input", function () { periodTyped = true; schedulePreview(); });

  // ---------- Send: always ask first ----------
  $("[data-send]").addEventListener("click", function (event) {
    var to = $("[data-preview-to]").textContent;
    var testNote = lastMail && lastMail.test_note ? "\n\n" + lastMail.test_note : "";
    if (!window.confirm("Send this email to " + to + "?" + testNote)) event.preventDefault();
  });

  // ---------- Copy text ----------
  $("[data-copy]").addEventListener("click", function () {
    var text = "Subject: " + $("[data-preview-subject]").textContent + "\n\n" + $("[data-preview-text]").textContent;
    var status = $("[data-copy-status]");
    navigator.clipboard.writeText(text).then(
      function () { status.textContent = "Copied."; },
      function () { status.textContent = "Could not copy – select the text and press Ctrl+C."; }
    );
  });

  updateCount();
})();
