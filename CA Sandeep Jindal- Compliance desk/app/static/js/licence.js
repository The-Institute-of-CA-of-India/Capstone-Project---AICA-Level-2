// Compliance Desk – "Copy" button for the Machine ID (plain JavaScript).
(function () {
  "use strict";
  document.querySelectorAll("[data-copy-target]").forEach(function (button) {
    button.addEventListener("click", function () {
      var text = document.getElementById(button.dataset.copyTarget).textContent.trim();
      var status = document.querySelector("[data-copy-status]");
      navigator.clipboard.writeText(text).then(
        function () { if (status) status.textContent = "Copied " + text; },
        function () { if (status) status.textContent = "Could not copy – select the code and press Ctrl+C."; }
      );
    });
  });
})();
