// Compliance Desk – client form helpers (plain JavaScript).
// The server checks everything again; this only makes ticking compliances quicker.

(function () {
  "use strict";

  var form = document.getElementById("client-form");
  if (!form) return;

  var typeSelect = form.querySelector("[data-client-type]");
  var options = Array.prototype.slice.call(form.querySelectorAll(".rule-option"));
  var counter = form.querySelector("[data-rule-counter]");

  function checkbox(option) { return option.querySelector("input[type=checkbox]"); }

  function appliesToCurrentType(option) {
    return option.dataset.appliesTo.split(",").indexOf(typeSelect.value) !== -1;
  }

  // Hide (and untick) compliances that do not apply to the chosen client type,
  // e.g. ITR-1 / ITR-2 for a company.
  function filterByType() {
    options.forEach(function (option) {
      var fits = appliesToCurrentType(option);
      option.hidden = !fits;
      if (!fits) checkbox(option).checked = false;
    });
    updateCounter();
  }

  function updateCounter() {
    var ticked = options.filter(function (o) { return checkbox(o).checked; }).length;
    counter.textContent = ticked + " selected";
  }

  // "+ GST monthly" etc.: tick that group's compliances (only those that fit the type).
  form.querySelectorAll("[data-preset]").forEach(function (button) {
    button.addEventListener("click", function () {
      var ids = button.dataset.preset.split(",");
      options.forEach(function (option) {
        var box = checkbox(option);
        if (ids.indexOf(box.value) !== -1 && appliesToCurrentType(option)) box.checked = true;
      });
      updateCounter();
    });
  });

  form.querySelector("[data-preset-clear]").addEventListener("click", function () {
    options.forEach(function (option) { checkbox(option).checked = false; });
    updateCounter();
  });

  typeSelect.addEventListener("change", filterByType);
  form.addEventListener("change", function (event) {
    if (event.target.name === "rule_ids") updateCounter();
  });

  filterByType();
})();
