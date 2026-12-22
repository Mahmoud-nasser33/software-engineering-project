/* FR-16: type "@" in a comment box to pick a board member.
   Runs for the page, and again for each task opened in a window (task_window.js). */
window.initMentions = function (root) {
  "use strict";
  var boxes = root.querySelectorAll("textarea[data-mention-url]");
  boxes.forEach(function (box) {
    var members = null;
    var list = document.createElement("ul");
    list.className = "mention-list";
    list.hidden = true;
    box.parentNode.appendChild(list);

    function load() {
      if (members !== null) { return Promise.resolve(members); }
      return fetch(box.dataset.mentionUrl, { headers: { "Accept": "application/json" } })
        .then(function (r) { return r.ok ? r.json() : { members: [] }; })
        .then(function (data) { members = data.members; return members; })
        .catch(function () { members = []; return members; });
    }

    function currentQuery() {
      var before = box.value.slice(0, box.selectionStart);
      var at = before.lastIndexOf("@");
      if (at === -1 || (at > 0 && /\w/.test(before.charAt(at - 1)))) { return null; }
      var query = before.slice(at + 1);
      if (query.indexOf("\n") !== -1 || query.length > 30) { return null; }
      return { start: at, text: query };
    }

    function choose(name, q) {
      var after = box.value.slice(box.selectionStart);
      box.value = box.value.slice(0, q.start) + "@" + name + " " + after;
      var pos = q.start + name.length + 2;
      box.setSelectionRange(pos, pos);
      list.hidden = true;
      box.focus();
    }

    box.addEventListener("input", function () {
      var q = currentQuery();
      if (!q) { list.hidden = true; return; }
      load().then(function (all) {
        var matches = all.filter(function (m) {
          return m.name.toLowerCase().indexOf(q.text.toLowerCase()) === 0;
        });
        list.innerHTML = "";
        matches.forEach(function (m) {
          var li = document.createElement("li");
          li.textContent = m.name;
          li.tabIndex = 0;
          li.addEventListener("mousedown", function (e) { e.preventDefault(); choose(m.name, q); });
          list.appendChild(li);
        });
        list.hidden = matches.length === 0;
      });
    });
    box.addEventListener("blur", function () { setTimeout(function () { list.hidden = true; }, 150); });
  });
};
window.initMentions(document);
