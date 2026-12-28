/* Snipe for Baddies — Code Copy & Filter Helper (Zero external requests, strict clipboard fallback) */
(function () {
  "use strict";

  function selectTextFallback(text) {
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
    } catch (_) {
      ok = false;
    }
    document.body.removeChild(ta);
    return ok;
  }

  function highlightCodePill(btn) {
    var wrap = btn.closest("[data-code-wrap], tr");
    if (!wrap) return;
    var pill = wrap.querySelector("[data-code-text]");
    if (!pill || !window.getSelection) return;
    var range = document.createRange();
    range.selectNodeContents(pill);
    var sel = window.getSelection();
    if (sel) {
      sel.removeAllRanges();
      sel.addRange(range);
    }
  }

  function setBtnState(btn, label, copied) {
    var orig = btn.getAttribute("data-orig-label") || btn.textContent;
    if (!btn.getAttribute("data-orig-label")) {
      btn.setAttribute("data-orig-label", orig);
    }
    btn.textContent = label;
    btn.classList.toggle("is-copied", Boolean(copied));
    if (btn._sfbTimer) {
      clearTimeout(btn._sfbTimer);
    }
    btn._sfbTimer = setTimeout(function () {
      btn.textContent = orig;
      btn.classList.remove("is-copied");
    }, 2200);
  }

  function handleCopy(btn) {
    var code = btn.getAttribute("data-copy-code") || "";
    if (!code) return;
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      try {
        var p = navigator.clipboard.writeText(code);
        if (p && typeof p.then === "function") {
          p.then(
            function () {
              setBtnState(btn, "Copied", true);
            },
            function () {
              if (selectTextFallback(code)) {
                setBtnState(btn, "Copied", true);
              } else {
                highlightCodePill(btn);
                setBtnState(btn, "Copy manually", false);
              }
            }
          );
          return;
        }
      } catch (_) {
        /* fall through to execCommand fallback */
      }
    }
    if (selectTextFallback(code)) {
      setBtnState(btn, "Copied", true);
    } else {
      highlightCodePill(btn);
      setBtnState(btn, "Copy manually", false);
    }
  }

  document.addEventListener("click", function (ev) {
    var btn = ev.target && ev.target.closest ? ev.target.closest("[data-copy-code]") : null;
    if (btn) {
      ev.preventDefault();
      handleCopy(btn);
    }
  });

  /* Optional search/filter on the /codes/ table */
  var searchEl = document.getElementById("sfb-code-search");
  var tbody = document.getElementById("sfb-codes-tbody");
  var countEl = document.getElementById("sfb-codes-count");
  var emptyRow = document.getElementById("sfb-codes-empty");

  if (searchEl && tbody) {
    var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr[data-code-row]"));
    var applyFilter = function () {
      var q = (searchEl.value || "").trim().toLowerCase();
      var shown = 0;
      rows.forEach(function (tr) {
        var cells = Array.prototype.slice.call(tr.querySelectorAll("td"));
        var hay = cells.map(function (c) { return (c.textContent || "").trim(); }).join(" ").toLowerCase();
        var ok = !q || hay.indexOf(q) !== -1;
        tr.hidden = !ok;
        if (ok) shown += 1;
      });
      if (emptyRow) {
        emptyRow.hidden = rows.length === 0 || shown > 0;
      }
      if (countEl) {
        countEl.textContent = "Showing " + shown + " of " + rows.length + " active codes.";
      }
    };
    searchEl.addEventListener("input", applyFilter);
    applyFilter();
  }
})();
