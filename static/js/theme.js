// Light / dark mode. A saved choice wins; otherwise the device setting is used.
(function () {
  "use strict";

  var KEY = "theme";
  var root = document.documentElement;
  var system = window.matchMedia("(prefers-color-scheme: dark)");

  // Storage can be blocked by the browser, so every access is guarded.
  function saved() {
    try { return localStorage.getItem(KEY); } catch (e) { return null; }
  }

  var choice = saved();
  root.dataset.theme = choice === "light" || choice === "dark"
    ? choice
    : (system.matches ? "dark" : "light");

  document.addEventListener("DOMContentLoaded", function () {
    var button = document.querySelector(".theme-toggle");
    if (!button) return;

    // The label names the mode the button switches to.
    function label() {
      var next = root.dataset.theme === "dark" ? "Light mode" : "Dark mode";
      button.setAttribute("aria-label", next);
      button.title = next;
    }

    button.addEventListener("click", function () {
      root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
      try { localStorage.setItem(KEY, root.dataset.theme); } catch (e) { /* not remembered */ }
      label();
    });

    label();
    button.hidden = false;
  });
})();
