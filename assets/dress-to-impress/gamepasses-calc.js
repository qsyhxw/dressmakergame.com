(function () {
  var table = document.getElementById("gamepasses-table");
  var tbody = table ? table.querySelector("tbody") : null;
  var budgetInput = document.getElementById("robux-budget");
  var catSelect = document.getElementById("gp-category");
  var tierSelect = document.getElementById("gp-tier");
  var sortSelect = document.getElementById("gp-sort");
  var searchInput = document.getElementById("gp-search");
  var countEl = document.getElementById("gp-count");
  var outCount = document.getElementById("gp-selected-count");
  var outCost = document.getElementById("gp-total-cost");
  var outDiff = document.getElementById("gp-budget-diff");
  var outStatus = document.getElementById("gp-budget-status");
  var btnStarter = document.getElementById("pick-starter");
  var btnUtility = document.getElementById("pick-utility");
  var btnSale = document.getElementById("pick-sale");
  var btnClear = document.getElementById("pick-clear");
  if (!tbody || !outCount || !outCost || !outDiff || !outStatus) return;

  var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr[data-gp-row]"));
  var forSaleCount = rows.filter(function (tr) {
    return tr.getAttribute("data-for-sale") === "true";
  }).length;

  var emptyRow = document.createElement("tr");
  emptyRow.id = "gp-empty-row";
  emptyRow.hidden = true;
  var emptyTd = document.createElement("td");
  emptyTd.colSpan = 5;
  emptyTd.textContent = "No Dress to Impress (DTI) gamepasses match your filter. Reset the category, tier, or search box to view all " + rows.length + " passes.";
  emptyRow.appendChild(emptyTd);
  tbody.appendChild(emptyRow);

  function fmt(n) {
    return n.toLocaleString("en-US");
  }

  function parseBudget(inputEl) {
    if (!inputEl) return 0;
    var raw = (inputEl.value || "").trim();
    if (!raw) return 0;
    var n = Number(raw);
    if (!isFinite(n) || n < 0) return 0;
    if (n > 10000000) n = 10000000;
    return Math.floor(n);
  }

  function recalc() {
    var selected = 0;
    var total = 0;
    rows.forEach(function (tr) {
      var cb = tr.querySelector("input[type='checkbox']");
      var price = parseInt(tr.getAttribute("data-price") || "0", 10) || 0;
      if (cb && !cb.disabled && cb.checked) {
        selected += 1;
        total += price;
        tr.classList.add("is-highlight");
      } else {
        tr.classList.remove("is-highlight");
      }
    });
    var budget = parseBudget(budgetInput);
    outCount.textContent = selected + " / " + forSaleCount + " on sale";
    outCost.textContent = fmt(total) + " R$";
    if (total === 0) {
      outDiff.textContent = fmt(budget) + " R$ left";
      outStatus.textContent = "Select passes below";
    } else if (budget >= total) {
      outDiff.textContent = fmt(budget - total) + " R$ left";
      outStatus.textContent = "Within Budget";
    } else {
      outDiff.textContent = "Need +" + fmt(total - budget) + " R$";
      outStatus.textContent = "Over Budget";
    }
  }

  function rowText(tr) {
    var cells = Array.prototype.slice.call(tr.querySelectorAll("td"));
    return cells.map(function (c) { return (c.textContent || "").trim(); }).join(" ").toLowerCase();
  }

  function sortRows() {
    var mode = sortSelect ? sortSelect.value : "tier";
    var tierRank = { S: 1, A: 2, B: 3, C: 4, "Off-Sale": 5 };
    rows.sort(function (a, b) {
      var pa = parseInt(a.getAttribute("data-price") || "0", 10) || 0;
      var pb = parseInt(b.getAttribute("data-price") || "0", 10) || 0;
      var sa = a.getAttribute("data-for-sale") === "true" ? 0 : 1;
      var sb = b.getAttribute("data-for-sale") === "true" ? 0 : 1;
      var na = (a.getAttribute("data-name") || "").toLowerCase();
      var nb = (b.getAttribute("data-name") || "").toLowerCase();
      if (mode === "price-desc") {
        if (sa !== sb) return sa - sb;
        return pb !== pa ? pb - pa : na.localeCompare(nb);
      }
      if (mode === "price-asc") {
        if (sa !== sb) return sa - sb;
        return pa !== pb ? pa - pb : na.localeCompare(nb);
      }
      if (mode === "name") return na.localeCompare(nb);
      var ta = tierRank[a.getAttribute("data-tier") || "Off-Sale"] || 9;
      var tb = tierRank[b.getAttribute("data-tier") || "Off-Sale"] || 9;
      if (ta !== tb) return ta - tb;
      return pa !== pb ? pa - pb : na.localeCompare(nb);
    });
    rows.forEach(function (tr) { tbody.insertBefore(tr, emptyRow); });
  }

  function applyFilter() {
    sortRows();
    var q = searchInput ? (searchInput.value || "").trim().toLowerCase() : "";
    var cat = catSelect ? catSelect.value : "all";
    var tier = tierSelect ? tierSelect.value : "all";
    var shown = 0;
    rows.forEach(function (tr) {
      var okCat = cat === "all" || tr.getAttribute("data-category") === cat;
      var okTier = tier === "all" || tr.getAttribute("data-tier") === tier;
      var okQ = !q || rowText(tr).indexOf(q) !== -1;
      var vis = okCat && okTier && okQ;
      tr.hidden = !vis;
      if (vis) shown += 1;
    });
    emptyRow.hidden = shown > 0;
    if (countEl) {
      countEl.textContent = "Showing " + shown + " of " + rows.length + " official gamepasses";
    }
  }

  function selectBySlugs(slugSet) {
    rows.forEach(function (tr) {
      var cb = tr.querySelector("input[type='checkbox']");
      if (cb && !cb.disabled) {
        cb.checked = !!slugSet[tr.getAttribute("data-slug") || ""];
      }
    });
    recalc();
  }

  rows.forEach(function (tr) {
    var cb = tr.querySelector("input[type='checkbox']");
    if (cb && !cb.disabled) cb.addEventListener("change", recalc);
  });
  if (budgetInput) budgetInput.addEventListener("input", recalc);
  if (searchInput) searchInput.addEventListener("input", applyFilter);
  if (catSelect) catSelect.addEventListener("change", applyFilter);
  if (tierSelect) tierSelect.addEventListener("change", applyFilter);
  if (sortSelect) sortSelect.addEventListener("change", applyFilter);

  if (btnStarter) {
    btnStarter.addEventListener("click", function () {
      selectBySlugs({ "custom-makeup": true, "increased-item-limit": true });
    });
  }
  if (btnUtility) {
    btnUtility.addEventListener("click", function () {
      selectBySlugs({
        "vip-pass": true,
        "custom-makeup": true,
        "materials-plus": true,
        "run-faster": true,
        "increased-item-limit": true
      });
    });
  }
  if (btnSale) {
    btnSale.addEventListener("click", function () {
      rows.forEach(function (tr) {
        var cb = tr.querySelector("input[type='checkbox']");
        if (cb && !cb.disabled) {
          cb.checked = tr.getAttribute("data-on-sale") === "true";
        }
      });
      recalc();
    });
  }
  if (btnClear) {
    btnClear.addEventListener("click", function () {
      selectBySlugs({});
    });
  }

  applyFilter();
  recalc();
})();
