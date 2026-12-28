/* Snipe for Baddies — Zones & Updates Database Filter & Sorter (Zero external requests, safe query-param preselect) */
(function () {
  "use strict";

  var searchEl = document.getElementById("sfb-zone-search");
  var releaseEl = document.getElementById("sfb-zone-release");
  var statusEl = document.getElementById("sfb-zone-status");
  var sortEl = document.getElementById("sfb-zone-sort");
  var resetBtn = document.getElementById("sfb-zone-reset");
  var tbody = document.getElementById("sfb-zones-tbody");
  var countEl = document.getElementById("sfb-zones-count");
  var emptyRow = document.getElementById("sfb-zones-empty");

  if (!tbody) return;

  var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr[data-zone-row]"));

  function selectSafeOption(sel, rawVal) {
    if (!sel || !rawVal) return false;
    var target = String(rawVal).trim();
    for (var i = 0; i < sel.options.length; i += 1) {
      if (sel.options[i].value === target) {
        sel.value = target;
        return true;
      }
    }
    return false;
  }

  function applySort() {
    var mode = sortEl ? sortEl.value : "order-asc";
    var sorted = rows.slice().sort(function (a, b) {
      var oa = parseInt(a.getAttribute("data-order") || "0", 10);
      var ob = parseInt(b.getAttribute("data-order") || "0", 10);
      var na = (a.getAttribute("data-name") || "").toLowerCase();
      var nb = (b.getAttribute("data-name") || "").toLowerCase();
      if (mode === "order-desc") return ob - oa;
      if (mode === "name-asc") return na < nb ? -1 : na > nb ? 1 : 0;
      return oa - ob;
    });
    sorted.forEach(function (tr) {
      tbody.insertBefore(tr, emptyRow || null);
    });
    rows = sorted;
  }

  function applyFilters() {
    applySort();
    var q = searchEl ? (searchEl.value || "").trim().toLowerCase() : "";
    var rel = releaseEl ? releaseEl.value : "all";
    var st = statusEl ? statusEl.value : "all";
    var shown = 0;

    rows.forEach(function (tr) {
      var rowRel = tr.getAttribute("data-release") || "";
      var rowSt = tr.getAttribute("data-status") || "";
      var cells = Array.prototype.slice.call(tr.querySelectorAll("td"));
      var hay = cells.map(function (c) { return (c.textContent || "").trim(); }).join(" ").toLowerCase();
      var matchQ = !q || hay.indexOf(q) !== -1;
      var matchRel = rel === "all" || rowRel === rel;
      var matchSt = st === "all" || rowSt === st;
      var visible = matchQ && matchRel && matchSt;
      tr.hidden = !visible;
      if (visible) shown += 1;
    });

    if (emptyRow) {
      emptyRow.hidden = shown > 0;
    }
    if (countEl) {
      countEl.textContent = "Showing " + shown + " of " + rows.length + " tracked zones.";
    }
  }

  function unlockHashTarget() {
    var h = (window.location.hash || "").replace(/^#/, "");
    if (!h) return;
    var el = document.getElementById(h);
    if (el && el.hasAttribute("data-zone-row") && el.hidden) {
      if (searchEl) searchEl.value = "";
      if (releaseEl) releaseEl.value = "all";
      if (statusEl) statusEl.value = "all";
      applyFilters();
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }

  try {
    var params = new URLSearchParams(window.location.search);
    if (params.has("release")) selectSafeOption(releaseEl, params.get("release"));
    if (params.has("status")) selectSafeOption(statusEl, params.get("status"));
    if (params.has("sort")) selectSafeOption(sortEl, params.get("sort"));
    if (params.has("q") && searchEl) searchEl.value = String(params.get("q") || "").slice(0, 80);
  } catch (_) {
    /* ignore malformed query strings */
  }

  if (searchEl) searchEl.addEventListener("input", applyFilters);
  if (releaseEl) releaseEl.addEventListener("change", applyFilters);
  if (statusEl) statusEl.addEventListener("change", applyFilters);
  if (sortEl) sortEl.addEventListener("change", applyFilters);
  if (resetBtn) {
    resetBtn.addEventListener("click", function () {
      if (searchEl) searchEl.value = "";
      if (releaseEl) releaseEl.value = "all";
      if (statusEl) statusEl.value = "all";
      if (sortEl) sortEl.value = "order-asc";
      applyFilters();
    });
  }

  window.addEventListener("hashchange", unlockHashTarget);
  applyFilters();
  unlockHashTarget();
})();
