/* AI Study Planner UI: theme toggle, subtle reveals, progress bars,
   chat typing indicator, upload dropzone, chart theme defaults. */
(function () {
  "use strict";
  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var ICON_MOON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8z"/></svg>';
  var ICON_SUN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';

  /* ---- theme toggle (initial theme set inline in <head>) ---- */
  function applyChartTheme() {
    if (!window.Chart) return;
    var dark = document.documentElement.getAttribute("data-theme") === "dark";
    Chart.defaults.color = dark ? "#94a3b8" : "#64748b";
    Chart.defaults.borderColor = dark ? "rgba(148,163,184,.18)" : "rgba(100,116,139,.16)";
    Chart.defaults.font.family = "'Inter', system-ui, sans-serif";
    Chart.defaults.font.size = 12;
    Chart.defaults.animation = reduced ? false : { duration: 500, easing: "easeOutQuart" };
    if (Chart.instances) {
      Object.values(Chart.instances).forEach(function (chart) { chart.update(); });
    }
  }
  function syncToggle() {
    var dark = document.documentElement.getAttribute("data-theme") === "dark";
    document.querySelectorAll(".theme-toggle").forEach(function (btn) {
      btn.setAttribute("aria-pressed", dark ? "true" : "false");
      var ico = btn.querySelector(".tt-ico"), label = btn.querySelector(".tt-label");
      if (ico) ico.innerHTML = dark ? ICON_SUN : ICON_MOON;
      if (label) label.textContent = dark ? "Light mode" : "Dark mode";
    });
  }
  document.querySelectorAll(".theme-toggle").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      document.documentElement.setAttribute("data-bs-theme", next);
      try { localStorage.setItem("asp-theme", next); } catch (e) {}
      syncToggle();
      applyChartTheme();
      document.dispatchEvent(new CustomEvent("asp:theme", { detail: next }));
    });
  });
  syncToggle();
  applyChartTheme();

  /* ---- subtle reveal on scroll (no stagger) ---- */
  var revealEls = document.querySelectorAll(".card, .empty-state");
  if (reduced || !("IntersectionObserver" in window)) {
    revealEls.forEach(function (el) { el.classList.add("revealed"); });
  } else {
    revealEls.forEach(function (el) { el.classList.add("reveal"); });
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add("revealed"); io.unobserve(en.target); }
      });
    }, { threshold: 0.05 });
    revealEls.forEach(function (el) { io.observe(el); });
    /* safety: never leave content hidden */
    setTimeout(function () {
      revealEls.forEach(function (el) { el.classList.add("revealed"); });
    }, 1500);
  }

  /* ---- progress bars animate to their value ---- */
  document.querySelectorAll(".progress-bar").forEach(function (bar) {
    var target = bar.getAttribute("data-progress");
    if (target === null) {
      var m = (bar.getAttribute("style") || "").match(/width:\s*([\d.]+)%/);
      target = m ? m[1] : "0";
    }
    if (reduced) { bar.style.width = target + "%"; return; }
    bar.style.width = "0%";
    requestAnimationFrame(function () {
      requestAnimationFrame(function () { bar.style.width = target + "%"; });
    });
  });

  /* ---- flash auto-dismiss ---- */
  document.querySelectorAll(".alert").forEach(function (alertEl) {
    setTimeout(function () {
      alertEl.classList.add("alert-dismissing");
      setTimeout(function () { alertEl.remove(); }, 350);
    }, 6000);
  });

  /* ---- assistant: typing indicator on ask ---- */
  var askForm = document.getElementById("ask-form");
  if (askForm) {
    askForm.addEventListener("submit", function () {
      var thread = document.getElementById("chat-thread");
      var btn = askForm.querySelector("button[type=submit], button:not([type])");
      if (btn) { btn.disabled = true; btn.textContent = "Thinking…"; }
      if (thread && !document.getElementById("typing-indicator")) {
        var q = askForm.querySelector("[name=question]");
        if (q && q.value.trim()) {
          var userBubble = document.createElement("div");
          userBubble.className = "bubble bubble-user";
          var meta = document.createElement("div");
          meta.className = "bubble-meta";
          meta.textContent = "You";
          userBubble.appendChild(meta);
          userBubble.appendChild(document.createTextNode(q.value.trim()));
          thread.appendChild(userBubble);
        }
        var typing = document.createElement("div");
        typing.className = "typing"; typing.id = "typing-indicator";
        typing.setAttribute("aria-label", "Assistant is typing");
        typing.innerHTML = "<span></span><span></span><span></span>";
        thread.appendChild(typing);
        typing.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "nearest" });
      }
    });
  }

  /* ---- upload dropzone drag state ---- */
  var dz = document.querySelector(".dropzone");
  if (dz) {
    ["dragenter", "dragover"].forEach(function (ev) {
      dz.addEventListener(ev, function (e) { e.preventDefault(); dz.classList.add("drag-over"); });
    });
    ["dragleave", "drop"].forEach(function (ev) {
      dz.addEventListener(ev, function (e) { e.preventDefault(); dz.classList.remove("drag-over"); });
    });
    dz.addEventListener("drop", function (e) {
      var input = dz.querySelector("input[type=file]");
      if (input && e.dataTransfer && e.dataTransfer.files.length) {
        try { input.files = e.dataTransfer.files; } catch (err) {}
        dz.classList.add("drag-over");
      }
    });
  }
})();
