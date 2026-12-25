/* Module 2 · Sprint 3 · story 2.6 · fill the vehicle form from the documents.
 *
 * When a document is chosen, it is sent to /vehicles/read-document/ and the values found go into
 * the fields that are still empty. What the driver typed is never replaced. If the reading fails,
 * the form works as before.
 */
(function () {
  "use strict";

  var form = document.querySelector("form[data-read-url]");
  if (!form || !window.fetch || !window.FormData) { return; }

  var MAX_BYTES = 5 * 1024 * 1024;
  var LABELS = {
    number: "number", expiry_date: "expiry date", plate_number: "license plate",
    brand: "brand", model: "model", year: "year", seats: "seats"
  };
  var token = form.querySelector("[name=csrfmiddlewaretoken]").value;
  var intro = form.querySelector("[data-ocr-intro]");
  if (intro) { intro.hidden = false; }

  function join(words) {
    return words.length < 2 ? words.join("") : words.slice(0, -1).join(", ") + " and " + words[words.length - 1];
  }

  ["license", "registration", "insurance"].forEach(function (kind) {
    var input = form.querySelector("#id_" + kind + "_file");
    if (!input) { return; }
    var note = document.createElement("p");
    note.className = "ocr-note muted";
    note.setAttribute("role", "status");
    input.insertAdjacentElement("afterend", note);
    var turn = 0;

    function say(state, text) {
      note.dataset.state = state;
      note.classList.toggle("muted", state === "busy" || state === "idle");
      note.textContent = text;
    }

    function target(name) {
      var own = name === "number" || name === "expiry_date";
      return form.querySelector("#id_" + (own ? kind + "_" : "") + name);
    }

    function fill(found) {
      var filled = [], different = [];
      Object.keys(found).forEach(function (name) {
        var field = target(name), value = String(found[name]);
        if (!field) { return; }
        var from = field.dataset.readFrom;             // set only while our value is untouched
        var preset = form.hasAttribute("data-new") && field.value === field.defaultValue;   // "3 seats" by default
        if (field.value.trim() && !from && !preset) {
          if (field.value.trim().toLowerCase() !== value.toLowerCase()) {
            different.push(LABELS[name] + " “" + value + "”");
          }
          return;
        }
        if (from && from !== kind) { return; }         // another document already gave this value
        field.value = value;
        field.dataset.readFrom = kind;
        field.classList.add("ocr-filled");
        field.addEventListener("input", function () {
          delete field.dataset.readFrom;
          field.classList.remove("ocr-filled");
        }, { once: true });
        filled.push(LABELS[name]);
      });
      return { filled: filled, different: different };
    }

    function forget() {                                // the file was replaced: drop its values
      form.querySelectorAll('[data-read-from="' + kind + '"]').forEach(function (field) {
        field.value = form.hasAttribute("data-new") ? field.defaultValue : "";
        delete field.dataset.readFrom;
        field.classList.remove("ocr-filled");
      });
    }

    input.addEventListener("change", function () {
      var file = input.files[0], mine = ++turn;
      forget();
      if (!file) { say("idle", ""); return; }
      if (file.size > MAX_BYTES) { say("warn", "This file is over 5 MB. Choose a smaller one."); return; }
      say("busy", "Reading your document…");
      var data = new FormData();
      data.append("kind", kind.toUpperCase());
      data.append("file", file);
      fetch(form.dataset.readUrl, {
        method: "POST", body: data, credentials: "same-origin", headers: { "X-CSRFToken": token }
      }).then(function (answer) { return answer.json(); }).then(function (answer) {
        if (mine !== turn) { return; }                 // another file was chosen meanwhile
        if (answer.error) { say("warn", answer.error); return; }
        if (answer.looks_like) {
          say("warn", "This looks like " + answer.looks_like + ". Check that you chose the right file.");
          return;
        }
        var result = fill(answer.fields), text = [];
        if (result.filled.length) { text.push("Read from your document: " + join(result.filled) + ". Please check."); }
        if (result.different.length) { text.push("The document shows " + join(result.different) + ", not what you typed."); }
        if (text.length) { say(result.different.length ? "warn" : "done", text.join(" ")); }
        else if (Object.keys(answer.fields).length) { say("done", "The document matches what you typed."); }
        else { say("idle", "Nothing could be read. Fill in the fields yourself, or try a sharper photo."); }
      }).catch(function () {
        if (mine === turn) { say("idle", "The document could not be read. Fill in the fields yourself."); }
      });
    });
  });
})();
