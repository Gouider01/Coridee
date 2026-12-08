/* Module 3 · Sprint 2 · story 3.6 · live route map while publishing or editing a trip.
 *
 * Reads the From, stops and To inputs, places the cities found in our list
 * (#trip-city-lookup, sent by the server) and redraws the map with
 * CoRideTripMap.draw (map.js) a moment after the driver stops typing.
 */
(function () {
  "use strict";

  var DELAY_MS = 450;
  var box = document.getElementById("trip-map-preview");
  var data = document.getElementById("trip-city-lookup");
  if (!box || !data || !window.CoRideTripMap) { return; }

  var lookup = JSON.parse(data.textContent);
  var hint = document.getElementById("trip-map-hint");
  var caption = document.getElementById("trip-map-caption");
  var form = box.closest("form");
  var timer = null, last = "";

  // Same rule as trips/cities.py `_key`: no accents, no case, single spaces, - and ' ignored.
  function key(name) {
    return (name || "").normalize("NFKD").replace(/[̀-ͯ]/g, "")
      .replace(/-/g, " ").replace(/['’]/g, "").split(/\s+/).filter(Boolean).join(" ").toLowerCase();
  }

  function stopInputs() {
    return Array.prototype.filter.call(
      form.querySelectorAll('input[name^="stops-"][name$="-city"]'),
      function (input) {
        var remove = form.querySelector('input[name="' + input.name.replace(/-city$/, "-DELETE") + '"]');
        return !(remove && remove.checked);
      });
  }

  function points() {
    var inputs = [form.querySelector("#id_departure_city")].concat(stopInputs(),
                 [form.querySelector("#id_arrival_city")]);
    var typed = inputs.filter(function (input) { return input && input.value.trim(); });
    return typed.map(function (input, i) {
      var city = lookup[key(input.value)];
      if (!city) { return null; }
      var kind = input.id === "id_departure_city" ? "start"
               : input.id === "id_arrival_city" ? "end" : "stop";
      return { name: city.name, kind: kind, lat: city.lat, lng: city.lng, at: i };
    }).filter(Boolean);
  }

  function refresh() {
    var route = points();
    var signature = JSON.stringify(route);
    if (signature === last) { return; }
    last = signature;
    if (route.length < 2) {
      box.hidden = true;
      if (hint) { hint.hidden = false; }
      caption.textContent = "";
      return;
    }
    box.hidden = false;
    if (hint) { hint.hidden = true; }
    window.CoRideTripMap.draw(box, route, { routing: box.dataset.routing, caption: caption });
  }

  function later() {
    clearTimeout(timer);
    timer = setTimeout(refresh, DELAY_MS);
  }

  form.addEventListener("input", later);
  form.addEventListener("change", later);
  refresh();   // edit page, or a form sent back with errors: draw what is already there
})();
