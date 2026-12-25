/* Module 1 - Users · Sprint 3 · story 1.10: help chatbot. Texts are inserted as text, never as HTML. */
(function () {
    "use strict";
    const root = document.getElementById("help-bot");
    if (!root) return;
    const [toggle, panel, close, log, form, input] = ["toggle", "panel", "close", "log", "form", "input"]
        .map((name) => document.getElementById("hb-" + name));
    const first = JSON.parse(document.getElementById("hb-first").textContent);
    let busy = false;

    function add(tag, className, text, parent) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text) node.textContent = text;
        (parent || log).append(node);
        log.scrollTop = log.scrollHeight;
        return node;
    }

    function offer(questions) {
        if (!questions.length) return;
        const box = add("div", "hb-options");
        questions.forEach((question) => {
            const button = add("button", "", question, box);
            button.type = "button";
            button.addEventListener("click", () => { ask(question); input.focus(); });
        });
    }

    async function ask(question) {
        if (busy) return;
        busy = true;
        add("div", "hb-msg hb-msg--me", question);
        const waiting = add("div", "hb-msg", "Looking for the answer…");
        try {
            const body = new FormData(form);
            body.set("question", question);
            const response = await fetch(root.dataset.askUrl, { method: "POST", body, headers: { Accept: "application/json" } });
            if (!response.ok) throw new Error(response.status);
            const data = await response.json();
            waiting.textContent = data.answer;
            if (data.link) {
                add("br", "", "", waiting);
                add("a", "", data.link.text, waiting).href = data.link.url;
            }
            offer(data.suggestions);
        } catch (error) {
            waiting.textContent = "The help service did not answer. Reload the page and try again.";
        }
        busy = false;
        waiting.scrollIntoView({ block: "nearest" });
    }

    function open(show) {
        panel.hidden = !show;
        toggle.setAttribute("aria-expanded", String(show));
        if (!show) { toggle.focus(); return; }
        if (!log.childElementCount) {
            add("div", "hb-msg", "Hello! Ask me how CoRide works, or choose a question:");
            offer(first);
            const body = new FormData(form);
            body.set("open", "1");
            fetch(root.dataset.askUrl, { method: "POST", body }).catch(() => {});   // prepares the first answer
        }
        input.focus();
    }

    toggle.addEventListener("click", () => open(panel.hidden));
    close.addEventListener("click", () => open(false));
    root.addEventListener("keydown", (event) => { if (event.key === "Escape" && !panel.hidden) open(false); });
    form.addEventListener("submit", (event) => {
        event.preventDefault();
        const question = input.value.trim();
        if (!question || busy) return;
        input.value = "";
        ask(question);
    });
    root.hidden = false;
})();
