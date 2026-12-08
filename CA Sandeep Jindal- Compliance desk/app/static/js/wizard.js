// Compliance Desk – setup wizard helpers (plain JavaScript, no libraries).
// Everything here is optional comfort: the wizard still saves correctly without it.

(function () {
  "use strict";

  // ---------- "+ Add row" buttons: copy the hidden <template id="X-template"> into <tbody id="X-rows"> ----------
  document.querySelectorAll("[data-add-row]").forEach(function (button) {
    button.addEventListener("click", function () {
      var name = button.dataset.addRow;
      var body = document.getElementById(name + "-rows");
      var template = document.getElementById(name + "-template");
      body.appendChild(template.content.cloneNode(true));
      var firstInput = body.lastElementChild.querySelector("input");
      if (firstInput) firstInput.focus();
      updateCounters();
    });
  });

  // ---------- "×" buttons: remove that row ----------
  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-remove-row]");
    if (!button) return;
    button.closest("tr").remove();
    updateCounters();
  });

  // ---------- Staff counter: "x staff added" (counts rows that have a name) ----------
  function updateCounters() {
    document.querySelectorAll("[data-counter]").forEach(function (counter) {
      var body = document.getElementById(counter.dataset.counter + "-rows");
      var count = Array.prototype.filter.call(
        body.querySelectorAll('input[name="name"]'),
        function (input) { return input.value.trim() !== ""; }
      ).length;
      counter.textContent = count + " staff added";
    });
  }
  document.addEventListener("input", function (event) {
    if (event.target.name === "name") updateCounters();
  });
  updateCounters();

  // ---------- Custom box colour: update the little colour square when the choice changes ----------
  document.addEventListener("change", function (event) {
    if (!event.target.matches("select[data-colour]")) return;
    var swatch = event.target.closest(".colour-pick").querySelector(".swatch");
    swatch.style.background = event.target.value;
  });

  // ---------- "Send test email" (step 5) ----------
  var testButton = document.getElementById("send-test-email");
  if (testButton) {
    testButton.addEventListener("click", function () {
      var form = testButton.closest("form");
      var status = document.getElementById("test-email-status");
      var data = new FormData();
      data.append("gmail_address", form.elements.gmail_address.value);
      data.append("gmail_app_password", form.elements.gmail_app_password.value);

      status.textContent = "Sending…";
      status.className = "test-status";
      testButton.disabled = true;

      fetch(testButton.dataset.url, {
        method: "POST",
        body: data,
        headers: { "X-CSRF-Token": form.elements.csrf_token.value }
      })
        .then(function (response) { return response.json(); })
        .then(function (result) {
          status.textContent = result.message;
          status.className = "test-status " + (result.ok ? "ok" : "error");
        })
        .catch(function () {
          status.textContent = "Could not contact the Compliance Desk server.";
          status.className = "test-status error";
        })
        .finally(function () { testButton.disabled = false; });
    });
  }

  // ---------- "Print passwords" (done page) ----------
  document.querySelectorAll("[data-print]").forEach(function (button) {
    button.addEventListener("click", function () { window.print(); });
  });
})();
