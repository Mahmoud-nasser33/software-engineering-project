// Drag and drop on the Board View (FR-13). Owner: Member C.
//
// The card moves on screen straight away, then POST /tasks/<id>/move is sent as
// JSON {stage_id, position}. On 200 the card stays and the WIP counters are
// updated from the server's real counts; on any error (409 stage full or
// Blocked task into the completion stage, 403 viewer, ...) the card goes back to
// where it was and the server's message is shown. The server always decides:
// the browser never enforces the WIP limit by itself (FR-09).
(function () {
  "use strict";

  var board = document.querySelector(".board");
  if (!board) { return; }

  var toast = document.querySelector("[data-toast]");
  var toastText = document.querySelector("[data-toast-text]");
  var toastTimer = null;
  var dragged = null;       // the card being dragged
  var origin = null;        // {list, next}: where to put it back
  var dropped = false;

  function showToast(message) {
    toastText.textContent = message;
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toast.hidden = true; }, 6000);
  }
  document.querySelector("[data-toast-close]").addEventListener("click", function () {
    toast.hidden = true;
  });

  function stageOf(element) { return element.closest(".stage"); }

  function cardsIn(list) {
    return Array.prototype.filter.call(list.children, function (el) {
      return el.classList.contains("task-card");
    });
  }

  function putBack() {
    origin.list.insertBefore(dragged, origin.next);
    refreshEmptyHints();
  }

  // The card under the pointer that the dragged card should go before (or null = end).
  function cardAfter(list, y) {
    var cards = cardsIn(list).filter(function (c) { return c !== dragged; });
    for (var i = 0; i < cards.length; i++) {
      var box = cards[i].getBoundingClientRect();
      if (y < box.top + box.height / 2) { return cards[i]; }
    }
    return null;
  }

  function refreshEmptyHints() {
    board.querySelectorAll(".stage").forEach(function (stage) {
      var hint = stage.querySelector("[data-empty-hint]");
      hint.hidden = cardsIn(stage.querySelector("[data-dropzone]")).length > 0;
    });
  }

  // The slot rail under a stage name: one slot per task the WIP limit allows.
  function fillSlots(stage, s) {
    var rail = stage.querySelector("[data-slots]");
    if (!rail || rail.classList.contains("open") || rail.classList.contains("done")) { return; }
    Array.prototype.forEach.call(rail.children, function (slot, n) {
      slot.classList.toggle("in", n < s.count);
    });
  }

  // Update the "3/5" counters, the red full state and the "Move to..." menus.
  function applyCounts(stages) {
    var info = {};
    stages.forEach(function (s) { info[s.stage_id] = s; });

    board.querySelectorAll(".stage").forEach(function (stage) {
      var s = info[stage.dataset.stageId];
      if (!s) { return; }
      stage.querySelector("[data-wip]").textContent = s.count + (s.wip_limit ? "/" + s.wip_limit : "");
      stage.classList.toggle("is-full", s.full);
      stage.querySelector("[data-full-note]").hidden = !s.full;
      fillSlots(stage, s);
    });

    board.querySelectorAll(".task-card").forEach(function (card) {
      var here = stageOf(card).dataset.stageId;
      card.querySelectorAll(".move-menu button").forEach(function (button) {
        var s = info[button.value];
        var current = button.value === here;
        button.disabled = current || (s && s.full);
        button.querySelector("small").textContent =
          current ? "current" : (s && s.full ? "full " + s.count + "/" + s.wip_limit : "");
      });
      var menu = card.querySelector(".move-menu");
      if (menu) { menu.open = false; }
    });
  }

  function sendMove(card, stageId, position) {
    return fetch(card.dataset.moveUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify({ stage_id: Number(stageId), position: position })
    }).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (body) {
        if (!response.ok) {
          throw new Error(body.message || "The task could not be moved. Please refresh the page.");
        }
        return body;
      });
    });
  }

  board.addEventListener("dragstart", function (event) {
    var card = event.target.closest(".task-card");
    if (!card) { return; }
    dragged = card;
    origin = { list: card.parentElement, next: card.nextElementSibling };
    dropped = false;
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", card.dataset.taskId);
    requestAnimationFrame(function () { card.classList.add("dragging"); });
  });

  board.addEventListener("dragover", function (event) {
    if (!dragged) { return; }
    var stage = event.target.closest(".stage");
    if (!stage) { return; }
    event.preventDefault();                       // allow dropping here
    var list = stage.querySelector("[data-dropzone]");
    var before = cardAfter(list, event.clientY);
    if (dragged.parentElement !== list || dragged.nextElementSibling !== before) {
      list.insertBefore(dragged, before);
    }
    board.querySelectorAll(".stage.drop-target").forEach(function (s) {
      if (s !== stage) { s.classList.remove("drop-target"); }
    });
    stage.classList.add("drop-target");
  });

  board.addEventListener("drop", function (event) {
    if (!dragged) { return; }
    event.preventDefault();
    dropped = true;
    var card = dragged;
    var fromStage = stageOf(origin.list);
    var toStage = stageOf(card);

    if (toStage === fromStage) {                  // same stage: no change (UC-14, 1a)
      putBack();
      return;
    }
    var position = cardsIn(card.parentElement).indexOf(card);
    var back = { list: origin.list, next: origin.next };
    refreshEmptyHints();

    sendMove(card, toStage.dataset.stageId, position)
      .then(function (body) { applyCounts(body.stages); })
      .catch(function (error) {
        back.list.insertBefore(card, back.next);  // snap back
        refreshEmptyHints();
        showToast(error.message);
      });
  });

  board.addEventListener("dragend", function () {
    if (dragged) {
      dragged.classList.remove("dragging");
      if (!dropped) { putBack(); }                // dropped outside a stage
    }
    board.querySelectorAll(".stage.drop-target").forEach(function (s) { s.classList.remove("drop-target"); });
    dragged = null;
  });
})();
