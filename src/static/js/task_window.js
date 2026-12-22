// Opens a task in a window over the board instead of on a new page.
//
// The window shows the normal task page (/tasks/<id>): its content is fetched and
// placed in a <dialog>, and its forms are sent in the background. The server does all
// the checks, as before. Without JavaScript, or in a new tab, the full page still opens.
(function () {
  "use strict";

  var app = document.querySelector(".app");
  if (!app || !window.HTMLDialogElement) { return; }

  var TASK = /^\/tasks\/\d+$/;
  var pageUrl = location.href;   // the page under the window
  var busy = false;
  var changed = false;           // something was saved, so the board is out of date

  var dialog = document.createElement("dialog");
  dialog.className = "task-window";
  dialog.setAttribute("aria-label", "Task");
  dialog.innerHTML =
    '<div class="tw-bar"><span class="tw-board" data-tw-board></span>' +
    '<a class="btn ghost sm" data-tw-full>Open full page</a>' +
    '<button class="icon-btn" type="button" data-tw-close aria-label="Close" title="Close (Esc)">' +
    '<svg class="ic" aria-hidden="true"><use href="#i-x"></use></svg></button></div>' +
    '<div class="tw-body" data-tw-body tabindex="-1"></div>';
  app.appendChild(dialog);

  var body = dialog.querySelector("[data-tw-body]");

  function taskPath(url) {
    var target = new URL(url, location.href);
    return target.origin === location.origin && TASK.test(target.pathname) ? target.pathname : null;
  }

  // ---------- unsaved text ----------

  function fields(root) {
    return Array.prototype.filter.call(root.querySelectorAll("input, textarea, select"), function (field) {
      return field.type !== "hidden" && field.type !== "color";
    });
  }

  function isChanged(field) {
    if (field.tagName === "SELECT") {
      var first = Array.prototype.findIndex.call(field.options, function (o) { return o.defaultSelected; });
      return field.selectedIndex !== Math.max(first, 0);
    }
    return field.value !== field.defaultValue;
  }

  function keyOf(field) { return (field.form ? field.form.getAttribute("action") : "") + "|" + field.name; }

  // Saving one form must not lose what was typed in another one.
  function drafts(except) {
    return fields(body).filter(function (f) { return f.form !== except && isChanged(f); })
      .map(function (f) { return { key: keyOf(f), value: f.value }; });
  }

  function putBack(saved) {
    saved.forEach(function (draft) {
      fields(body).forEach(function (f) { if (keyOf(f) === draft.key) { f.value = draft.value; } });
    });
  }

  function mayLeave() {
    return !fields(body).some(isChanged) || window.confirm("Close without saving your changes?");
  }

  // ---------- showing a task ----------

  function render(html, path) {
    var page = new DOMParser().parseFromString(html, "text/html");
    var layout = page.querySelector(".task-layout");
    if (!layout) { return false; }
    var flashes = page.querySelector(".flashes");
    var title = page.querySelector("#task-title");
    body.innerHTML = (flashes ? flashes.outerHTML : "") + layout.outerHTML;
    dialog.querySelector("[data-tw-board]").textContent = page.title.split(" · ").pop();
    dialog.querySelector("[data-tw-full]").href = path;
    dialog.setAttribute("aria-label", title ? title.value : "Task");
    if (window.initMentions) { window.initMentions(body); }
    return true;
  }

  function load(path, historyMode) {
    if (busy) { return; }
    busy = true;
    fetch(path).then(function (response) {
      var landed = taskPath(response.url);
      return response.text().then(function (html) {
        busy = false;
        if (!landed || !render(html, landed)) { location.href = path; return; }
        if (historyMode === "push") { history.pushState({ taskWindow: true }, "", landed); }
        if (historyMode === "replace") { history.replaceState({ taskWindow: true }, "", landed); }
        if (!dialog.open) { dialog.showModal(); }
        body.scrollTop = 0;
        body.focus({ preventScroll: true });
      });
    }).catch(function () { location.href = path; });
  }

  // ---------- the board under the window ----------

  function refreshBoard() {
    if (!changed) { return Promise.resolve(); }
    changed = false;
    return fetch(pageUrl).then(function (response) { return response.text(); }).then(function (html) {
      var page = new DOMParser().parseFromString(html, "text/html");
      var fresh = page.querySelector(".board");
      var old = document.querySelector(".board");
      if (!fresh || !old) { location.href = pageUrl; return; }
      old.innerHTML = fresh.innerHTML;
      var count = document.querySelector(".filter-summary");
      var newCount = page.querySelector(".filter-summary");
      if (count && newCount) { count.innerHTML = newCount.innerHTML; }
    }).catch(function () { location.href = pageUrl; });
  }

  // The server's message ("Task deleted.") above the board.
  function showOnPage(html) {
    var message = new DOMParser().parseFromString(html, "text/html").querySelector(".main > .flashes");
    var old = document.querySelector(".main > .flashes");
    if (old) { old.remove(); }
    if (message) { document.querySelector(".main > .head").after(message); }
  }

  function hide() {
    if (dialog.open) { dialog.close(); }
    body.innerHTML = "";
  }

  function close() {
    if (!mayLeave()) { return; }
    hide();
    history.back();              // the address of the board again
  }

  window.addEventListener("popstate", function () {
    var path = taskPath(location.href);
    if (path && location.href !== pageUrl) { load(path); } else { hide(); }
  });

  // ---------- events ----------

  document.addEventListener("click", function (event) {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) { return; }
    var link = event.target.closest("a[href]");
    if (!link) {                 // anywhere on a card, except its menu
      var card = event.target.closest(".board .task-card");
      if (!card || event.target.closest("details, button, input, select, label")) { return; }
      link = card.querySelector(".card-title");
    }
    if (link.hasAttribute("data-tw-full")) { return; }
    var path = taskPath(link.href);
    if (!path) { return; }
    event.preventDefault();
    if (dialog.open && !mayLeave()) { return; }
    load(path, dialog.open ? "replace" : "push");
  });

  dialog.addEventListener("submit", function (event) {
    if (event.defaultPrevented) { return; }          // "Delete?" was answered with Cancel
    event.preventDefault();
    if (busy) { return; }
    busy = true;
    var form = event.target;
    var kept = drafts(form);
    var scroll = body.scrollTop;
    var focusId = document.activeElement ? document.activeElement.id : "";
    fetch(form.action, { method: "POST", body: new FormData(form, event.submitter) }).then(function (response) {
      var landed = taskPath(response.url);
      return response.text().then(function (html) {
        busy = false;
        changed = true;
        if (landed && render(html, landed)) {
          putBack(kept);
          var message = body.querySelector(".flashes");
          body.scrollTop = scroll;
          var next = focusId && document.getElementById(focusId);
          (next && body.contains(next) ? next : body).focus({ preventScroll: true });
          if (message && message.querySelector(".alert-error, .alert-warning")) { body.scrollTop = 0; }
          refreshBoard();
          return;
        }
        if (new URL(response.url).pathname !== new URL(pageUrl).pathname) {
          location.replace(response.url);            // the session ended, or access was removed
          return;
        }
        hide();                                      // the task was deleted: back to its board
        history.back();
        showOnPage(html);
        refreshBoard();
      });
    }).catch(function () {
      busy = false;
      window.alert("Could not reach the server. Nothing was saved. Please try again.");
    });
  });

  dialog.querySelector("[data-tw-close]").addEventListener("click", close);
  dialog.addEventListener("cancel", function (event) { event.preventDefault(); close(); });      // Esc
  var pressedOutside = false;    // selecting text and letting go outside must not close it
  dialog.addEventListener("mousedown", function (event) { pressedOutside = event.target === dialog; });
  dialog.addEventListener("click", function (event) {
    if (event.target === dialog && pressedOutside) { close(); }
  });
  dialog.addEventListener("wheel", function (event) {
    if (event.target === dialog) { event.preventDefault(); }
  }, { passive: false });
})();
