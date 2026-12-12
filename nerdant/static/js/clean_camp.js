// Clean Camp helpers. Everything here is optional: without JavaScript the same
// forms still work as ordinary form posts.
(function () {
  "use strict";

  var MAX_SIDE = 1600; // phone photos are shrunk before upload to save time and data

  // Shrink one photo with a canvas. If the browser cannot decode it, send it as is.
  function shrink(file) {
    return new Promise(function (resolve) {
      var url = URL.createObjectURL(file);
      var img = new Image();
      img.onload = function () {
        var scale = Math.min(1, MAX_SIDE / Math.max(img.width, img.height));
        var canvas = document.createElement("canvas");
        canvas.width = Math.round(img.width * scale);
        canvas.height = Math.round(img.height * scale);
        canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
        URL.revokeObjectURL(url);
        canvas.toBlob(function (blob) { resolve(blob || file); }, "image/jpeg", 0.82);
      };
      img.onerror = function () { URL.revokeObjectURL(url); resolve(file); };
      img.src = url;
    });
  }

  // Photo upload: shrink, send, then reload the page to show the results.
  document.querySelectorAll("form[data-upload]").forEach(function (form) {
    var status = form.querySelector("[data-upload-status]");
    var inputs = form.querySelectorAll("input[type=file]");
    function lock(locked) { inputs.forEach(function (i) { i.disabled = locked; }); }
    inputs.forEach(function (input) {
      input.addEventListener("change", function () {
        var files = Array.prototype.slice.call(input.files);
        if (!files.length) { return; }
        lock(true); // one upload at a time
        status.textContent = "Preparing " + files.length + " photo(s)...";
        Promise.all(files.map(shrink)).then(function (blobs) {
          var data = new FormData();
          blobs.forEach(function (blob, i) { data.append("photos", blob, "photo" + i + ".jpg"); });
          status.textContent = "Uploading and analysing...";
          return fetch(form.action, { method: "POST", body: data, headers: { Accept: "application/json" } });
        }).then(function (response) {
          return response.json().then(function (body) { return { ok: response.ok && body.ok, body: body }; });
        }).then(function (result) {
          if (result.ok) { window.location.reload(); return; }
          status.textContent = result.body.error || "Upload failed. Please try again.";
          input.value = ""; lock(false);
        }).catch(function () {
          status.textContent = "Upload failed. Check your connection and try again.";
          input.value = ""; lock(false);
        });
      });
    });
  });

  // Tap a photo to mark litter there.
  document.querySelectorAll(".photo[data-editable]").forEach(function (photo) {
    photo.addEventListener("click", function (event) {
      var rect = photo.getBoundingClientRect();
      var select = photo.closest(".scan").querySelector("[data-mark-category]");
      var data = new URLSearchParams({
        image_index: photo.dataset.image,
        category: select ? select.value : "other",
        x: ((event.clientX - rect.left) / rect.width).toFixed(4),
        y: ((event.clientY - rect.top) / rect.height).toFixed(4)
      });
      fetch("/clean-camp/scans/" + photo.dataset.scan + "/detections", {
        method: "POST", body: data, headers: { Accept: "application/json" }
      }).then(function () { window.location.reload(); });
    });
  });

  // Use the phone's GPS for a new campsite. Browsers only allow this on HTTPS or localhost.
  var gpsButton = document.querySelector("[data-use-gps]");
  if (gpsButton && navigator.geolocation && window.isSecureContext) {
    gpsButton.hidden = false;
    gpsButton.addEventListener("click", function () {
      var form = gpsButton.closest("form");
      var status = form.querySelector("[data-gps-status]");
      status.textContent = "Finding your location...";
      navigator.geolocation.getCurrentPosition(function (pos) {
        form.elements.latitude.value = pos.coords.latitude.toFixed(6);
        form.elements.longitude.value = pos.coords.longitude.toFixed(6);
        form.querySelector("[data-from-gps]").value = "1";
        status.textContent = "Location added (accuracy about " + Math.round(pos.coords.accuracy) + " m).";
      }, function () {
        status.textContent = "Could not get your location. You can type it instead.";
      });
    });
    // Typing over the coordinates means they are no longer from the GPS.
    ["latitude", "longitude"].forEach(function (name) {
      var field = document.querySelector("[data-campsite-form]").elements[name];
      field.addEventListener("input", function () {
        document.querySelector("[data-from-gps]").value = "0";
      });
    });
  }
})();
