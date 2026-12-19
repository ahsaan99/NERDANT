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

  var SOURCE = { arduino: "Arduino USB Sensor", simulated: "Simulated Data", browser: "Laptop Geolocation", ip: "Approximate IP Location",
                 mic: "Laptop Microphone", manual: "Manual Entry", online: "Online Weather" };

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
    var where = s.latitude.toFixed(5) + ", " + s.longitude.toFixed(5);
    if (s.location_method === "browser") { where += " (accuracy about " + (s.gps_accuracy_m != null ? Math.round(s.gps_accuracy_m) : "?") + " m)"; line("Location", where, SOURCE.browser); }
    else if (s.location_method === "ip") { line("Location", where + " (approximate, not GPS)", SOURCE.ip); }
    else { line("Location", where + " (no GPS accuracy)", SOURCE.manual); }
    if (s.gas) {
      line("MQ-135 gas response (relative)", s.gas.raw + " raw", s.gas.source === "simulated" ? SOURCE.simulated : SOURCE.arduino);
      if (s.gas.warming_up) { line("Note", "the sensor was still warming up"); }
    } else { line("MQ-135 gas response", "not recorded"); }
    var w = s.weather_source === "online" ? SOURCE.online : SOURCE.manual;
    line("Noise (relative index)", s.noise_index != null ? round1(s.noise_index) + " / 100" : "not recorded", s.noise_index != null ? SOURCE.mic : "");
    line("Temperature", s.temperature_c != null ? round1(s.temperature_c) + " \u00b0C" : "not recorded", s.temperature_c != null ? w : "");
    line("Humidity", s.humidity_pct != null ? round1(s.humidity_pct) + " %" : "not recorded", s.humidity_pct != null ? w : "");
    line("Pressure", s.pressure_hpa != null ? round1(s.pressure_hpa) + " hPa" : "not recorded", s.pressure_hpa != null ? w : "");
    if (s.weather_conditions) { line("Conditions", s.weather_conditions, w); }
    if (s.temperature_c != null || s.humidity_pct != null || s.pressure_hpa != null || s.weather_conditions) {
      line("Weather source", (s.env_source_note || "source not stated") + ", observed " + (s.env_observed_at ? s.env_observed_at.replace("T", " ") : "time not recorded"));
    }
    if (s.notes) { line("Notes", s.notes); }
    var a = doc.createElement("a"); a.href = "/map/surveys/" + s.id; a.textContent = "Open survey details";
    var p = doc.createElement("div"); p.appendChild(a); box.appendChild(p);
    return box;
  }

  window.NerdantMap = { SOURCE: SOURCE, colorFor: colorFor, layerValue: layerValue, heatState: heatState, buildPopup: buildPopup, PALETTE: PALETTE };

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

  var chartEl = q("[data-history-chart]"), captionEl = q("[data-chart-caption]");
  var tableBody = q("[data-history-table] tbody"), tableEmpty = q("[data-history-empty]");
  var markerById = {};

  function kindFor(s, key) {
    if (key === "gas") { return s.gas && s.gas.source === "simulated" ? "simulated" : "arduino"; }
    if (key === "noise") { return "mic"; }
    return s.weather_source === "online" ? "online" : "manual";
  }

  function tagSpan(kind) {
    var span = document.createElement("span"); span.className = "badge src-" + kind; span.textContent = SOURCE[kind]; return span;
  }

  function cell(tr, text, kind) {
    var td = document.createElement("td");
    td.appendChild(document.createTextNode(text));
    if (kind) { td.appendChild(document.createTextNode(" ")); td.appendChild(tagSpan(kind)); }
    tr.appendChild(td);
    return td;
  }

  function renderHistory(layer) {
    var pts = [];
    surveys.forEach(function (s) {
      var v = layerValue(s, layer.key);
      if (v !== null) { pts.push({ t: Date.parse(s.created_at), v: v, kind: kindFor(s, layer.key), label: (s.location_name || "Survey " + s.id) + ": " + round1(v) + " " + layer.unit_short }); }
    });
    captionEl.textContent = layer.label + " (" + layer.unit_short + ") for each saved survey, by the time it was saved. " + pts.length + " of " + surveys.length + " shown surveys have a value.";
    window.NerdantCharts.chart(chartEl, { points: pts, yDomain: [layer.min, layer.max], yLabel: layer.unit_short, connect: false,
      ariaLabel: layer.label + " by survey time", emptyText: "No surveys with a value for this layer yet." });

    tableBody.textContent = "";
    surveys.slice(0, 200).forEach(function (s) {
      var tr = document.createElement("tr"); tr.setAttribute("data-survey-row", s.id);
      cell(tr, s.created_at.replace("T", " ").replace("Z", " UTC"));
      var place = document.createElement("td"), a = document.createElement("a");
      a.href = "/map/surveys/" + s.id; a.textContent = s.location_name || "Survey " + s.id; place.appendChild(a); tr.appendChild(place);
      cell(tr, s.location_method === "browser" && s.gps_accuracy_m != null ? "\u00b1" + Math.round(s.gps_accuracy_m) + " m" : "", s.location_method);
      cell(tr, s.gas ? String(s.gas.raw) : "-", s.gas ? (s.gas.source === "simulated" ? "simulated" : "arduino") : "");
      cell(tr, s.noise_index != null ? round1(s.noise_index) : "-", s.noise_index != null ? "mic" : "");
      var w = s.weather_source === "online" ? "online" : "manual";
      cell(tr, s.temperature_c != null ? round1(s.temperature_c) + " \u00b0C" : "-", s.temperature_c != null ? w : "");
      cell(tr, s.humidity_pct != null ? round1(s.humidity_pct) + " %" : "-", s.humidity_pct != null ? w : "");
      cell(tr, s.pressure_hpa != null ? round1(s.pressure_hpa) + " hPa" : "-", s.pressure_hpa != null ? w : "");
      cell(tr, s.weather_conditions || "-", s.weather_conditions ? w : "");
      var go = document.createElement("td"), btn = document.createElement("button");
      btn.type = "button"; btn.className = "btn-small"; btn.textContent = "Locate";
      btn.addEventListener("click", function () {
        var m = markerById[s.id]; if (!m) { return; }
        window.scrollTo({ top: document.getElementById("map").getBoundingClientRect().top + window.scrollY - 70, behavior: "smooth" });
        map.setView(m.getLatLng(), Math.max(map.getZoom(), 13)); m.openPopup();
      });
      go.appendChild(btn); tr.appendChild(go); tableBody.appendChild(tr);
    });
    tableEmpty.textContent = surveys.length ? (surveys.length > 200 ? "Showing the newest 200 surveys." : "") : "No surveys match the current filters.";
  }

  function render() {
    var layer = currentLayer(), points = [], focused = null, all = [];
    markerById = {};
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
      markerById[s.id] = m;
      var node = m.getElement();
      if (node) { node.setAttribute("data-survey", s.id); node.setAttribute("data-has-value", has ? "1" : "0"); }
      all.push(m.getLatLng());
      if (has) { points.push([s.latitude, s.longitude, Math.min(1, Math.max(0, (v - layer.min) / (layer.max - layer.min)))]); }
      if (String(s.id) === focusId) { focused = m; }
    });
    renderLegend(layer, points.length);
    renderHeat(points, layer);
    renderHistory(layer);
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
