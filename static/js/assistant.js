/* AI chat: replies, ready-made questions, and Google / YouTube suggestion cards with Apply and Open. */
(function () {
  "use strict";
  const { $, post, toast, renderTokens } = window.DL;
  const chat = $("#chat"), form = $("#ask-form"), input = $("#ask-input"), btn = $("#ask-btn");
  if (!form) return;
  const history = [];
  const csrf = () => ($('meta[name="csrf-token"]') || {}).content || "";

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function svg(name) {
    const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.setAttribute("class", "ic");
    const u = document.createElementNS("http://www.w3.org/2000/svg", "use"); u.setAttribute("href", "/static/img/icons.svg#" + name);
    s.appendChild(u); return s;
  }
  function scrollDown() { chat.scrollTop = chat.scrollHeight; }

  // Reply text: plain lines, with "- " lines turned into a list.
  function replyNode(text) {
    const box = el("div", "reply");
    let list = null;
    (text || "").split("\n").forEach((line) => {
      if (/^\s*[-•]\s+/.test(line)) {
        if (!list) { list = el("ul"); box.appendChild(list); }
        list.appendChild(el("li", "", line.replace(/^\s*[-•]\s+/, "")));
      } else if (line.trim()) { list = null; box.appendChild(el("p", "", line)); }
    });
    return box;
  }

  // Live search goes through POST /go so the server applies the Live Gate and logs it.
  function goForm(query, engine, label, enabled, title, cls) {
    const f = el("form", "go-form"); f.method = "post"; f.action = "/go"; f.target = "_blank";
    Object.entries({ csrf_token: csrf(), dork: query, engine, source: "assistant", category: "Custom" })
      .forEach(([k, v]) => { const i = el("input"); i.type = "hidden"; i.name = k; i.value = v; f.appendChild(i); });
    const b = el("button", "btn btn-sm " + (cls || "")); b.type = "submit"; b.disabled = !enabled; b.title = title || "";
    b.append(svg(enabled ? "external" : "alert"), document.createTextNode(" " + label));
    f.appendChild(b);
    f.addEventListener("submit", () => toast("Opened in a new tab.", "info"));
    return f;
  }

  function applyLink(s) {
    const p = new URLSearchParams();          // the exact dork travels; the Studio turns it back into fields
    p.set("dork", s.query || ""); p.set("category", s.category || "Custom"); p.set("title", s.title || "");
    const a = el("a", "btn btn-sm btn-primary"); a.href = "/studio/?" + p.toString();
    a.append(svg("check"), document.createTextNode(" Apply to Studio"));
    return a;
  }

  function readsRow(reads) {                 // "I read this as: Topic · x  Format · PDF  Date · 2023 onward"
    const row = el("div", "reads");
    row.appendChild(el("span", "reads-lead", "Read as"));
    reads.forEach((r) => { const c = el("span", "read"); c.append(el("b", "", r.label), document.createTextNode(" " + r.value)); row.appendChild(c); });
    return row;
  }
  function engineLine(r) {
    if (!r.engine_detail) return el("div", "faint small engine-line", "Engine: " + r.engine);
    const d = el("details", "faint small engine-line");
    d.append(el("summary", "", "Engine: " + r.engine), el("div", "", r.engine_detail));
    return d;
  }

  async function googleCard(s) {
    const card = el("div", "sugg-item sugg-google");
    const head = el("div", "sugg-head");
    head.append(el("span", "eng-badge g", "Google"), el("b", "", s.title));
    const pill = el("span", "gate gate-" + s.gate.level); pill.title = s.gate.detail || "";
    pill.append(svg(s.gate.ok ? "shield" : "alert"), document.createTextNode(s.gate.title));
    head.appendChild(pill);
    const q = el("div", "q");
    try { renderTokens(q, (await post("/studio/api/explain", { query: s.query })).tokens); } catch (_) { q.textContent = s.query; }
    const actions = el("div", "sugg-actions");
    const copy = el("button", "btn btn-sm btn-ghost"); copy.type = "button";
    copy.dataset.copy = s.query; copy.dataset.record = "assistant"; copy.append(svg("copy"), document.createTextNode(" Copy"));
    const pin = el("button", "btn btn-sm btn-ghost"); pin.type = "button";
    Object.assign(pin.dataset, { pinDork: s.query, pinLabel: s.title, pinCategory: s.category || "Custom", pinSource: "assistant" });
    pin.append(svg("star"), document.createTextNode(" Pin"));
    actions.append(applyLink(s), goForm(s.query, "google", "Open in Google", s.gate.ok, s.gate.ok ? "" : s.gate.title), copy, pin);
    card.append(head);
    if (s.reads && s.reads.length) card.appendChild(readsRow(s.reads));
    card.append(q, actions);
    if (!s.gate.ok) card.appendChild(el("div", "small muted", s.gate.detail));
    return card;
  }

  function youtubeCard(s) {
    const card = el("div", "sugg-item sugg-youtube");
    const head = el("div", "sugg-head");
    head.append(el("span", "eng-badge y", "YouTube"), el("b", "", s.title));
    const actions = el("div", "sugg-actions");
    actions.appendChild(goForm(s.query, "youtube", "Open in YouTube", true, "", "btn-yt"));
    card.append(head, el("div", "q yt-q", s.query), actions);
    return card;
  }

  async function addAnswer(r) {
    const wrap = el("div", "msg bot");
    const b = el("div", "bubble");
    b.appendChild(replyNode(r.reply));
    if (r.suggestions && r.suggestions.length) {
      const list = el("div", "sugg");
      for (const s of r.suggestions) list.appendChild(s.engine === "youtube" ? youtubeCard(s) : await googleCard(s));
      b.appendChild(list);
    }
    b.appendChild(engineLine(r));
    wrap.appendChild(b);
    chat.appendChild(wrap);
    scrollDown();
  }

  async function send(text) {
    text = (text || "").trim();
    if (!text) { input.focus(); return; }
    const me = el("div", "msg me"); me.appendChild(el("div", "bubble", text)); chat.appendChild(me);
    const wait = el("div", "msg bot"); wait.appendChild(el("div", "bubble typing", "Thinking")); chat.appendChild(wait);
    scrollDown();
    btn.disabled = true; input.value = "";
    try {
      const r = await post("/assistant/api/chat", { message: text, history: history.slice(-6) });
      wait.remove();
      history.push({ role: "user", text }, { role: "assistant", text: r.reply });
      await addAnswer(r);
    } catch (err) {
      wait.remove();
      const m = el("div", "msg bot"); m.appendChild(el("div", "bubble", "⚠ " + err.message)); chat.appendChild(m);
    } finally { btn.disabled = false; input.focus(); }
  }

  form.addEventListener("submit", (e) => { e.preventDefault(); send(input.value); });
  document.addEventListener("click", (e) => {
    const s = e.target.closest("[data-starter]");
    if (s) send(s.dataset.starter);
  });
  if (input.value.trim()) send(input.value);   // arriving from a Playbook's "Explain" button
})();
