// Environmental survey page (runs on the laptop): browser location, an optional approximate
// internet location, the microphone noise estimate, optional online weather and the live
// Arduino USB panel. The form also works without any of this: everything can be typed.
(function () {
  "use strict";

  // The noise index maps the microphone level (dB relative to full scale) onto 0-100.
  // It is a RELATIVE indicator: not decibels, not calibrated.
  var FLOOR_DBFS = -70, CEIL_DBFS = -10;

  function noiseIndexFromRms(rms) {
    var db = 20 * Math.log10(Math.max(rms, 1e-5));
    var index = (db - FLOOR_DBFS) / (CEIL_DBFS - FLOOR_DBFS) * 100;
    return Math.round(Math.min(100, Math.max(0, index)) * 10) / 10;
  }

  function describeGeoError(code) {
    if (code === 1) { return "Location permission was denied. Allow it for this site in the browser (the icon next to the address) and in Windows Settings > Privacy > Location, or type the coordinates."; }
    if (code === 2) { return "This computer could not work out its position. Many laptops have no GPS; turn on Windows Location Services, or type the coordinates, or use the approximate internet estimate."; }
    if (code === 3) { return "Finding the position took too long. Try again, or type the coordinates."; }
    return "Could not get a location. You can type the coordinates instead.";
  }

  // Rough bounding box of the UAE, to catch swapped or mistyped coordinates.
  function outsideUae(lat, lon) { return lat < 22.4 || lat > 26.2 || lon < 51.5 || lon > 56.6; }

  var LOCATION_LABELS = { browser: "Laptop Geolocation", ip: "Approximate IP Location", manual: "Manual Entry" };

  function locationLabel(method, accuracy, hasCoords) {
    if (!hasCoords) { return ""; }
    if (method === "browser") { return LOCATION_LABELS.browser + (accuracy ? " (accuracy about " + Math.round(accuracy) + " m)" : ""); }
    if (method === "ip") { return LOCATION_LABELS.ip + " (approximate, not GPS)"; }
    return LOCATION_LABELS.manual + " (no GPS accuracy)";
  }

  // What the sensor panel shows for one /api/sensor/latest answer.
  function describeSensor(snap) {
    var r = snap.reading;
    var out = { kind: "off", label: "Switched off", raw: r ? r.raw : "-", age: "", canInclude: false, include: false, seq: r ? r.seq : "" };
    if (snap.mode === "off") { return out; }
    if (snap.simulated) { out.label = "SIMULATED"; out.kind = "sim"; }
    else if (snap.status === "connected") { out.label = "Connected"; out.kind = "ok"; }
    else if (snap.status === "error") { out.label = "Error"; out.kind = "bad"; }
    else { out.label = "Disconnected"; out.kind = "bad"; }
    if (r) { out.age = "last data " + Math.round(r.age_s) + " s ago"; }
    out.canInclude = !!(r && snap.fresh && !r.fault);
    out.include = out.canInclude && !r.warming_up;
    if (r && snap.fresh && r.warming_up) { out.label += " (warming up)"; out.kind = "warm"; }
    if (r && r.fault) { out.label = "Possible wiring fault"; out.kind = "bad"; }
    if (r && !snap.fresh) { out.label = "No recent data"; out.kind = "bad"; }
    return out;
  }

  window.NerdantSurvey = { noiseIndexFromRms: noiseIndexFromRms, describeGeoError: describeGeoError, outsideUae: outsideUae,
                           describeSensor: describeSensor, locationLabel: locationLabel };

  var form = document.querySelector("[data-survey-form]");
  if (!form) { return; }
  var el = function (sel) { return form.querySelector(sel); };
  var secure = window.isSecureContext === true;

  // ---------- location ----------
  var latField = form.elements.latitude, lonField = form.elements.longitude;
  var methodField = form.elements.location_method, accField = form.elements.gps_accuracy_m, locIdField = form.elements.location_fetch_id;
  var geoButton = el("[data-use-geolocation]"), ipButton = el("[data-ip-location]");
  var gpsStatus = el("[data-gps-status]"), sourceText = el("[data-location-source]");

  function showLocationSource() {
    sourceText.textContent = locationLabel(methodField.value, parseFloat(accField.value), !!(latField.value || lonField.value));
  }
  showLocationSource();

  [latField, lonField].forEach(function (field) {
    field.addEventListener("input", function () {   // typing over a fix makes it a manual entry
      methodField.value = "manual"; accField.value = ""; locIdField.value = ""; showLocationSource();
    });
  });

  if (!navigator.geolocation) {
    geoButton.disabled = true;
    gpsStatus.textContent = "This browser has no location support. Type the coordinates instead.";
  } else if (!secure) {
    geoButton.disabled = true;
    gpsStatus.textContent = "Location needs a secure page (HTTPS or localhost). On this laptop open http://127.0.0.1:5000 instead of the network address, or type the coordinates.";
  }
  geoButton.addEventListener("click", function () {
    gpsStatus.textContent = "Asking the browser for this computer's location...";
    navigator.geolocation.getCurrentPosition(function (pos) {
      latField.value = pos.coords.latitude.toFixed(6);
      lonField.value = pos.coords.longitude.toFixed(6);
      accField.value = pos.coords.accuracy.toFixed(1);
      methodField.value = "browser"; locIdField.value = "";
      gpsStatus.textContent = outsideUae(pos.coords.latitude, pos.coords.longitude)
        ? "Location found, but it is outside the UAE. Check it is right." : "Location found.";
      showLocationSource();
    }, function (error) {
      gpsStatus.textContent = describeGeoError(error.code);
    }, { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 });
  });

  function postForm(url, fields) {
    return fetch(url, { method: "POST", body: new URLSearchParams(fields), headers: { Accept: "application/json" } })
      .then(function (r) { return r.json().catch(function () { return { ok: false, error: "Unexpected answer from the server." }; }); });
  }

  if (ipButton) {
    ipButton.addEventListener("click", function () {
      gpsStatus.textContent = "Asking the location service (this sends this computer's public IP address)...";
      postForm("/api/location/ip", {}).then(function (body) {
        if (!body.ok) { gpsStatus.textContent = body.error; return; }
        latField.value = String(body.latitude); lonField.value = String(body.longitude);
        accField.value = ""; methodField.value = "ip"; locIdField.value = body.fetch_id;
        gpsStatus.textContent = "Approximate location" + (body.place ? ": " + body.place : "") + ". " + body.note;
        showLocationSource();
      }).catch(function () { gpsStatus.textContent = "Could not reach the server."; });
    });
  }

  // ---------- weather ----------
  var weatherFields = Array.prototype.slice.call(form.querySelectorAll("[data-weather-field]"));
  var fetchWeather = el("[data-fetch-weather]"), weatherStatus = el("[data-weather-status]"), weatherSource = el("[data-weather-source]");
  var weatherIdField = form.elements.weather_fetch_id;

  function showWeatherSource() {
    var any = weatherFields.some(function (f) { return f.value.trim() !== ""; });
    weatherSource.textContent = !any ? "none entered" : (weatherIdField.value ? "Online Weather" : "Manual Entry");
  }
  showWeatherSource();
  weatherFields.forEach(function (f) {
    f.addEventListener("input", function () { weatherIdField.value = ""; showWeatherSource(); });  // edited: no longer pure online data
  });

  if (fetchWeather) {
    fetchWeather.addEventListener("click", function () {
      if (!latField.value.trim() || !lonField.value.trim()) { weatherStatus.textContent = "Enter or find the coordinates first."; return; }
      weatherStatus.textContent = "Asking the weather service...";
      postForm("/api/weather", { latitude: latField.value, longitude: lonField.value }).then(function (body) {
        if (!body.ok) { weatherStatus.textContent = body.error; return; }
        var v = body.values;
        form.elements.temperature_c.value = v.temperature_c == null ? "" : v.temperature_c;
        form.elements.humidity_pct.value = v.humidity_pct == null ? "" : v.humidity_pct;
        form.elements.pressure_hpa.value = v.pressure_hpa == null ? "" : v.pressure_hpa;
        form.elements.weather_conditions.value = v.conditions || "";
        weatherIdField.value = body.fetch_id;
        weatherStatus.textContent = body.provider + (body.observed_at ? ". Observed " + body.observed_at.replace("T", " ") + " UTC." : ".");
        showWeatherSource();
      }).catch(function () { weatherStatus.textContent = "Could not reach the server. Enter the values manually."; });
    });
  }

  // ---------- microphone ----------
  var micButton = el("[data-mic-start]"), micClear = el("[data-mic-clear]");
  var noiseStatus = el("[data-noise-status]"), noiseResult = el("[data-noise-result]");
  var noiseField = form.elements.noise_index;

  function showNoise() {
    if (noiseField.value) {
      noiseResult.textContent = "";
      noiseResult.appendChild(document.createTextNode("Relative noise index: "));
      var strong = document.createElement("strong"); strong.textContent = noiseField.value;
      noiseResult.appendChild(strong); noiseResult.appendChild(document.createTextNode(" / 100 (Laptop Microphone)"));
      micClear.hidden = false;
    } else { noiseResult.textContent = ""; micClear.hidden = true; }
  }
  showNoise();
  micClear.addEventListener("click", function () { noiseField.value = ""; showNoise(); });

  // Level is computed here, in the browser. Audio is never recorded, stored or sent.
  // The AudioContext is created straight away, inside the click, because some browsers only
  // allow that during a user gesture, not after the permission prompt.
  function measureNoise(ms) {
    var AC = window.AudioContext || window.webkitAudioContext;
    var ctx = new AC(), stream = null, timer = null;
    if (ctx.resume) { ctx.resume(); }
    function cleanup() {
      clearInterval(timer);
      if (stream) { stream.getTracks().forEach(function (t) { t.stop(); }); }
      if (ctx.close) { ctx.close(); }
    }
    return navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false }
    }).then(function (s) {
      stream = s;
      var analyser = ctx.createAnalyser(); analyser.fftSize = 2048;
      ctx.createMediaStreamSource(stream).connect(analyser);
      var buffer = new Float32Array(analyser.fftSize), sumSquares = 0, count = 0, started = Date.now();
      return new Promise(function (resolve) {
        timer = setInterval(function () {
          analyser.getFloatTimeDomainData(buffer);
          for (var i = 0; i < buffer.length; i++) { sumSquares += buffer[i] * buffer[i]; }
          count += buffer.length;
          var left = Math.max(0, ms - (Date.now() - started));
          noiseStatus.textContent = "Listening... " + Math.ceil(left / 1000) + " s";
          if (left <= 0) { resolve({ rms: Math.sqrt(sumSquares / count), silent: sumSquares === 0 }); }
        }, 100);
      });
    }).then(function (result) {
      cleanup();
      // A perfectly flat zero means no signal at all (muted or blocked microphone), not a quiet place.
      if (result.silent) { throw new Error("no signal"); }
      return noiseIndexFromRms(result.rms);
    }, function (e) { cleanup(); throw e; });
  }

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    micButton.disabled = true;
    noiseStatus.textContent = "This browser cannot use the microphone here. You can skip the noise estimate.";
  } else if (!secure) {
    micButton.disabled = true;
    noiseStatus.textContent = "The microphone needs a secure page (HTTPS or localhost). On this laptop open http://127.0.0.1:5000. You can skip the noise estimate.";
  }
  micButton.addEventListener("click", function () {
    micButton.disabled = true;
    noiseStatus.textContent = "Allow microphone access when asked...";
    measureNoise(5000).then(function (index) {
      noiseField.value = String(index);
      noiseStatus.textContent = "Done. The level was calculated in the browser; no audio was kept.";
      showNoise();
    }).catch(function () {
      noiseStatus.textContent = "Microphone not available, not allowed, or it gave no signal. The survey can continue without it.";
    }).then(function () { micButton.disabled = false; });
  });

  // ---------- Arduino USB sensor ----------
  var chip = el("[data-sensor-status]"), rawText = el("[data-sensor-raw]"), ageText = el("[data-sensor-age]");
  var msgText = el("[data-sensor-message]"), warnText = el("[data-sensor-warning]");
  var include = form.elements.include_sensor, seqField = form.elements.reading_seq;
  var touched = include.checked;
  include.addEventListener("change", function () { touched = true; });

  function renderSensor(snap) {
    var d = describeSensor(snap);
    chip.textContent = d.label;
    chip.setAttribute("data-sensor-status", snap.status);
    chip.className = "chip chip-sensor-" + d.kind;
    rawText.textContent = d.raw;
    ageText.textContent = d.age;
    msgText.textContent = snap.message;
    warnText.textContent = snap.warning || "";
    if (d.seq !== "") { seqField.value = d.seq; }
    include.disabled = !d.canInclude;
    if (!d.canInclude) { include.checked = false; }
    else if (!touched) { include.checked = d.include; }
  }

  function poll() {
    fetch("/api/sensor/latest", { cache: "no-store" })
      .then(function (r) { return r.json(); }).then(renderSensor)
      .catch(function () { chip.textContent = "Server not reachable"; chip.className = "chip chip-sensor-bad"; include.disabled = true; include.checked = false; });
  }
  poll();
  setInterval(poll, 2000);
})();
