(function () {
  "use strict";

  function initQuestFilter() {
    var table = document.getElementById("quest-table");
    if (!table) return;

    var tbody = table.querySelector("tbody");
    var searchInput = document.getElementById("quest-search");
    var typeSelect = document.getElementById("quest-type");
    var clientSelect = document.getElementById("quest-client");
    var hideSpoilers = document.getElementById("quest-hide-spoilers");
    var resetBtn = document.getElementById("quest-reset");
    var countEl = document.getElementById("quest-count");
    var emptyRow = document.getElementById("quest-empty-row");

    if (!tbody || !searchInput || !typeSelect || !clientSelect || !countEl) return;

    var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr[data-quest-row]"));
    var totalCount = rows.length;

    function selectOptionSafe(selectEl, rawVal) {
      if (!rawVal) return false;
      var target = String(rawVal).trim().toLowerCase();
      for (var i = 0; i < selectEl.options.length; i++) {
        if (selectEl.options[i].value.toLowerCase() === target) {
          selectEl.selectedIndex = i;
          return true;
        }
      }
      selectEl.selectedIndex = 0;
      return false;
    }

    function rowSearchText(row) {
      var cells = row.querySelectorAll("td");
      var parts = [];
      for (var i = 0; i < cells.length; i++) {
        parts.push((cells[i].textContent || "").trim());
      }
      return parts.join(" ").toLowerCase();
    }

    var rowMeta = rows.map(function (row) {
      return {
        el: row,
        type: (row.getAttribute("data-type") || "").toLowerCase(),
        client: (row.getAttribute("data-client") || "").toLowerCase(),
        spoiler: row.getAttribute("data-spoiler") === "true",
        text: rowSearchText(row)
      };
    });

    function applyFilters() {
      var q = (searchInput.value || "").trim().toLowerCase();
      var t = (typeSelect.value || "all").toLowerCase();
      var c = (clientSelect.value || "all").toLowerCase();
      var hideSp = hideSpoilers ? Boolean(hideSpoilers.checked) : false;

      var shown = 0;
      for (var i = 0; i < rowMeta.length; i++) {
        var m = rowMeta[i];
        var match = true;
        if (t !== "all" && m.type !== t) match = false;
        if (match && c !== "all" && m.client !== c) match = false;
        if (match && hideSp && m.spoiler) match = false;
        if (match && q && m.text.indexOf(q) === -1) match = false;

        m.el.hidden = !match;
        if (match) shown++;
      }

      if (emptyRow) {
        emptyRow.hidden = shown > 0;
      }

      var label = "Showing " + shown + " of " + totalCount + " quests";
      if (t !== "all" || c !== "all" || q || hideSp) {
        label += " (filtered)";
      }
      countEl.textContent = label;
    }

    // Apply URL query parameters safely without CSS selector interpolation
    try {
      var params = new URLSearchParams(window.location.search || "");
      var pType = params.get("type");
      var pClient = params.get("client");
      var pQuery = params.get("q");
      if (pType) selectOptionSafe(typeSelect, pType);
      if (pClient) selectOptionSafe(clientSelect, pClient);
      if (pQuery) searchInput.value = pQuery;
    } catch (e) {
      // Ignore malformed query string
    }

    // Quick preset links inside the page (e.g. "Filter all 24 Pigeon Quests")
    var quickLinks = document.querySelectorAll("[data-quest-preset]");
    for (var j = 0; j < quickLinks.length; j++) {
      quickLinks[j].addEventListener("click", function (ev) {
        var preset = this.getAttribute("data-quest-preset") || "all";
        selectOptionSafe(typeSelect, preset);
        clientSelect.selectedIndex = 0;
        searchInput.value = "";
        if (hideSpoilers) hideSpoilers.checked = false;
        applyFilters();
      });
    }

    searchInput.addEventListener("input", applyFilters);
    typeSelect.addEventListener("change", applyFilters);
    clientSelect.addEventListener("change", applyFilters);
    if (hideSpoilers) hideSpoilers.addEventListener("change", applyFilters);

    if (resetBtn) {
      resetBtn.addEventListener("click", function () {
        searchInput.value = "";
        typeSelect.selectedIndex = 0;
        clientSelect.selectedIndex = 0;
        if (hideSpoilers) hideSpoilers.checked = false;
        applyFilters();
      });
    }

    applyFilters();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initQuestFilter);
  } else {
    initQuestFilter();
  }
})();
