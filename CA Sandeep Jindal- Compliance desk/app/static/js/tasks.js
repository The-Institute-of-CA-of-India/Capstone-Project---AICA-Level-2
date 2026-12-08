// Compliance Desk – Tasks screen helpers (plain JavaScript).
// Without JavaScript everything still works: each row has its own Save button.

(function () {
  "use strict";

  // ---------- Status dropdown on each row saves as soon as it is changed ----------
  document.querySelectorAll("select[data-autosave]").forEach(function (select) {
    var form = select.form;
    var button = form.querySelector("[data-save-button]");
    if (button) button.hidden = true;           // not needed when the dropdown saves itself
    select.addEventListener("change", function () { form.submit(); });
  });

  // ---------- Tick-all box and "x ticked" counter for the bulk change ----------
  var tickAll = document.querySelector("[data-tick-all]");
  var boxes = Array.prototype.slice.call(document.querySelectorAll('input[name="task_ids"]'));
  var counter = document.querySelector("[data-ticked-count]");

  function updateCount() {
    var ticked = boxes.filter(function (b) { return b.checked; }).length;
    if (counter) counter.textContent = ticked ? ticked + " ticked" : "Tick tasks below first";
    if (tickAll) tickAll.checked = ticked > 0 && ticked === boxes.length;
  }

  if (tickAll) {
    tickAll.addEventListener("change", function () {
      boxes.forEach(function (b) { b.checked = tickAll.checked; });
      updateCount();
    });
  }
  boxes.forEach(function (b) { b.addEventListener("change", updateCount); });
  updateCount();
})();
