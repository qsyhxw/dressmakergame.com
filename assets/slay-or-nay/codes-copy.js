(function () {
  var buttons = document.querySelectorAll("[data-copy-code]");
  if (!buttons.length) return;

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

  buttons.forEach(function (btn) {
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
})();
