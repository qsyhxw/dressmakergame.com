(function () {
  var table = document.getElementById("dti-theme-db");
  var tbody = table ? table.querySelector("tbody") : null;
  var searchInput = document.getElementById("theme-search");
  var catSelect = document.getElementById("theme-category");
  var diffSelect = document.getElementById("theme-difficulty");
  var sortSelect = document.getElementById("theme-sort");
  var resetBtn = document.getElementById("theme-reset");
  var countEl = document.getElementById("theme-count");
  if (!tbody || !searchInput || !catSelect || !diffSelect || !countEl) return;

  var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr[data-theme-row]"));
  var emptyRow = document.createElement("tr");
  emptyRow.id = "theme-empty-row";
  emptyRow.hidden = true;
  var emptyTd = document.createElement("td");
  emptyTd.colSpan = 5;
  emptyTd.textContent = "No themes match the current filters. Clear the search box or switch category to view all formulas.";
  emptyRow.appendChild(emptyTd);
  tbody.appendChild(emptyRow);

  function sortRows() {
    var mode = sortSelect ? sortSelect.value : "tricky";
    var diffOrder = { Tricky: 1, Medium: 2, Popular: 3 };
    rows.sort(function (a, b) {
      var na = (a.getAttribute("data-name") || "").toLowerCase();
      var nb = (b.getAttribute("data-name") || "").toLowerCase();
      if (mode === "name") return na.localeCompare(nb);
      if (mode === "category") {
        var ca = (a.getAttribute("data-category") || "").toLowerCase();
        var cb = (b.getAttribute("data-category") || "").toLowerCase();
        return ca !== cb ? ca.localeCompare(cb) : na.localeCompare(nb);
      }
      var da = diffOrder[a.getAttribute("data-difficulty") || "Popular"] || 9;
      var db = diffOrder[b.getAttribute("data-difficulty") || "Popular"] || 9;
      return da !== db ? da - db : na.localeCompare(nb);
    });
    rows.forEach(function (tr) { tbody.insertBefore(tr, emptyRow); });
  }

  function rowText(tr) {
    var cells = Array.prototype.slice.call(tr.querySelectorAll("td"));
    return cells.map(function (c) { return (c.textContent || "").trim(); }).join(" ").toLowerCase();
  }

  function applyFilter() {
    sortRows();
    var q = (searchInput.value || "").trim().toLowerCase();
    var cat = catSelect.value;
    var diff = diffSelect.value;
    var shown = 0;
    rows.forEach(function (tr) {
      var okCat = cat === "all" || tr.getAttribute("data-category") === cat;
      var okDiff = diff === "all" || tr.getAttribute("data-difficulty") === diff;
      var okQ = !q || rowText(tr).indexOf(q) !== -1;
      var vis = okCat && okDiff && okQ;
      tr.hidden = !vis;
      if (vis) shown += 1;
    });
    emptyRow.hidden = shown > 0;
    countEl.textContent = "Showing " + shown + " of " + rows.length + " theme formulas";
  }

  try {
    var params = new URLSearchParams(window.location.search);
    var pCat = params.get("cat");
    var pDiff = params.get("diff");
    var pQ = params.get("q");
    if (pCat) {
      Array.prototype.slice.call(catSelect.options).forEach(function (opt) {
        if (opt.value === pCat) catSelect.value = pCat;
      });
    }
    if (pDiff) {
      Array.prototype.slice.call(diffSelect.options).forEach(function (opt) {
        if (opt.value === pDiff) diffSelect.value = pDiff;
      });
    }
    if (pQ) searchInput.value = pQ;
  } catch (e) {}

  searchInput.addEventListener("input", applyFilter);
  catSelect.addEventListener("change", applyFilter);
  diffSelect.addEventListener("change", applyFilter);
  if (sortSelect) sortSelect.addEventListener("change", applyFilter);
  if (resetBtn) {
    resetBtn.addEventListener("click", function () {
      searchInput.value = "";
      catSelect.value = "all";
      diffSelect.value = "all";
      if (sortSelect) sortSelect.value = "tricky";
      applyFilter();
    });
  }
  applyFilter();
})();
