/* Good Signal — tiny progressive enhancement layer.
   The feed is fully rendered on the server (docs/index.html), so the page
   works with JavaScript switched off. This script only adds search and
   category / source filters. No accounts, no tracking, nothing leaves the
   browser. */
(function () {
  "use strict";
  var state = { cat: "all", src: "all", q: "" };
  var cards = Array.prototype.slice.call(document.querySelectorAll("#cards .card"));
  var countEl = document.getElementById("count");
  var emptyEl = document.getElementById("empty");
  var qEl = document.getElementById("q");

  function apply() {
    var q = state.q.trim().toLowerCase();
    var shown = 0;
    cards.forEach(function (c) {
      var okCat = state.cat === "all" || c.getAttribute("data-cat") === state.cat;
      var okSrc = state.src === "all" || c.getAttribute("data-src") === state.src;
      var okQ = !q || (c.getAttribute("data-q") || "").indexOf(q) !== -1;
      var ok = okCat && okSrc && okQ;
      c.style.display = ok ? "" : "none";
      if (ok) shown++;
    });
    if (countEl) countEl.textContent = shown + " of " + cards.length + " stories" +
      (state.cat !== "all" ? " · " + state.cat : "") +
      (state.src !== "all" ? " · " + state.src : "") +
      (q ? " · “" + state.q + "”" : "");
    if (emptyEl) emptyEl.hidden = shown !== 0;
  }

  function wire(container, attr, key) {
    if (!container) return;
    container.addEventListener("click", function (ev) {
      var b = ev.target.closest(".pill");
      if (!b) return;
      Array.prototype.forEach.call(container.querySelectorAll(".pill"), function (p) { p.classList.remove("active"); });
      b.classList.add("active");
      state[key] = b.getAttribute(attr);
      apply();
    });
  }

  if (qEl) qEl.addEventListener("input", function () { state.q = qEl.value || ""; apply(); });
  wire(document.getElementById("cats"), "data-cat", "cat");
  wire(document.getElementById("srcs"), "data-src", "src");

  // Keyboard shortcut: "/" jumps to the search box
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "/" && qEl && document.activeElement !== qEl) { ev.preventDefault(); qEl.focus(); }
  });

  apply();
})();
