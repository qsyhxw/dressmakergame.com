(function () {
  var table = document.getElementById("dti-codes-table");
  var tbody = table ? table.querySelector("tbody") : null;
  var searchInput = document.getElementById("codes-search");
  var catSelect = document.getElementById("codes-category");
  var resetBtn = document.getElementById("codes-reset");
  var countEl = document.getElementById("codes-count");

  function fallbackCopy(code, btn) {
    var ta = document.createElement("textarea");
    ta.value = code;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    var ok = false;
    try {
      ok = document.execCommand("copy") === true;
    } catch (e) {
      ok = false;
    }
    document.body.removeChild(ta);
    if (ok) {
      btn.textContent = "Copied";
    } else {
      btn.textContent = "Copy manually";
      var cell = btn.closest("tr") ? btn.closest("tr").querySelector("code") : null;
      if (cell && window.getSelection) {
        var range = document.createRange();
        range.selectNodeContents(cell);
        var sel = window.getSelection();
        if (sel) {
          sel.removeAllRanges();
          sel.addRange(range);
        }
      }
    }
    window.setTimeout(function () { btn.textContent = "Copy"; }, 2200);
  }

  document.querySelectorAll("[data-copy-code]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var code = btn.getAttribute("data-copy-code") || "";
      if (!code) return;
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        try {
          var p = navigator.clipboard.writeText(code);
          if (p && typeof p.then === "function") {
            p.then(function () {
              btn.textContent = "Copied";
              window.setTimeout(function () { btn.textContent = "Copy"; }, 2200);
            }, function () {
              fallbackCopy(code, btn);
            });
            return;
          }
        } catch (e) {
          fallbackCopy(code, btn);
          return;
        }
      }
      fallbackCopy(code, btn);
    });
  });

  if (!tbody || !searchInput || !catSelect || !countEl) return;

  var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr[data-code-row]"));
  var emptyRow = document.createElement("tr");
  emptyRow.id = "codes-empty-row";
  emptyRow.hidden = true;
  var emptyTd = document.createElement("td");
  emptyTd.colSpan = 5;
  emptyTd.textContent = "No active codes match that filter. Clear the search box or switch category to see all codes.";
  emptyRow.appendChild(emptyTd);
  tbody.appendChild(emptyRow);

  function rowText(tr) {
    var cells = Array.prototype.slice.call(tr.querySelectorAll("td"));
    return cells.map(function (c) { return (c.textContent || "").trim(); }).join(" ").toLowerCase();
  }

  function applyFilter() {
    var q = (searchInput.value || "").trim().toLowerCase();
    var cat = catSelect.value;
    var shown = 0;
    rows.forEach(function (tr) {
      var okCat = cat === "all" || tr.getAttribute("data-category") === cat;
      var okQ = !q || rowText(tr).indexOf(q) !== -1;
      var vis = okCat && okQ;
      tr.hidden = !vis;
      if (vis) shown += 1;
    });
    emptyRow.hidden = shown > 0;
    countEl.textContent = "Showing " + shown + " of " + rows.length + " active codes";
  }

  try {
    var params = new URLSearchParams(window.location.search);
    var pCat = params.get("cat");
    var pQ = params.get("q");
    if (pCat) {
      Array.prototype.slice.call(catSelect.options).forEach(function (opt) {
        if (opt.value === pCat) catSelect.value = pCat;
      });
    }
    if (pQ) searchInput.value = pQ;
  } catch (e) {}

  searchInput.addEventListener("input", applyFilter);
  catSelect.addEventListener("change", applyFilter);
  if (resetBtn) {
    resetBtn.addEventListener("click", function () {
      searchInput.value = "";
      catSelect.value = "all";
      applyFilter();
    });
  }
  applyFilter();
})();
