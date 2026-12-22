// Landing page demo: a three-stage board where "Doing" holds at most three tasks.
// It runs only in the browser; nothing is sent to the server. Dropping a card into
// a full stage is refused, the same rule the real board enforces (FR-09).
(function () {
  "use strict";

  var board = document.querySelector("[data-demo-board]");
  if (!board) { return; }

  var lanes = Array.prototype.slice.call(board.querySelectorAll(".ld-lane"));
  var say = document.querySelector("[data-say]");
  var reactA = document.querySelector("[data-react-a]");
  var reactB = document.querySelector("[data-react-b]");
  var sayTimer = null;
  var dragged = null;
  var freed = false;

  function count(lane) { return lane.querySelectorAll(".card").length; }

  function paint() {
    lanes.forEach(function (lane) {
      var n = count(lane);
      var limit = Number(lane.dataset.limit);
      lane.querySelector("[data-wip]").textContent = limit ? n + "/" + limit : n;
      lane.classList.toggle("full", Boolean(limit) && n >= limit);
      var slots = lane.querySelector("[data-slots]");
      if (slots) {
        Array.prototype.forEach.call(slots.children, function (slot, i) { slot.classList.toggle("in", i < n); });
      }
    });
  }

  function tell(text, ok) {
    say.querySelector("span").textContent = text;
    say.querySelector("use").setAttribute("href", ok ? "#i-check" : "#i-ban");
    say.classList.toggle("ok", Boolean(ok));
    say.hidden = false;
    requestAnimationFrame(function () { say.classList.add("show"); });
    clearTimeout(sayTimer);
    sayTimer = setTimeout(function () { say.classList.remove("show"); }, 3800);
  }

  function react(a, b) {
    reactA.classList.add("out");
    reactB.classList.add("out");
    setTimeout(function () {
      reactA.textContent = a;
      reactB.textContent = b;
      reactA.classList.remove("out");
      reactB.classList.remove("out");
    }, 250);
  }

  board.addEventListener("dragstart", function (event) {
    dragged = event.target.closest(".card");
    if (!dragged) { return; }
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", "");
    requestAnimationFrame(function () { dragged.classList.add("dragging"); });
  });

  board.addEventListener("dragend", function () {
    if (dragged) { dragged.classList.remove("dragging"); }
    lanes.forEach(function (lane) { lane.classList.remove("over"); });
    dragged = null;
  });

  lanes.forEach(function (lane) {
    lane.addEventListener("dragover", function (event) {
      if (!dragged) { return; }
      event.preventDefault();
      lane.classList.add("over");
    });
    lane.addEventListener("dragleave", function () { lane.classList.remove("over"); });
    lane.addEventListener("drop", function (event) {
      event.preventDefault();
      lane.classList.remove("over");
      if (!dragged || dragged.parentElement === lane) { return; }

      var limit = Number(lane.dataset.limit);
      if (limit && count(lane) >= limit) {
        lane.classList.remove("refuse");
        void lane.offsetWidth;               // restart the shake
        lane.classList.add("refuse");
        tell(lane.dataset.name + " is full (" + count(lane) + "/" + limit + "). Move a task out first.");
        if (!freed) { react("Refused.", "Finish something first."); }
        return;
      }

      var from = dragged.parentElement;
      lane.appendChild(dragged);
      dragged.classList.remove("try");
      if (from.dataset.limit !== "0" && lane.dataset.name === "Done") {
        freed = true;
        tell("A slot opened in Doing. Now it fits.", true);
        react("One out,", "one in.");
      } else if (lane.dataset.name === "Doing") {
        tell("Moved to Doing. That's the whole rule.", true);
        react("It fits now.", "That\u2019s the whole rule.");
      }
      paint();
    });
  });

  paint();
})();

// The demo film: one big button over the poster until it plays, then the browser's own controls.
(function () {
  "use strict";

  var frame = document.querySelector("[data-film]");
  if (!frame) { return; }

  var video = frame.querySelector("video");
  var button = frame.querySelector("[data-film-play]");

  function rest() {
    video.controls = false;
    button.hidden = false;
  }

  function play() {
    button.hidden = true;
    video.controls = true;
    video.focus({ preventScroll: true });
    var started = video.play();
    if (started) { started.catch(function () { if (video.paused) { rest(); } }); }
  }

  button.addEventListener("click", play);
  video.addEventListener("ended", function () {
    video.load();                               // back to the poster
    button.querySelector("span").textContent = "Play again";
    rest();
  });

  document.querySelector("[data-film-link]").addEventListener("click", function (event) {
    event.preventDefault();
    var calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    // Show the heading too when the window is tall enough for both.
    var section = frame.parentNode;
    var target = section.offsetHeight <= window.innerHeight ? section : frame;
    target.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "center" });
    play();
  });

  rest();
})();
