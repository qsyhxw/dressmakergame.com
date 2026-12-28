/* Snipe for Baddies — Gamepass Robux Budget Calculator & Sorter (Pure integer math, zero external requests) */
(function () {
  "use strict";

  var tbody = document.getElementById("sfb-gp-tbody");
  var totalEl = document.getElementById("sfb-gp-total");
  var countEl = document.getElementById("sfb-gp-count");
  var effectEl = document.getElementById("sfb-gp-effect");
  var sortEl = document.getElementById("sfb-gp-sort");
  var presetBtns = Array.prototype.slice.call(document.querySelectorAll("[data-gp-preset]"));

  if (!tbody || !totalEl || !countEl || !effectEl) return;

  var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr[data-gp-row]"));
  var boxes = Array.prototype.slice.call(tbody.querySelectorAll("input[type='checkbox'][data-gp-id]"));

  var PRESETS = {
    f2p: [],
    starter: ["2107607440", "2109178453"],
    afk: ["2107607440", "2109178453", "2113181851"],
    all: ["2107607440", "2109178453", "2113181851", "2129519487", "2128951560", "2130613773"]
  };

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
    var mode = sortEl ? sortEl.value : "priority";
    var tierRank = { S: 1, A: 2, B: 3 };
    var sorted = rows.slice().sort(function (a, b) {
      var pa = parseInt(a.getAttribute("data-price") || "0", 10);
      var pb = parseInt(b.getAttribute("data-price") || "0", 10);
      var ta = tierRank[a.getAttribute("data-tier") || "B"] || 9;
      var tb = tierRank[b.getAttribute("data-tier") || "B"] || 9;
      if (mode === "price-asc") return pa - pb;
      if (mode === "price-desc") return pb - pa;
      return ta !== tb ? ta - tb : pa - pb;
    });
    sorted.forEach(function (tr) {
      tbody.appendChild(tr);
    });
    rows = sorted;
  }

  function syncPresetState(activeKey) {
    presetBtns.forEach(function (btn) {
      btn.setAttribute("aria-pressed", btn.getAttribute("data-gp-preset") === activeKey ? "true" : "false");
    });
  }

  function recalc(presetKey) {
    var total = 0;
    var selected = [];
    boxes.forEach(function (cb) {
      if (cb.checked) {
        var price = parseInt(cb.getAttribute("data-gp-price") || "0", 10);
        if (!isNaN(price) && price > 0) {
          total += price;
        }
        selected.push(cb.getAttribute("data-gp-short") || cb.getAttribute("data-gp-name") || "");
      }
    });

    totalEl.textContent = "R$" + total.toLocaleString("en-US");
    countEl.textContent = selected.length + " / " + boxes.length + " passes";
    effectEl.textContent = selected.length > 0 ? selected.join(" + ") : "Free-to-Play (0 R$)";

    if (typeof presetKey === "string") {
      syncPresetState(presetKey);
    } else {
      var checkedIds = boxes.filter(function (b) { return b.checked; }).map(function (b) { return b.getAttribute("data-gp-id"); }).sort().join(",");
      var matched = "";
      Object.keys(PRESETS).forEach(function (k) {
        var target = PRESETS[k].slice().sort().join(",");
        if (target === checkedIds) matched = k;
      });
      syncPresetState(matched);
    }
  }

  function applyPreset(key) {
    if (!Object.prototype.hasOwnProperty.call(PRESETS, key)) return;
    var ids = PRESETS[key];
    boxes.forEach(function (cb) {
      cb.checked = ids.indexOf(cb.getAttribute("data-gp-id")) !== -1;
    });
    recalc(key);
  }

  presetBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      applyPreset(btn.getAttribute("data-gp-preset") || "f2p");
    });
  });

  boxes.forEach(function (cb) {
    cb.addEventListener("change", function () {
      recalc();
    });
  });

  if (sortEl) {
    sortEl.addEventListener("change", applySort);
  }

  var initialPreset = "starter";
  try {
    var params = new URLSearchParams(window.location.search);
    var p = (params.get("preset") || "").trim().toLowerCase();
    if (Object.prototype.hasOwnProperty.call(PRESETS, p)) {
      initialPreset = p;
    }
    if (params.has("sort")) {
      selectSafeOption(sortEl, params.get("sort"));
    }
  } catch (_) {
    /* ignore malformed query strings */
  }

  applySort();
  applyPreset(initialPreset);
})();
