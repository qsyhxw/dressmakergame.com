(function () {
  var table = document.getElementById("theme-db-table");
  var tbody = table ? table.querySelector("tbody") : null;
  var searchInput = document.getElementById("theme-search");
  var catSelect = document.getElementById("theme-category");
  var statusSelect = document.getElementById("theme-status");
  var sortSelect = document.getElementById("theme-sort");
  var resetBtn = document.getElementById("theme-reset");
  var countEl = document.getElementById("theme-count");
  if (!tbody || !searchInput || !catSelect || !statusSelect || !countEl) return;

  var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr[data-theme-row]"));
  var emptyRow = document.createElement("tr");
  emptyRow.id = "theme-empty-row";
  emptyRow.hidden = true;
  var emptyTd = document.createElement("td");
  emptyTd.colSpan = 5;
  emptyTd.textContent = "No themes match the current filter. Clear the search box or switch category to view all prompts.";
  emptyRow.appendChild(emptyTd);
  tbody.appendChild(emptyRow);

  function sortRows() {
    var mode = sortSelect ? sortSelect.value : "verified";
    rows.sort(function (a, b) {
      var na = (a.getAttribute("data-name") || "").toLowerCase();
      var nb = (b.getAttribute("data-name") || "").toLowerCase();
      if (mode === "name") return na.localeCompare(nb);
      if (mode === "category") {
        var ca = (a.getAttribute("data-category") || "").toLowerCase();
        var cb = (b.getAttribute("data-category") || "").toLowerCase();
        return ca !== cb ? ca.localeCompare(cb) : na.localeCompare(nb);
      }
      var sa = a.getAttribute("data-status-rank") || "9";
      var sb = b.getAttribute("data-status-rank") || "9";
      return sa !== sb ? sa.localeCompare(sb) : na.localeCompare(nb);
    });
    rows.forEach(function (r) { tbody.insertBefore(r, emptyRow); });
  }

  function rowSearchText(tr) {
    var cells = Array.prototype.slice.call(tr.querySelectorAll("td"));
    return cells.map(function (c) { return (c.textContent || "").trim(); }).join(" ").toLowerCase();
  }

  function applyFilter() {
    sortRows();
    var q = (searchInput.value || "").trim().toLowerCase();
    var cat = catSelect.value;
    var st = statusSelect.value;
    var shown = 0;
    rows.forEach(function (tr) {
      var okCat = cat === "all" || tr.getAttribute("data-category") === cat;
      var okSt = st === "all" || tr.getAttribute("data-status-group") === st;
      var okQ = !q || rowSearchText(tr).indexOf(q) !== -1;
      var visible = okCat && okSt && okQ;
      tr.hidden = !visible;
      if (visible) shown += 1;
    });
    emptyRow.hidden = shown > 0;
    countEl.textContent = "Showing " + shown + " of " + rows.length + " theme formulas";
  }

  searchInput.addEventListener("input", applyFilter);
  catSelect.addEventListener("change", applyFilter);
  statusSelect.addEventListener("change", applyFilter);
  if (sortSelect) sortSelect.addEventListener("change", applyFilter);
  if (resetBtn) {
    resetBtn.addEventListener("click", function () {
      searchInput.value = "";
      catSelect.value = "all";
      statusSelect.value = "all";
      if (sortSelect) sortSelect.value = "verified";
      applyFilter();
    });
  }
  applyFilter();
})();
