// Small UI helpers: mobile menu toggle and dismissible flash messages.
(function () {
  "use strict";

  var nav = document.querySelector(".navbar");
  var toggle = document.querySelector(".nav-toggle");
  if (nav && toggle) {
    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  // Desktop: hide or show the sidebar, remembered between pages.
  var collapse = document.querySelector(".sidebar-toggle");
  if (collapse) {
    var setCollapsed = function (collapsed) {
      document.body.classList.toggle("nav-collapsed", collapsed);
      collapse.setAttribute("aria-expanded", collapsed ? "false" : "true");
    };
    try { setCollapsed(localStorage.getItem("sidebar") === "closed"); } catch (e) { /* storage blocked */ }
    collapse.addEventListener("click", function () {
      var collapsed = !document.body.classList.contains("nav-collapsed");
      setCollapsed(collapsed);
      try { localStorage.setItem("sidebar", collapsed ? "closed" : "open"); } catch (e) { /* not remembered */ }
    });
  }

  // Highlight the current page in the menu.
  document.querySelectorAll(".nav-links a").forEach(function (link) {
    if (link.pathname === window.location.pathname) {
      link.setAttribute("aria-current", "page");
    }
  });

  document.querySelectorAll(".flash-close").forEach(function (button) {
    button.addEventListener("click", function () {
      button.parentElement.remove();
    });
  });
})();
