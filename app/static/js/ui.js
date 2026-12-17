/* AI Study Planner UI: theme, reveals, counters, progress, chat typing. */
(function () {
  "use strict";
  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---- theme toggle (initial theme set inline in <head>) ---- */
  function syncToggle() {
    var dark = document.documentElement.getAttribute("data-theme") === "dark";
    document.querySelectorAll(".theme-toggle").forEach(function (btn) {
      btn.setAttribute("aria-pressed", dark ? "true" : "false");
      var ico = btn.querySelector(".tt-ico"), label = btn.querySelector(".tt-label");
      if (ico) ico.textContent = dark ? "☀️" : "🌙";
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
      document.dispatchEvent(new CustomEvent("asp:theme", { detail: next }));
    });
  });
  syncToggle();

  /* ---- staggered reveal ---- */
  var revealEls = document.querySelectorAll(".card, .stat-card, .empty-state");
  revealEls.forEach(function (el, i) {
    el.classList.add("reveal");
    el.style.setProperty("--d", Math.min(i * 0.07, 0.56) + "s");
  });
  if (reduced || !("IntersectionObserver" in window)) {
    revealEls.forEach(function (el) { el.classList.add("revealed"); });
  } else {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add("revealed"); io.unobserve(en.target); }
      });
    }, { threshold: 0.08, rootMargin: "0px 0px -4% 0px" });
    revealEls.forEach(function (el) { io.observe(el); });
    /* safety: never leave content hidden */
    setTimeout(function () {
      revealEls.forEach(function (el) { el.classList.add("revealed"); });
    }, 2500);
  }

  /* ---- animated progress bars (width from data-progress or inline style) ---- */
  document.querySelectorAll(".progress-bar").forEach(function (bar) {
    var target = bar.getAttribute("data-progress");
    if (target === null) {
      var m = (bar.getAttribute("style") || "").match(/width:\s*([\d.]+)%/);
      target = m ? m[1] : "0";
    }
    bar.style.width = "0%";
    requestAnimationFrame(function () {
      requestAnimationFrame(function () { bar.style.width = target + "%"; });
    });
  });

  /* ---- count-up stat numbers ---- */
  document.querySelectorAll(".stat-number").forEach(function (el) {
    var raw = el.textContent.trim();
    var match = raw.match(/^([\d.]+)(.*)$/);
    if (!match || reduced) return;
    var end = parseFloat(match[1]), suffix = match[2] || "";
    if (!isFinite(end) || end === 0) return;
    var decimals = (match[1].split(".")[1] || "").length;
    var start = null, dur = 1100;
    function step(ts) {
      if (!start) start = ts;
      var p = Math.min((ts - start) / dur, 1);
      var eased = 1 - Math.pow(1 - p, 3);
      el.textContent = (end * eased).toFixed(decimals) + suffix;
      if (p < 1) requestAnimationFrame(step);
      else el.textContent = raw;
    }
    el.textContent = (0).toFixed(decimals) + suffix;
    requestAnimationFrame(step);
  });

  /* ---- flash auto-dismiss ---- */
  document.querySelectorAll(".alert").forEach(function (alertEl) {
    setTimeout(function () {
      alertEl.classList.add("alert-dismissing");
      setTimeout(function () { alertEl.remove(); }, 450);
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
          userBubble.textContent = q.value.trim();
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

  /* ---- chart defaults follow theme ---- */
  if (window.Chart) {
    var dark = document.documentElement.getAttribute("data-theme") === "dark";
    Chart.defaults.color = dark ? "#aab0d4" : "#59617f";
    Chart.defaults.borderColor = dark ? "rgba(148,150,255,.16)" : "rgba(99,102,241,.13)";
    Chart.defaults.font.family = "'Inter',system-ui,sans-serif";
    Chart.defaults.animation = reduced ? false : { duration: 1100, easing: "easeOutQuart" };
  }
})();
