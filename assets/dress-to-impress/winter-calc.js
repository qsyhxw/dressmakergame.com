(function () {
  var table = document.getElementById("snowflake-shop-table");
  var tbody = table ? table.querySelector("tbody") : null;
  var ownedInput = document.getElementById("owned-snowflakes");
  var catSelect = document.getElementById("shop-category");
  var sortSelect = document.getElementById("shop-sort");
  var searchInput = document.getElementById("shop-search");
  var countEl = document.getElementById("shop-count");
  var outCount = document.getElementById("calc-selected-count");
  var outCost = document.getElementById("calc-total-cost");
  var outRemain = document.getElementById("calc-remaining");
  var outRuns = document.getElementById("calc-workshop-runs");
  var btnHigh = document.getElementById("pick-high-priority");
  var btnAll = document.getElementById("pick-all-items");
  var btnClear = document.getElementById("pick-clear-items");
  if (!tbody || !outCount || !outCost || !outRemain || !outRuns) return;

  var PAYOUT = parseInt(table.getAttribute("data-payout") || "2400", 10) || 2400;
  var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr[data-shop-row]"));
  var emptyRow = document.createElement("tr");
  emptyRow.id = "shop-empty-row";
  emptyRow.hidden = true;
  var emptyTd = document.createElement("td");
  emptyTd.colSpan = 5;
  emptyTd.textContent = "No Snowflake Shop items match your filter. Reset the category or search box to view all 11 items.";
  emptyRow.appendChild(emptyTd);
  tbody.appendChild(emptyRow);

  function fmt(n) {
    return n.toLocaleString("en-US");
  }

  function parseNonNegInt(inputEl) {
    if (!inputEl) return 0;
    var raw = (inputEl.value || "").trim();
    if (!raw) return 0;
    var n = Number(raw);
    if (!isFinite(n) || n < 0) return 0;
    return Math.floor(n);
  }

  function recalc() {
    var selected = 0;
    var total = 0;
    rows.forEach(function (tr) {
      var cb = tr.querySelector("input[type='checkbox']");
      var cost = parseInt(tr.getAttribute("data-cost") || "0", 10) || 0;
      if (cb && cb.checked) {
        selected += 1;
        total += cost;
        tr.classList.add("is-highlight");
      } else {
        tr.classList.remove("is-highlight");
      }
    });
    var owned = parseNonNegInt(ownedInput);
    var remain = Math.max(0, total - owned);
    var runs = remain > 0 ? Math.ceil(remain / PAYOUT) : 0;
    outCount.textContent = selected + " / " + rows.length;
    outCost.textContent = fmt(total);
    outRemain.textContent = fmt(remain);
    outRuns.textContent = fmt(runs) + " runs";
  }

  function rowText(tr) {
    var cells = Array.prototype.slice.call(tr.querySelectorAll("td"));
    return cells.map(function (c) { return (c.textContent || "").trim(); }).join(" ").toLowerCase();
  }

  function sortRows() {
    var mode = sortSelect ? sortSelect.value : "cost-desc";
    var prioRank = { High: 1, Medium: 2, Low: 3 };
    rows.sort(function (a, b) {
      var ca = parseInt(a.getAttribute("data-cost") || "0", 10) || 0;
      var cb = parseInt(b.getAttribute("data-cost") || "0", 10) || 0;
      var na = (a.getAttribute("data-name") || "").toLowerCase();
      var nb = (b.getAttribute("data-name") || "").toLowerCase();
      if (mode === "cost-asc") return ca !== cb ? ca - cb : na.localeCompare(nb);
      if (mode === "name") return na.localeCompare(nb);
      if (mode === "priority") {
        var pa = prioRank[a.getAttribute("data-priority") || "Low"] || 9;
        var pb = prioRank[b.getAttribute("data-priority") || "Low"] || 9;
        return pa !== pb ? pa - pb : cb - ca;
      }
      return cb !== ca ? cb - ca : na.localeCompare(nb);
    });
    rows.forEach(function (tr) { tbody.insertBefore(tr, emptyRow); });
  }

  function applyFilter() {
    sortRows();
    var q = searchInput ? (searchInput.value || "").trim().toLowerCase() : "";
    var cat = catSelect ? catSelect.value : "all";
    var shown = 0;
    rows.forEach(function (tr) {
      var okCat = cat === "all" || tr.getAttribute("data-category") === cat;
      var okQ = !q || rowText(tr).indexOf(q) !== -1;
      var vis = okCat && okQ;
      tr.hidden = !vis;
      if (vis) shown += 1;
    });
    emptyRow.hidden = shown > 0;
    if (countEl) {
      countEl.textContent = "Showing " + shown + " of " + rows.length + " Snowflake Shop items";
    }
  }

  rows.forEach(function (tr) {
    var cb = tr.querySelector("input[type='checkbox']");
    if (cb) cb.addEventListener("change", recalc);
  });
  if (ownedInput) ownedInput.addEventListener("input", recalc);
  if (searchInput) searchInput.addEventListener("input", applyFilter);
  if (catSelect) catSelect.addEventListener("change", applyFilter);
  if (sortSelect) sortSelect.addEventListener("change", applyFilter);
  if (btnHigh) {
    btnHigh.addEventListener("click", function () {
      rows.forEach(function (tr) {
        var cb = tr.querySelector("input[type='checkbox']");
        if (cb) cb.checked = tr.getAttribute("data-priority") === "High";
      });
      recalc();
    });
  }
  if (btnAll) {
    btnAll.addEventListener("click", function () {
      rows.forEach(function (tr) {
        var cb = tr.querySelector("input[type='checkbox']");
        if (cb) cb.checked = true;
      });
      recalc();
    });
  }
  if (btnClear) {
    btnClear.addEventListener("click", function () {
      rows.forEach(function (tr) {
        var cb = tr.querySelector("input[type='checkbox']");
        if (cb) cb.checked = false;
      });
      recalc();
    });
  }

  applyFilter();
  recalc();
})();
