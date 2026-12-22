// Log in, register and reset: the lane's meter fills one slot for each completed field.
(function () {
  "use strict";

  var slots = document.querySelector("[data-auth-slots]");
  var count = document.querySelector("[data-auth-count]");
  var inputs = Array.prototype.slice.call(document.querySelectorAll(".auth-card .input"));
  if (!slots || !inputs.length) { return; }

  inputs.forEach(function () { slots.appendChild(document.createElement("i")); });

  function update() {
    var filled = inputs.filter(function (input) {
      return input.value.trim() !== "" || input.matches(":autofill");
    }).length;
    Array.prototype.forEach.call(slots.children, function (slot, i) {
      slot.classList.toggle("in", i < filled);
    });
    slots.classList.toggle("all", filled === inputs.length);
    count.textContent = filled + "/" + inputs.length;
  }

  document.addEventListener("input", update);
  document.addEventListener("change", update);
  window.addEventListener("pageshow", update);
  window.setTimeout(update, 400);               // saved passwords are filled in after the page loads
  update();
})();
