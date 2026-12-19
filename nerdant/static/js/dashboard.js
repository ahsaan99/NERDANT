// Dashboard: live Arduino USB status, the live MQ-135 chart and the serial-port picker.
// The wording of the connection state comes from the server (snapshot.display), so every
// page says the same thing.
(function () {
  "use strict";

  function localTime(iso) { var d = new Date(iso); return isNaN(d.getTime()) ? iso : d.toLocaleTimeString(); }
  function lastText(snap) {
    var r = snap.reading;
    return r ? localTime(r.received_at) + " (" + Math.round(r.age_s) + " s ago)" : "no data yet";
  }
  function liveWindowLabel(now) {
    return function (t) { var s = Math.round((now - t) / 1000); return s <= 1 ? "now" : "-" + Math.round(s / 60 * 10) / 10 + " min"; };
  }

  window.NerdantDashboard = { lastText: lastText, localTime: localTime };

  var root = document.querySelector("[data-sensor-dashboard]");
  if (!root) { return; }
  var q = function (sel) { return root.querySelector(sel); };
  var conn = q("[data-dash-conn]"), port = q("[data-dash-port]"), raw = q("[data-dash-raw]"), tag = q("[data-dash-tag]");
  var warm = q("[data-dash-warm]"), last = q("[data-dash-last]"), warning = q("[data-dash-warning]"), message = q("[data-dash-message]");
  var live = q("[data-live-chart]");

  function render(snap) {
    var d = snap.display, r = snap.reading;
    conn.textContent = d.label;
    conn.className = "chip chip-sensor-" + d.kind;
    port.textContent = d.port_text;
    raw.textContent = r ? r.raw : "-";
    tag.textContent = "";
    if (r) {
      var span = document.createElement("span"), sim = r.source === "simulated";
      span.className = "badge src-" + (sim ? "simulated" : "arduino");
      span.textContent = sim ? "Simulated Data" : "Arduino USB Sensor";
      tag.appendChild(span);
    }
    warm.textContent = d.warmup_text;
    last.textContent = lastText(snap);
    last.setAttribute("data-iso", snap.last_received_at || "");
    // A stale or missing reading is always called out, not just coloured.
    warning.textContent = snap.warning || (snap.mode === "serial" && snap.status !== "connected" ? snap.message : "");
    message.textContent = snap.message;
  }

  function renderLive(readings) {
    var now = Date.now();
    // The window grows with the data until it reaches 5 minutes, so the first minutes are not squeezed to one edge.
    var firstT = readings.length ? Date.parse(readings[0].received_at) : now;
    var start = Math.min(now - 30 * 1000, Math.max(now - 5 * 60 * 1000, firstT - 15 * 1000));
    window.NerdantCharts.chart(live, {
      points: readings.map(function (r) { return { t: Date.parse(r.received_at), v: r.raw, kind: r.source === "simulated" ? "simulated" : "arduino",
                                                   label: new Date(r.received_at).toLocaleTimeString() + ": " + r.raw }; }),
      xDomain: [start, now], yDomain: [0, 1023], yLabel: "raw", connect: true,
      ariaLabel: "Live MQ-135 raw readings, last 5 minutes", xTickLabel: liveWindowLabel(now),
      emptyText: "No readings yet. The chart fills in as the Arduino sends data."
    });
  }

  function tick() {
    fetch("/api/sensor/latest", { cache: "no-store" }).then(function (r) { return r.json(); }).then(render)
      .catch(function () { conn.textContent = "Server not reachable"; conn.className = "chip chip-sensor-bad"; });
    fetch("/api/sensor/history?limit=150", { cache: "no-store" }).then(function (r) { return r.json(); })
      .then(function (b) { renderLive(b.readings); }).catch(function () {});
  }
  tick();
  setInterval(tick, 2000);

  // ----- serial port picker -----
  var details = q("details.port-box"), select = q("[data-port-select]"), manual = q("[data-port-manual]");
  var apply = q("[data-port-apply]"), status = q("[data-port-status]");

  function loadPorts() {
    fetch("/api/sensor/ports", { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (b) {
      select.textContent = "";
      if (!b.pyserial) {
        status.textContent = "pyserial is not installed, so ports cannot be listed. Run: python -m pip install -r requirements-hardware.txt";
      } else if (!b.ports.length) {
        status.textContent = "No serial ports found. Plug in the Arduino's USB cable, then reopen this box.";
      } else { status.textContent = ""; }
      var blank = document.createElement("option"); blank.value = ""; blank.textContent = b.ports.length ? "(choose a port)" : "(none found)";
      select.appendChild(blank);
      b.ports.forEach(function (p) {
        var o = document.createElement("option"); o.value = p.device; o.textContent = p.description;
        if (p.device === b.current) { o.selected = true; }
        select.appendChild(o);
      });
    }).catch(function () { status.textContent = "Could not list the ports."; });
  }
  details.addEventListener("toggle", function () { if (details.open) { loadPorts(); } });

  apply.addEventListener("click", function () {
    var chosen = manual.value.trim() || select.value;
    if (!chosen) { status.textContent = "Choose or type a port first."; return; }
    fetch("/api/sensor/port", { method: "POST", body: new URLSearchParams({ port: chosen }) })
      .then(function (r) { return r.json().then(function (b) { return { ok: r.ok, body: b }; }); })
      .then(function (res) {
        if (res.ok) { status.textContent = "Switching to " + chosen + "..."; manual.value = ""; tick(); }
        else { status.textContent = res.body.error || "That did not work."; }
      }).catch(function () { status.textContent = "Could not reach the server."; });
  });
})();
