(function () {
  var starsInput = document.getElementById("current-stars");
  var table = document.getElementById("ranks-table");
  var outRank = document.getElementById("rank-current");
  var outNext = document.getElementById("rank-next-gap");
  var outPro = document.getElementById("rank-pro-gap");
  var outTop = document.getElementById("rank-max-gap");
  if (!starsInput || !table || !outRank || !outNext || !outPro || !outTop) return;

  var PRO_STARS = parseInt(table.getAttribute("data-pro-stars") || "3000", 10) || 3000;
  var rows = Array.prototype.slice.call(table.querySelectorAll("tbody tr[data-min-stars]"));
  var tiers = rows.map(function (tr) {
    return {
      tr: tr,
      name: tr.getAttribute("data-rank-name") || "",
      min: parseInt(tr.getAttribute("data-min-stars") || "0", 10) || 0,
      reward: tr.getAttribute("data-reward") || "None"
    };
  });
  var MAX_STARS = parseInt(table.getAttribute("data-max-stars") || "", 10) || (tiers.length ? tiers[tiers.length - 1].min : 150000);
  var MAX_NAME = tiers.length ? tiers[tiers.length - 1].name : "Fashion Goddess";

  function fmt(n) {
    return n.toLocaleString("en-US");
  }

  function parseNonNegInt(inputEl) {
    var raw = (inputEl.value || "").trim();
    if (!raw) return 0;
    var n = Number(raw);
    if (!isFinite(n) || n < 0) return 0;
    return Math.floor(n);
  }

  function update() {
    var stars = parseNonNegInt(starsInput);
    var idx = 0;
    for (var i = 0; i < tiers.length; i++) {
      if (stars >= tiers[i].min) idx = i;
    }
    var cur = tiers[idx];
    var nxt = idx + 1 < tiers.length ? tiers[idx + 1] : null;
    rows.forEach(function (tr, i) {
      if (i === idx) tr.classList.add("is-highlight");
      else tr.classList.remove("is-highlight");
    });

    outRank.textContent = cur.name;
    if (nxt) {
      outNext.textContent = fmt(Math.max(0, nxt.min - stars)) + " to " + nxt.name;
    } else {
      outNext.textContent = "Max rank reached";
    }
    if (stars >= PRO_STARS) {
      outPro.textContent = "Unlocked (" + fmt(PRO_STARS) + "+)";
    } else {
      outPro.textContent = fmt(PRO_STARS - stars) + " Stars needed";
    }
    if (stars >= MAX_STARS) {
      outTop.textContent = MAX_NAME;
    } else {
      outTop.textContent = fmt(MAX_STARS - stars) + " Stars";
    }
  }

  starsInput.addEventListener("input", update);
  update();
})();
