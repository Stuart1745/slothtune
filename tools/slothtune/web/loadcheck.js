/* Decision 204: a script that failed to load (a dropped connection) left a page that looked whole,
   with an ABORT that did nothing. By the load event every deferred script has run: if one didn't,
   say so over everything, and offer Connect nothing. Listed first in index.html, so it is the one
   most likely to have loaded. */
window.addEventListener("load", function () {
  var need = ["Plot", "App", "Learn", "HowTo", "Faults", "Trouble", "Battery", "Parts", "Tune", "Systems", "Guide", "Book", "Match"];
  var missing = need.filter(function (n) { try { return typeof eval(n) === "undefined"; } catch (e) { return true; } });
  if (!missing.length) return;
  var c = document.getElementById("connect");
  if (c) c.disabled = true;
  var d = document.createElement("div");
  d.className = "load-fail";
  d.setAttribute("role", "alert");
  d.innerHTML = "<b>Sloth Tune didn't load fully</b> (" + missing.join(", ") + " missing): ABORT and the tests can't work. "
    + "<button class=\"btn\" type=\"button\">Reload the page</button>";
  d.querySelector("button").onclick = function () { location.reload(); };
  document.body.prepend(d);
});
