(function () {
  var starsInput = document.getElementById("current-stars");
  var table = document.getElementById("ranks-table");
  var outRank = document.getElementById("rank-current");
  var outNext = document.getElementById("rank-next-gap");
  var outPro = document.getElementById("rank-pro-gap");
  var outTop = document.getElementById("rank-max-gap");
  if (!starsInput || !table || !outRank || !outNext || !outPro || !outTop) return;

  var rows = Array.prototype.slice.call(table.querySelectorAll("tbody tr[data-min-stars]"));
  var tiers = rows.map(function (tr) {
    return {
      tr: tr,
      name: tr.getAttribute("data-rank-name") || "",
      min: parseInt(tr.getAttribute("data-min-stars") || "0", 10) || 0,
      reward: tr.getAttribute("data-reward") || "None"
    };
  });

  function fmt(n) {
    return n.toLocaleString("en-US");
  }

  function update() {
    var raw = parseInt(starsInput.value || "0", 10);
    var stars = isNaN(raw) ? 0 : Math.max(0, raw);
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
    if (stars >= 3000) {
      outPro.textContent = "Unlocked (3,000+)";
    } else {
      outPro.textContent = fmt(3000 - stars) + " Stars needed";
    }
    if (stars >= 150000) {
      outTop.textContent = "Fashion Goddess";
    } else {
      outTop.textContent = fmt(150000 - stars) + " Stars";
    }
  }

  starsInput.addEventListener("input", update);
  update();
})();
