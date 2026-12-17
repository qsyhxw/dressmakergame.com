(function () {
  "use strict";

  var table = document.getElementById("codes-table");
  if (!table) return;

  var tbody = table.querySelector("tbody");
  var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr[data-code-row]"));
  var emptyRow = document.getElementById("codes-empty-row");
  var searchInput = document.getElementById("codes-search");
  var countEl = document.getElementById("codes-count");
  var filterButtons = Array.prototype.slice.call(document.querySelectorAll("[data-category-filter]"));
  var resetBtn = document.getElementById("codes-reset");
  var activeCategory = "all";

  function rowSearchText(row) {
    var cells = row.querySelectorAll("td");
    var parts = [];
    for (var i = 0; i < cells.length; i++) {
      var txt = (cells[i].textContent || "").trim();
      if (txt) parts.push(txt);
    }
    var extra = row.getAttribute("data-theme-fit") || "";
    if (extra) parts.push(extra);
    return parts.join(" ").toLowerCase();
  }

  function updateFilter() {
    var query = (searchInput ? searchInput.value : "").trim().toLowerCase();
    var visible = 0;
    for (var i = 0; i < rows.length; i++) {
      var row = rows[i];
      var cat = row.getAttribute("data-category") || "";
      var catMatch = activeCategory === "all" || cat === activeCategory;
      var textMatch = !query || rowSearchText(row).indexOf(query) !== -1;
      var show = catMatch && textMatch;
      row.hidden = !show;
      if (show) visible++;
    }
    if (emptyRow) emptyRow.hidden = visible > 0;
    if (countEl) {
      countEl.textContent = "Showing " + visible + " of " + rows.length + " active codes";
    }
  }

  filterButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      activeCategory = btn.getAttribute("data-category-filter") || "all";
      filterButtons.forEach(function (b) {
        var isCurrent = b === btn;
        b.setAttribute("aria-pressed", isCurrent ? "true" : "false");
        b.classList.toggle("bg-appleText", isCurrent);
        b.classList.toggle("text-white", isCurrent);
        b.classList.toggle("bg-white", !isCurrent);
        b.classList.toggle("text-appleText", !isCurrent);
      });
      updateFilter();
    });
  });

  if (searchInput) {
    searchInput.addEventListener("input", updateFilter);
  }

  if (resetBtn) {
    resetBtn.addEventListener("click", function () {
      activeCategory = "all";
      if (searchInput) searchInput.value = "";
      filterButtons.forEach(function (b) {
        var isAll = (b.getAttribute("data-category-filter") || "") === "all";
        b.setAttribute("aria-pressed", isAll ? "true" : "false");
        b.classList.toggle("bg-appleText", isAll);
        b.classList.toggle("text-white", isAll);
        b.classList.toggle("bg-white", !isAll);
        b.classList.toggle("text-appleText", !isAll);
      });
      updateFilter();
    });
  }

  function selectCodeText(row) {
    if (!row) return;
    var codeEl = row.querySelector("code");
    if (!codeEl || !window.getSelection || !document.createRange) return;
    try {
      var range = document.createRange();
      range.selectNodeContents(codeEl);
      var sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
    } catch (e) {}
  }

  function fallbackCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.top = "-9999px";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.focus();
    ta.select();
    var ok = false;
    try {
      ok = document.execCommand("copy") === true;
    } catch (e) {
      ok = false;
    }
    document.body.removeChild(ta);
    return ok;
  }

  function setButtonFeedback(btn, label, ok) {
    var original = btn.getAttribute("data-label") || "Copy";
    btn.textContent = label;
    btn.setAttribute("data-copy-state", ok ? "copied" : "manual");
    window.clearTimeout(btn._copyTimer);
    btn._copyTimer = window.setTimeout(function () {
      btn.textContent = original;
      btn.removeAttribute("data-copy-state");
    }, ok ? 1800 : 2800);
  }

  table.addEventListener("click", function (event) {
    var btn = event.target.closest ? event.target.closest("[data-copy-code]") : null;
    if (!btn) return;
    var code = btn.getAttribute("data-copy-code") || "";
    var row = btn.closest("tr");
    if (!code) return;

    function handleFallback() {
      var ok = fallbackCopy(code);
      if (ok) {
        setButtonFeedback(btn, "Copied", true);
      } else {
        selectCodeText(row);
        setButtonFeedback(btn, "Copy manually", false);
      }
    }

    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      try {
        var promise = navigator.clipboard.writeText(code);
        if (promise && typeof promise.then === "function") {
          promise.then(
            function () {
              setButtonFeedback(btn, "Copied", true);
            },
            function () {
              handleFallback();
            }
          );
        } else {
          handleFallback();
        }
      } catch (e) {
        handleFallback();
      }
    } else {
      handleFallback();
    }
  });

  updateFilter();
})();
