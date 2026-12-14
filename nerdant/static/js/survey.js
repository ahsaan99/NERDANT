// Environmental survey page: GPS, microphone noise estimate and live sensor status.
// The form also works without any of this: coordinates and weather values can be typed.
(function () {
  "use strict";

  // The noise index maps this phone's microphone level (dB relative to full scale)
  // onto 0-100. It is a RELATIVE indicator: not decibels, not calibrated.
  var FLOOR_DBFS = -70, CEIL_DBFS = -10;

  function noiseIndexFromRms(rms) {
    var db = 20 * Math.log10(Math.max(rms, 1e-5));
    var index = (db - FLOOR_DBFS) / (CEIL_DBFS - FLOOR_DBFS) * 100;
    return Math.round(Math.min(100, Math.max(0, index)) * 10) / 10;
  }

  function describeGeoError(code) {
    if (code === 1) { return "Location permission was denied. Allow it in the browser, or type the coordinates."; }
    if (code === 2) { return "Your position could not be determined. Move to open sky, or type the coordinates."; }
    if (code === 3) { return "Finding your position took too long. Try again, or type the coordinates."; }
    return "Could not get your location. You can type the coordinates instead.";
  }

  // Rough bounding box of the UAE, to catch swapped or mistyped coordinates.
  function outsideUae(lat, lon) { return lat < 22.4 || lat > 26.2 || lon < 51.5 || lon > 56.6; }

  // What the sensor panel should show for one /api/sensor/latest answer.
  function describeSensor(snap) {
    var r = snap.reading;
    var out = { kind: "off", label: "Switched off", raw: r ? r.raw : "-", age: "", canInclude: false, include: false, seq: r ? r.seq : "" };
    if (snap.mode === "off") { return out; }
    if (snap.simulated) { out.label = "SIMULATED"; out.kind = "sim"; }
    else if (snap.status === "connected") { out.label = "Connected"; out.kind = "ok"; }
    else if (snap.status === "error") { out.label = "Error"; out.kind = "bad"; }
    else { out.label = "Not connected"; out.kind = "bad"; }
    if (r) { out.age = "reading " + Math.round(r.age_s) + " s ago"; }
    out.canInclude = !!(r && snap.fresh);
    out.include = out.canInclude && !r.warming_up;
    if (r && snap.fresh && r.warming_up) { out.label += " (warming up)"; out.kind = "warm"; }
    if (r && !snap.fresh) { out.label = "No recent reading"; out.kind = "bad"; }
    return out;
  }

  window.NerdantSurvey = { noiseIndexFromRms: noiseIndexFromRms, describeGeoError: describeGeoError,
                           outsideUae: outsideUae, describeSensor: describeSensor };

  var form = document.querySelector("[data-survey-form]");
  if (!form) { return; }
  var el = function (sel) { return form.querySelector(sel); };
  var secure = window.isSecureContext === true;

  // ---------- location ----------
  var latField = form.elements.latitude, lonField = form.elements.longitude;
  var sourceField = form.elements.location_source, accField = form.elements.gps_accuracy_m;
  var gpsButton = el("[data-use-gps]"), gpsStatus = el("[data-gps-status]"), accText = el("[data-accuracy]");

  function showAccuracy() {
    if (sourceField.value === "phone" && accField.value) {
      var acc = parseFloat(accField.value);
      accText.textContent = "GPS fix: accuracy about " + Math.round(acc) + " m" + (acc > 100 ? ". That is low; consider trying again in the open." : ".");
    } else if (latField.value || lonField.value) {
      accText.textContent = "Coordinates entered manually (no GPS accuracy).";
    } else { accText.textContent = ""; }
  }
  showAccuracy();

  [latField, lonField].forEach(function (field) {
    field.addEventListener("input", function () {   // typing over a GPS fix makes it a manual location
      sourceField.value = "manual"; accField.value = ""; showAccuracy();
    });
  });

  if (!secure || !navigator.geolocation) {
    gpsButton.disabled = true;
    gpsStatus.textContent = "GPS and the microphone need a secure page (HTTPS) or localhost. Type the coordinates instead, or see the README to set up HTTPS.";
  }
  gpsButton.addEventListener("click", function () {
    gpsStatus.textContent = "Finding your position...";
    navigator.geolocation.getCurrentPosition(function (pos) {
      latField.value = pos.coords.latitude.toFixed(6);
      lonField.value = pos.coords.longitude.toFixed(6);
      accField.value = pos.coords.accuracy.toFixed(1);
      sourceField.value = "phone";
      gpsStatus.textContent = outsideUae(pos.coords.latitude, pos.coords.longitude)
        ? "Position found, but it is outside the UAE. Check it is right." : "Position found.";
      showAccuracy();
    }, function (error) {
      gpsStatus.textContent = describeGeoError(error.code);
    }, { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 });
  });

  // ---------- microphone ----------
  var micButton = el("[data-mic-start]"), micClear = el("[data-mic-clear]");
  var noiseStatus = el("[data-noise-status]"), noiseResult = el("[data-noise-result]");
  var noiseField = form.elements.noise_index;

  function showNoise() {
    if (noiseField.value) {
      noiseResult.textContent = "";
      noiseResult.appendChild(document.createTextNode("Relative noise index: "));
      var strong = document.createElement("strong"); strong.textContent = noiseField.value;
      noiseResult.appendChild(strong); noiseResult.appendChild(document.createTextNode(" / 100"));
      micClear.hidden = false;
    } else { noiseResult.textContent = ""; micClear.hidden = true; }
  }
  showNoise();
  micClear.addEventListener("click", function () { noiseField.value = ""; showNoise(); });

  // Level is computed here, in the browser. Audio is never recorded, stored or sent.
  // The AudioContext is created straight away, inside the tap, because some browsers
  // (iOS Safari) only allow that during a user gesture, not after the permission prompt.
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

  if (!secure || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    micButton.disabled = true;
    noiseStatus.textContent = "The microphone needs a secure page (HTTPS) or localhost. You can skip the noise estimate.";
  }
  micButton.addEventListener("click", function () {
    micButton.disabled = true;
    noiseStatus.textContent = "Allow microphone access when asked...";
    measureNoise(5000).then(function (index) {
      noiseField.value = String(index);
      noiseStatus.textContent = "Done. The level was calculated on this phone; no audio was kept.";
      showNoise();
    }).catch(function () {
      noiseStatus.textContent = "Microphone not available, not allowed, or it gave no signal. The survey can continue without it.";
    }).then(function () { micButton.disabled = false; });
  });

  // ---------- sensor ----------
  var chip = el("[data-sensor-status]"), rawText = el("[data-sensor-raw]"), ageText = el("[data-sensor-age]");
  var msgText = el("[data-sensor-message]"), include = form.elements.include_sensor, seqField = form.elements.reading_seq;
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
