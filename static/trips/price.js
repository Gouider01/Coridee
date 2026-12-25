/* Module 3 · Sprint 3 · story 3.7 · fair price beside the price field of the trip form.
 *
 * Asks /trips/suggest-price/ each time the route, the date or the seats change. The driver uses
 * the suggestion with one click, or keeps their own price: nothing is ever filled in alone.
 */
(function () {
  "use strict";

  var box = document.getElementById("price-advice");
  var price = document.getElementById("id_price_per_seat");
  if (!box || !price || price.disabled || !window.fetch) { return; }

  var form = price.form, timer = null, last = null, turn = 0, advice = null;
  var text = box.querySelector("[data-advice-text]");
  var use = box.querySelector("[data-advice-use]");
  var reasons = box.querySelector("[data-advice-reasons]");
  var verdict = box.querySelector("[data-advice-verdict]");

  function value(id) { var field = document.getElementById(id); return field ? field.value.trim() : ""; }

  function money(amount) { return (amount % 1 ? amount.toFixed(2) : String(amount)) + " TND"; }

  function question() {
    var from = value("id_departure_city"), to = value("id_arrival_city");
    if (!from || !to) { return ""; }
    var ask = new URLSearchParams({ from: from, to: to, when: value("id_departure_datetime"), seats: value("id_seats") });
    form.querySelectorAll('input[name^="stops-"][name$="-city"]').forEach(function (stop) {
      var remove = form.querySelector('input[name="' + stop.name.replace(/-city$/, "-DELETE") + '"]');
      if (stop.value.trim() && !(remove && remove.checked)) { ask.append("stop", stop.value.trim()); }
    });
    return ask.toString();
  }

  function judge() {
    var typed = parseFloat(price.value);
    verdict.textContent = "";
    box.classList.remove("price-advice--high");
    if (!advice || isNaN(typed)) { return; }
    if (typed > advice.high) {
      verdict.textContent = "Your price is above the usual range: passengers may choose another trip.";
      box.classList.add("price-advice--high");
    } else if (typed < advice.low) {
      verdict.textContent = "Your price is below the usual range: check that it covers your fuel.";
    } else {
      verdict.textContent = "Your price is in the usual range.";
    }
  }

  function show(answer) {
    advice = answer.price ? answer : null;
    box.hidden = !advice && !answer.message;
    use.hidden = reasons.hidden = !advice;
    reasons.textContent = "";
    if (advice) {
      text.textContent = "Fair price: " + money(advice.price) + " per seat (usually " + money(advice.low) + " to " + money(advice.high) + ").";
      use.textContent = "Use " + money(advice.price);
      advice.reasons.forEach(function (reason) {
        var item = document.createElement("li");
        item.textContent = reason;
        reasons.appendChild(item);
      });
    } else {
      text.textContent = answer.message || "";
    }
    judge();
  }

  function refresh() {
    var ask = question();
    if (ask === last) { return; }
    last = ask;
    var mine = ++turn;
    if (!ask) { show({}); return; }
    fetch(box.dataset.url + "?" + ask, { credentials: "same-origin" })
      .then(function (answer) { return answer.ok ? answer.json() : {}; })
      .then(function (answer) { if (mine === turn) { show(answer); } })
      .catch(function () { if (mine === turn) { show({}); } });
  }

  use.addEventListener("click", function () {
    price.value = advice.price;
    price.dispatchEvent(new Event("input", { bubbles: true }));
    price.focus();
  });
  form.addEventListener("input", function (event) {
    if (event.target === price) { judge(); return; }
    clearTimeout(timer);
    timer = setTimeout(refresh, 450);
  });
  form.addEventListener("change", function () { clearTimeout(timer); timer = setTimeout(refresh, 450); });
  refresh();
})();
