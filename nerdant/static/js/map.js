// Environmental map: survey points coloured by one measurement, legend, filters and an
// optional heat estimate. Popups are built from text nodes only (never HTML), because
// place names and notes are typed in by people.
(function () {
  "use strict";

  var PALETTE = ["#440154", "#3b528b", "#21908d", "#5dc863", "#fde725"];  // low -> high
  var NO_VALUE = "#8a8f93";

  function colorFor(value, min, max) {
    var t = Math.min(1, Math.max(0, (value - min) / (max - min)));
    var pos = t * (PALETTE.length - 1), i = Math.min(PALETTE.length - 2, Math.floor(pos)), f = pos - i;
    var a = PALETTE[i], b = PALETTE[i + 1], out = "#";
    for (var c = 1; c < 7; c += 2) {
      var x = parseInt(a.substr(c, 2), 16), y = parseInt(b.substr(c, 2), 16);
      out += ("0" + Math.round(x + (y - x) * f).toString(16)).slice(-2);
    }
    return out;
  }

  function layerValue(s, key) {
    var v = null;
    if (key === "gas") { v = s.gas ? s.gas.raw : null; }
    else if (key === "noise") { v = s.noise_index; }
    else if (key === "temperature") { v = s.temperature_c; }
    else if (key === "humidity") { v = s.humidity_pct; }
    else if (key === "pressure") { v = s.pressure_hpa; }
    return v === undefined ? null : v;
  }

  function heatState(count, minPoints) {
    if (count >= minPoints) {
      return { enabled: true, message: "Estimated intensity around the " + count + " surveys that have a value. The circles are the real measurements. Areas between survey points are not measured." };
    }
    return { enabled: false, message: "A heat estimate needs at least " + minPoints + " surveys with a value for this layer (" + count + " so far)." };
  }

  function round1(n) { return String(Math.round(n * 10) / 10); }

  function buildPopup(s, doc) {
    var box = doc.createElement("div");
    function line(label, value, tag, cls) {
      var d = doc.createElement("div");
      var k = doc.createElement("span"); k.className = "pk"; k.textContent = label + ": ";
      d.appendChild(k); d.appendChild(doc.createTextNode(value + (tag ? " [" + tag + "]" : "")));
      if (cls) { d.className = cls; }
      box.appendChild(d);
    }
    var h = doc.createElement("h3"); h.textContent = s.location_name || ("Survey " + s.id); box.appendChild(h);
    line("Saved", s.created_at);
    line("Location", s.latitude.toFixed(5) + ", " + s.longitude.toFixed(5) + (s.location_source === "phone" && s.gps_accuracy_m != null
      ? " (GPS accuracy about " + Math.round(s.gps_accuracy_m) + " m)" : " (entered manually, no GPS accuracy)"));
    if (s.gas) {
      var sim = s.gas.source === "simulated";
      line("MQ-135 gas response (relative)", s.gas.raw + " raw", sim ? "SIMULATED" : "Sensor");
      if (s.gas.warming_up) { line("Note", "the sensor was still warming up"); }
    } else { line("MQ-135 gas response", "not recorded"); }
    line("Noise (relative index)", s.noise_index != null ? round1(s.noise_index) + " / 100" : "not recorded", s.noise_index != null ? "Phone" : "");
    line("Temperature", s.temperature_c != null ? round1(s.temperature_c) + " \u00b0C" : "not recorded", s.temperature_c != null ? "Manual" : "");
    line("Humidity", s.humidity_pct != null ? round1(s.humidity_pct) + " %" : "not recorded", s.humidity_pct != null ? "Manual" : "");
    line("Pressure", s.pressure_hpa != null ? round1(s.pressure_hpa) + " hPa" : "not recorded", s.pressure_hpa != null ? "Manual" : "");
    if (s.temperature_c != null || s.humidity_pct != null || s.pressure_hpa != null) {
      line("Manual values", (s.env_source_note || "source not stated") + ", observed " + (s.env_observed_at ? s.env_observed_at.replace("T", " ") : "time not recorded"));
    }
    if (s.notes) { line("Notes", s.notes); }
    var a = doc.createElement("a"); a.href = "/map/surveys/" + s.id; a.textContent = "Open survey details";
    var p = doc.createElement("div"); p.appendChild(a); box.appendChild(p);
    return box;
  }

  window.NerdantMap = { colorFor: colorFor, layerValue: layerValue, heatState: heatState, buildPopup: buildPopup, PALETTE: PALETTE };

  var root = document.getElementById("map-root");
  if (!root || typeof L === "undefined") { return; }

  var layers = JSON.parse(root.dataset.layers), minHeat = parseInt(root.dataset.minHeat, 10);
  var q = function (sel) { return root.querySelector(sel); };
  var layerSel = q("[data-layer-select]"), rangeSel = q("[data-filter-range]"), sensorSel = q("[data-filter-sensor]");
  var heatToggle = q("[data-heat-toggle]"), heatNote = q("[data-heat-note]"), legend = q("[data-legend]");
  var countEl = q("[data-count]"), statusEl = q("[data-map-status]");

  // Opens on Liwa / Al Dhafra until surveys are loaded.
  var map = L.map("map").setView([23.13, 53.77], 9);
  var tiles = L.tileLayer(root.dataset.tiles, { attribution: root.dataset.attribution, maxZoom: 19 }).addTo(map);
  // The status line can carry several messages at once, e.g. "no surveys" and "no internet".
  var messages = { tiles: "", surveys: "" };
  function showStatus() { statusEl.textContent = [messages.surveys, messages.tiles].filter(Boolean).join(" "); }
  tiles.on("tileerror", function () {
    if (!messages.tiles) { messages.tiles = "The map background could not load (no internet?). Survey points are still shown."; showStatus(); }
  });
  var markers = L.layerGroup().addTo(map), heat = null, surveys = [], firstFit = true;
  var focusId = new URLSearchParams(window.location.search).get("survey");

  function currentLayer() { return layers.filter(function (l) { return l.key === layerSel.value; })[0]; }
  function el(tag, text, cls) { var e = document.createElement(tag); if (text) { e.textContent = text; } if (cls) { e.className = cls; } return e; }

  function renderLegend(layer, withValue) {
    legend.textContent = "";
    legend.appendChild(el("div", layer.label));
    legend.appendChild(el("div", "", "legend-bar"));
    var scale = el("div", "", "legend-scale");
    scale.appendChild(el("span", layer.min + " " + layer.unit_short)); scale.appendChild(el("span", layer.max + " " + layer.unit_short));
    legend.appendChild(scale);
    var grey = el("p", "", "muted small");
    grey.appendChild(el("span", "", "swatch")); grey.appendChild(document.createTextNode("No value for this layer"));
    legend.appendChild(grey);
    legend.appendChild(el("p", layer.note, "muted small"));
    legend.appendChild(el("p", withValue + " of " + surveys.length + " shown surveys have a value.", "small"));
  }

  function renderHeat(points, layer) {
    var state = heatState(points.length, minHeat);
    heatToggle.disabled = !state.enabled;
    heatNote.textContent = state.message;
    if (heat) { map.removeLayer(heat); heat = null; }
    if (!state.enabled) { heatToggle.checked = false; return; }
    if (heatToggle.checked) {
      heat = L.heatLayer(points, { radius: 40, blur: 30, minOpacity: 0.4, max: 1.0,
        gradient: { 0.0: PALETTE[0], 0.25: PALETTE[1], 0.5: PALETTE[2], 0.75: PALETTE[3], 1.0: PALETTE[4] } }).addTo(map);
    }
  }

  function render() {
    var layer = currentLayer(), points = [], focused = null, all = [];
    markers.clearLayers();
    surveys.forEach(function (s) {
      var v = layerValue(s, layer.key), has = v !== null;
      var m = L.circleMarker([s.latitude, s.longitude], {
        pane: "markerPane",  // above the heat layer, so the real points always stay visible
        radius: has ? 10 : 6, color: "#ffffff", weight: 2,
        fillColor: has ? colorFor(v, layer.min, layer.max) : NO_VALUE, fillOpacity: has ? 0.95 : 0.6
      });
      m.bindPopup(function () { return buildPopup(s, document); }, { maxWidth: 250, autoPanPaddingTopLeft: [56, 12], autoPanPaddingBottomRight: [16, 12] });
      m.addTo(markers);
      var node = m.getElement();
      if (node) { node.setAttribute("data-survey", s.id); node.setAttribute("data-has-value", has ? "1" : "0"); }
      all.push(m.getLatLng());
      if (has) { points.push([s.latitude, s.longitude, Math.min(1, Math.max(0, (v - layer.min) / (layer.max - layer.min)))]); }
      if (String(s.id) === focusId) { focused = m; }
    });
    renderLegend(layer, points.length);
    renderHeat(points, layer);
    if (firstFit && all.length) {
      firstFit = false;
      if (focused) { map.setView(focused.getLatLng(), 14); focused.openPopup(); }
      else { map.fitBounds(L.latLngBounds(all).pad(0.25), { maxZoom: 13 }); }
    }
  }

  var latestRequest = 0;
  function load() {
    var mine = ++latestRequest;  // an older answer arriving late must never replace a newer one
    var url = root.dataset.api + "?range=" + encodeURIComponent(rangeSel.value) + "&sensor=" + encodeURIComponent(sensorSel.value);
    fetch(url, { cache: "no-store" }).then(function (r) {
      if (!r.ok) { throw new Error("bad response"); }
      return r.json();
    }).then(function (body) {
      if (mine !== latestRequest) { return; }
      surveys = body.surveys;
      countEl.textContent = "Showing " + body.count + " of " + body.total + " survey" + (body.total === 1 ? "" : "s");
      messages.surveys = body.total === 0 ? "No surveys yet. Use New survey to add the first one." : "";
      showStatus();
      render();
    }).catch(function () { if (mine !== latestRequest) { return; } messages.surveys = "Could not load the surveys. Check the connection to the laptop and reload."; showStatus(); });
  }

  // Filters start open on wide screens and folded away on phones, so the map comes first.
  var more = q("[data-more-filters]");
  if (more && window.matchMedia("(min-width: 700px)").matches) { more.open = true; }

  layerSel.addEventListener("change", render);
  heatToggle.addEventListener("change", render);
  rangeSel.addEventListener("change", load);
  sensorSel.addEventListener("change", load);
  load();
})();
