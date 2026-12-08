/* Module 3 · Sprint 2 · story 3.6 · route map.
 *
 * Leaflet + OpenStreetMap tiles (free, no API key). The cities are joined by a
 * dashed straight line first; then the road route is asked to OSRM and, when it
 * answers, replaces the straight line and gives the distance and duration by road.
 *
 * Use: CoRideTripMap.draw(element, points, {routing: url, caption: element})
 *      points = [{name, kind: "start" | "stop" | "end", lat, lng}, ...] in route order
 * The trip page is drawn automatically from #trip-map and #trip-map-data.
 */
(function () {
  "use strict";

  var ROUTING_TIMEOUT_MS = 6000;
  var css = getComputedStyle(document.documentElement);
  function token(name, fallback) { return (css.getPropertyValue(name) || "").trim() || fallback; }
  var INK = token("--cobalt-700", "#1d3f8f");
  var LINE = token("--cobalt-600", "#2a52b8");
  var KIND_LABEL = { start: "Departure", stop: "Stop", end: "Arrival" };

  function straightKm(points) {
    var km = 0;
    for (var i = 1; i < points.length; i++) {
      var a = points[i - 1], b = points[i], rad = Math.PI / 180;
      var h = Math.pow(Math.sin((b.lat - a.lat) * rad / 2), 2) +
              Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.pow(Math.sin((b.lng - a.lng) * rad / 2), 2);
      km += 2 * 6371 * Math.asin(Math.sqrt(h));
    }
    return Math.round(km);
  }

  function duration(seconds) {
    var minutes = Math.round(seconds / 60), h = Math.floor(minutes / 60), m = minutes % 60;
    return h ? h + " h " + (m < 10 ? "0" : "") + m : m + " min";
  }

  function escape(text) {
    var div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  function setCaption(el, text) { if (el) { el.textContent = text; } }

  function setup(el) {
    if (el._coride) { return el._coride; }
    var map = L.map(el, { scrollWheelZoom: false, zoomSnap: 0.25 });   // finer zoom: long thin routes fill the box
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    }).addTo(map);
    el._coride = { map: map, layer: L.layerGroup().addTo(map), request: 0 };
    return el._coride;
  }

  function askRoad(state, points, options, request) {
    if (!options.routing || !window.fetch) { return; }
    var coords = points.map(function (p) { return p.lng + "," + p.lat; }).join(";");
    var controller = window.AbortController ? new AbortController() : null;
    var timer = controller && setTimeout(function () { controller.abort(); }, ROUTING_TIMEOUT_MS);

    fetch(options.routing + coords + "?overview=full&geometries=geojson",
          controller ? { signal: controller.signal } : {})
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (data) {
        if (request !== state.request || !data || data.code !== "Ok" || !data.routes.length) { return; }
        var route = data.routes[0];
        var line = route.geometry.coordinates.map(function (c) { return [c[1], c[0]]; });
        state.layer.removeLayer(state.straight);
        L.polyline(line, { color: LINE, weight: 5, opacity: 0.85 }).addTo(state.layer).bringToBack();
        setCaption(options.caption, "About " + Math.round(route.distance / 1000) + " km by road · " +
                   duration(route.duration) + " without traffic.");
      })
      .catch(function () { /* no answer: the straight line stays */ })
      .then(function () { if (timer) { clearTimeout(timer); } });
  }

  function draw(el, points, options) {
    options = options || {};
    if (!window.L) {
      el.classList.add("trip-map--off");
      el.textContent = "The map could not be loaded. Check your connection.";
      return;
    }
    var state = setup(el);
    state.request += 1;           // a newer drawing wins over an older road answer
    state.layer.clearLayers();
    if (points.length < 2) { return; }

    var latlngs = points.map(function (p) { return [p.lat, p.lng]; });
    state.straight = L.polyline(latlngs, { color: LINE, weight: 3, dashArray: "6 8" }).addTo(state.layer);
    points.forEach(function (p) {
      var stop = p.kind === "stop";
      L.circleMarker([p.lat, p.lng], {
        radius: stop ? 6 : 8, color: INK, weight: 3, fillColor: stop ? "#fff" : INK, fillOpacity: 1
      }).bindTooltip(escape(p.name), {
        permanent: true, direction: "top", offset: [0, -8], className: "trip-map__label"
      }).bindPopup("<strong>" + escape(p.name) + "</strong><br>" + KIND_LABEL[p.kind])
        .addTo(state.layer);
    });
    state.map.invalidateSize();   // the box may have just been shown
    state.map.fitBounds(L.latLngBounds(latlngs), { paddingTopLeft: [40, 56], paddingBottomRight: [40, 32], maxZoom: 12 });
    setCaption(options.caption, "About " + straightKm(points) + " km as the crow flies.");
    askRoad(state, points, options, state.request);
  }

  window.CoRideTripMap = { draw: draw };

  function start() {
    var el = document.getElementById("trip-map"), data = document.getElementById("trip-map-data");
    if (el && data) {
      draw(el, JSON.parse(data.textContent),
           { routing: el.dataset.routing, caption: document.getElementById("trip-map-caption") });
    }
  }
  if (document.readyState === "loading") { document.addEventListener("DOMContentLoaded", start); }
  else { start(); }
})();
