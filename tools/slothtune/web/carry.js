/* Sloth Tune moved from port 5806 to 1745. A browser keeps a page's saved choices (log folder, tune
   level, checked lessons, touch or mouse) per port, so the new address starts empty. The server
   still answers on 5806 with one small page that sends its saved choices here (server.py
   LegacyHandler): copy the ones this address doesn't have yet, once, and reload so every tab reads
   them. Listed before the tabs' scripts in index.html. */
(function () {
  var OLD = "http://127.0.0.1:5806", DONE = "slothtune.carried";
  try {
    if (location.hostname !== "127.0.0.1" || location.port === "5806" || localStorage.getItem(DONE)) return;
  } catch (e) { return; }
  var frame = document.createElement("iframe");
  var stop = function () { window.removeEventListener("message", got); if (frame.parentNode) frame.remove(); };
  var got = function (ev) {
    if (ev.origin !== OLD || !ev.data || typeof ev.data.slothtuneCarry !== "object") return;
    stop();
    var saved = ev.data.slothtuneCarry, copied = 0;
    Object.keys(saved).forEach(function (k) {
      if (k.indexOf("slothtune.") === 0 && localStorage.getItem(k) === null) { localStorage.setItem(k, String(saved[k])); copied++; }
    });
    localStorage.setItem(DONE, new Date().toISOString());
    if (copied) location.reload();
  };
  window.addEventListener("message", got);
  frame.hidden = true;
  frame.src = OLD + "/carry";
  var add = function () { document.body.appendChild(frame); setTimeout(stop, 5000); };
  if (document.body) add(); else document.addEventListener("DOMContentLoaded", add);
})();
