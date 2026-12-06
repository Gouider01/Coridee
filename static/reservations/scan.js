/* Module 4 - Sprint 2 · 4.4: optional camera scan on the driver's scan page.
   Progressive enhancement: it only appears where the browser has the BarcodeDetector API
   (Chrome / Edge on Android). Everywhere else the driver uses the phone camera app
   (the QR opens the scan page directly) or types the 8-character code. */
(function () {
  var box = document.querySelector("[data-scan-camera]");
  if (!box || !("BarcodeDetector" in window) || !navigator.mediaDevices) return;
  var video = box.querySelector("video");
  var button = box.querySelector("[data-scan-start]");
  var message = box.querySelector("[data-scan-message]");
  var stream = null, timer = null;

  function stop() {
    if (timer) clearInterval(timer);
    if (stream) stream.getTracks().forEach(function (t) { t.stop(); });
    stream = timer = null;
    video.hidden = true;
    button.textContent = "Scan with the camera";
  }

  function open(value) {
    var match = /\/reservations\/scan\/([0-9A-Fa-f]{8})\/?/.exec(value) || /^([0-9A-Fa-f]{8})$/.exec(value.trim());
    if (!match) { message.textContent = "This QR code is not a CoRide ticket."; return; }
    stop();
    window.location.href = box.dataset.scanBase + match[1].toUpperCase() + "/";
  }

  button.addEventListener("click", function () {
    if (stream) { stop(); return; }
    var detector = new BarcodeDetector({ formats: ["qr_code"] });
    navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } }).then(function (s) {
      stream = s; video.srcObject = s; video.hidden = false; video.play();
      button.textContent = "Stop the camera"; message.textContent = "Point the camera at the passenger's QR code.";
      timer = setInterval(function () {
        detector.detect(video).then(function (codes) { if (codes.length) open(codes[0].rawValue); }).catch(function () {});
      }, 400);
    }).catch(function () { message.textContent = "The camera is not available: type the code instead."; });
  });
  box.classList.add("is-ready");
})();
