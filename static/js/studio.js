/* Query Studio v3: chip fields, Builder and Write-it-yourself modes, the Query Lens, the workflow rail,
   review (syntax, explanation, Live Gate), the dork-or-normal comparison, run, copy, pin, in-app results
   and the AI Quick Query drawer. */
(function () {
  "use strict";
  const { $, $$, post, toast, copyText, renderTokens } = window.DL;
  const form = $("#builder-form");
  if (!form) return;

  const CHIP_FIELDS = ["site", "exclude_site", "filetype", "exclude_filetype", "intitle", "inurl", "intext", "exact_phrase"];
  const TEXT_FIELDS = ["all_words", "any_words", "exclude_words", "numrange", "after", "before"];
  const DRAFT_KEY = "dorklab.studio.v3";
  const out = $("#q-out"), raw = $("#raw-input"), warnBox = $("#warnings"), explainBox = $("#explain");
  const opCount = $("#op-count"), target = $("#f-target"), category = $("#f-category");
  const goForm = $("#go-form"), goButtons = $$("button[name=engine]", goForm);
  const btnCopy = $("#btn-copy"), btnSave = $("#btn-save"), btnResults = $("#btn-results"), saveForm = $("#save-form");
  const gatePill = $("#gate-pill"), gateDetail = $("#gate-detail");
  let mode = "builder", current = { query: "", gate: null, tokens: [], issues: [] }, seq = 0, timer = null;
  let chose = false;

  // ---------- small DOM helpers ----------
  function svgIcon(name) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "ic");
    const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", "/static/img/icons.svg#" + name);
    svg.appendChild(use);
    return svg;
  }
  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function warnRow(text, ok) {
    const d = el("div", "warn" + (ok ? " okay" : ""));
    d.append(svgIcon(ok ? "check" : "alert"), el("span", "", text));
    return d;
  }
  function paintGate(pill, detail, g) {
    pill.className = "gate gate-" + g.level;
    pill.textContent = "";
    pill.append(svgIcon(g.ok ? "shield" : "alert"), document.createTextNode(g.title));
    if (detail) detail.textContent = g.detail || "";
  }

  // ---------- chip inputs ----------
  const chips = {};
  $$("[data-chips]", form).forEach((box) => {
    const name = box.dataset.chips, input = $("input", box);
    chips[name] = { box, input, values: [] };
    box.addEventListener("click", (e) => { if (e.target === box) input.focus(); });
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === ",") {
        e.preventDefault();
        if (input.value.trim()) { addChip(name, input.value); input.value = ""; changed(); }
      } else if (e.key === "Backspace" && !input.value && chips[name].values.length) {
        chips[name].values.pop(); drawChips(name); changed();
      }
    });
    input.addEventListener("blur", () => { if (input.value.trim()) { addChip(name, input.value); input.value = ""; changed(); } });
    input.addEventListener("paste", () => setTimeout(() => {
      if (input.value.includes(",")) { input.value.split(",").forEach((v) => addChip(name, v)); input.value = ""; changed(); }
    }, 0));
  });
  function addChip(name, value) {
    const c = chips[name];
    value = String(value || "").trim().replace(/^"+|"+$/g, "");
    if (!value || c.values.includes(value) || c.values.length >= 10) return;
    c.values.push(value);
    drawChips(name);
  }
  function setChips(name, list) {
    chips[name].values = [];
    (list || []).forEach((v) => addChip(name, v));
    drawChips(name);
  }
  function drawChips(name) {
    const c = chips[name];
    if (c.hint === undefined) c.hint = c.input.placeholder;
    c.input.placeholder = c.values.length ? "" : c.hint;          // no example text once a real value is in the box
    $$(".vchip", c.box).forEach((x) => x.remove());
    c.values.forEach((v, i) => {
      const chip = el("span", "vchip", v);
      const x = el("button", "", "×");
      x.type = "button"; x.setAttribute("aria-label", "Remove " + v);
      x.addEventListener("click", () => { c.values.splice(i, 1); drawChips(name); changed(); });
      chip.appendChild(x);
      c.box.insertBefore(chip, c.input);
    });
  }
  function splitList(v) {
    if (Array.isArray(v)) return v;
    return String(v || "").split(",").map((s) => s.trim()).filter(Boolean);
  }

  // any / all toggles for intitle, inurl, intext
  $$("[data-seg]", form).forEach((seg) => seg.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    $$("button", seg).forEach((x) => x.classList.toggle("on", x === b));
    changed();
  }));
  function setSeg(name, val) {
    const seg = $('[data-seg="' + name + '"]', form);
    if (seg) $$("button", seg).forEach((x) => x.classList.toggle("on", x.dataset.val === (val || "all")));
  }

  function fields() {
    const data = {};
    CHIP_FIELDS.forEach((k) => { data[k] = chips[k].values.slice(); });
    TEXT_FIELDS.forEach((k) => { data[k] = (form.elements[k].value || "").trim(); });
    $$("[data-seg]", form).forEach((seg) => { data[seg.dataset.seg] = ($("button.on", seg) || {}).dataset.val || "all"; });
    return data;
  }
  function clearFields() {
    CHIP_FIELDS.forEach((k) => setChips(k, []));
    TEXT_FIELDS.forEach((k) => { form.elements[k].value = ""; });
    $$("[data-seg]", form).forEach((seg) => setSeg(seg.dataset.seg, "all"));
  }
  function fillFields(f) {
    clearFields();
    CHIP_FIELDS.forEach((k) => setChips(k, splitList(f[k])));
    TEXT_FIELDS.forEach((k) => { if (f[k]) form.elements[k].value = f[k]; });
    ["intitle_mode", "inurl_mode", "intext_mode"].forEach((k) => setSeg(k, f[k]));
    const more = $("#more-fields");                // open "More options" when something inside it is filled
    if (more && (["exclude_site", "exclude_filetype", "inurl", "intext"].some((k) => chips[k].values.length) ||
                 ["all_words", "any_words", "exclude_words", "numrange"].some((k) => form.elements[k].value))) more.open = true;
  }

  // ---------- modes ----------
  function setMode(next) {
    mode = next;
    $$("[data-mode]").forEach((t) => { const on = t.dataset.mode === mode; t.classList.toggle("on", on); t.setAttribute("aria-selected", String(on)); });
    raw.hidden = mode !== "raw";
    out.hidden = mode === "raw";
    $("#raw-note").hidden = mode !== "raw";
    form.classList.toggle("paused", mode === "raw");
  }
  $$("[data-mode]").forEach((t) => t.addEventListener("click", async () => {
    const want = t.dataset.mode;
    if (want === mode) return;
    if (want === "raw") {
      raw.value = current.query || raw.value;
      setMode("raw"); raw.focus(); update();
    } else {
      await loadRawIntoFields();
    }
  }));
  async function loadRawIntoFields() {
    const q = raw.value.trim();
    if (!q) { setMode("builder"); update(); return; }
    try {
      const r = await post("/studio/api/parse", { query: q });
      if (!r.exact) {
        toast("Some parts of this dork do not fit the fields (for example an excluded phrase). Keep editing it here.", "info");
        return;
      }
      fillFields(r.fields); setMode("builder"); update();
      toast("Your dork is now in the fields.", "success");
    } catch (err) { toast(err.message, "error"); }
  }
  $("#btn-load").addEventListener("click", loadRawIntoFields);

  // ---------- preview ----------
  function changed() {
    if (mode === "raw") setMode("builder");     // typing in the fields means the builder is in charge again
    schedule();
  }
  // The moment the query changes, the old verdict is no longer true: say so and lock the run buttons until the
  // server answers, then badge, explanation and buttons update together in render().
  function checking() {
    goButtons.forEach((b) => { b.disabled = true; });
    $("#dock-go").disabled = true;
    if (btnResults) btnResults.disabled = true;
    gatePill.className = "gate gate-empty"; gatePill.textContent = "";
    gatePill.append(svgIcon("shield"), document.createTextNode("Checking permission\u2026"));
    gateDetail.textContent = "";
    step("run", "", "Checking\u2026");
  }
  function schedule() { checking(); clearTimeout(timer); timer = setTimeout(update, 160); }

  async function update() {
    const mine = ++seq;
    saveDraft();
    try {
      let r;
      if (mode === "raw") {
        const q = raw.value.trim();
        const e = await post("/studio/api/explain", { query: q });
        r = { query: q, tokens: e.tokens, issues: e.issues, gate: e.gate, plain: e.plain, operators: e.operators || [] };
      } else {
        const p = await post("/studio/api/preview", fields());
        r = { query: p.query, tokens: p.explanation || [], issues: p.warnings || [], gate: p.gate, plain: p.plain, operators: p.operators || [] };
      }
      if (mine === seq) render(r);
    } catch (err) {
      if (mine === seq) toast("Preview failed: " + err.message, "error");
    }
  }

  function render(r) {
    current = r;
    const has = !!r.query, ok = has && r.gate && r.gate.ok;
    btnCopy.disabled = !has; btnSave.disabled = !has;
    if (btnResults) btnResults.disabled = !ok;
    goButtons.forEach((b) => { b.disabled = !ok; });
    $("#dock-go").disabled = !ok;
    $("#go-dork").value = r.query || "";
    $("#go-category").value = category.value;

    if (!has) {
      out.innerHTML = '<span class="empty">Pick a starter in step 1, or fill any field in step 2. The dork appears here, colour-coded.</span>';
      explainBox.innerHTML = '<p class="muted small" style="margin:0">Each part of your dork is explained here.</p>';
      opCount.textContent = "updates as you type";
      gatePill.className = "gate gate-empty"; gatePill.textContent = ""; gatePill.append(svgIcon("shield"), document.createTextNode("Live Gate waiting"));
      gateDetail.textContent = "Every live search is checked against your permission before it opens.";
    } else {
      renderTokens(out, r.tokens);
      explainBox.textContent = "";
      r.tokens.forEach((t) => {
        if (t.kind === "group" || t.kind === "or") return;
        const row = el("div", "explain-item");
        const c = el("code", "tok tok-" + t.kind, t.text);
        row.append(c, el("span", "", t.note));
        explainBox.appendChild(row);
      });
      const ops = r.tokens.filter((t) => t.kind === "operator" || t.kind === "exclude-op").length;
      const words = r.query.split(/\s+/).length;
      opCount.textContent = ops + " operator" + (ops === 1 ? "" : "s") + ", " + words + " word" + (words === 1 ? "" : "s");
      paintGate(gatePill, gateDetail, r.gate);
    }
    warnBox.textContent = "";
    if (has) {
      if (r.issues.length) r.issues.forEach((w) => warnBox.appendChild(warnRow(w)));
      else warnBox.appendChild(warnRow("Syntax is clean: quotes, brackets, operators and dates all check out.", true));
    }
    renderCompare(r);
    renderRail(r);
    renderDock(r);
    runSample();
  }

  // ---------- dork or normal search ----------
  function renderCompare(r) {
    const plainBtn = $("#go-plain button");
    $("#plain-dork").value = r.plain || "";
    $("#plain-q").textContent = r.plain || (r.query ? "Nothing left once the operators are removed" : "Waiting for a query");
    plainBtn.disabled = !r.plain;
    const adds = $("#adds"); adds.textContent = "";
    const seen = new Set(), lines = [];
    const push = (key, code, text) => { if (seen.has(key)) return; seen.add(key); lines.push([code, text]); };
    let inGroup = false, groupHasOr = false;
    (r.tokens || []).forEach((t) => {
      const v = t.value || "";
      if (t.kind === "group") { inGroup = t.text === "("; return; }
      if (t.kind === "or") { groupHasOr = true; return; }
      if (t.kind === "operator") {
        const op = t.operator;
        if (op === "site") push("site:" + v, "site:" + v, "keep every result on " + v);
        else if (op === "filetype" || op === "ext") push("ft:" + v, "filetype:" + v, "return only ." + v + " files, not pages about them");
        else if (op === "intitle" || op === "allintitle") push("t:" + v, t.text, "require “" + v + "” in the page title");
        else if (op === "inurl" || op === "allinurl") push("u:" + v, t.text, "require “" + v + "” in the web address");
        else if (op === "intext" || op === "allintext") push("x:" + v, t.text, "require “" + v + "” in the body text");
        else if (op === "after" || op === "before") push("d:" + op, t.text, "filter by publication date");
      } else if (t.kind === "exclude-op") push("xo:" + t.text, t.text, "drop every result that matches");
      else if (t.kind === "phrase") push("p:" + v, t.text, "match the exact words in this order");
      else if (t.kind === "exclude") push("xw", "-word", "remove pages that mention a word");
      else if (t.kind === "range") push("r", t.text, "match any number in the range");
    });
    if (groupHasOr) push("or", "OR", "accept any of several alternatives in one search");
    if (!lines.length) { adds.appendChild(el("li", "faint", r.query ? "This is close to a normal search. Add an operator to make it precise." : "Add an operator to see what it adds.")); return; }
    lines.slice(0, 7).forEach(([code, text]) => {
      const li = el("li");
      li.append(el("code", "", code), document.createTextNode(" " + text));
      adds.appendChild(li);
    });
  }

  // ---------- workflow rail ----------
  function step(id, state, text) {
    const a = $("#rail-" + id);
    a.classList.remove("done", "flag", "stop");
    if (state) a.classList.add(state);
    $("small", a).textContent = text;
  }
  function renderRail(r) {
    const cat = category.value;
    step("choose", chose || cat !== "Custom" ? "done" : (r.query ? "done" : ""),
         cat !== "Custom" ? cat : (mode === "raw" ? "Written by hand" : "Build my own"));
    const ops = (r.tokens || []).filter((t) => t.kind === "operator" || t.kind === "exclude-op").length;
    step("build", r.query ? "done" : "", r.query ? ops + " operator" + (ops === 1 ? "" : "s") : "No operators yet");
    if (!r.query) step("review", "", "Waiting for a query");
    else if (r.issues.length) step("review", "flag", r.issues.length + " thing" + (r.issues.length === 1 ? "" : "s") + " to check");
    else step("review", "done", "Syntax is clean");
    if (!r.query) step("run", "", "Not ready");
    else if (r.gate && r.gate.ok) step("run", "done", "Ready: " + r.gate.level);
    else step("run", "stop", "Locked by the Live Gate");
  }

  // ---------- test on sample documents: offline, so it works even when Google asks for a captcha ----------
  const sampleCard = $("#sample-card"), sampleBtn = $("#btn-sample"), sampleList = $("#sample-list"), sampleAll = $("#sample-all");
  let sampleSeq = 0, showAll = false;
  function sampleRow(r) {
    const row = el("div", "sample-row " + (r.match ? "is-match" : "is-out"));
    const pill = el("span", "res " + (r.match ? "res-match" : "res-out"), r.match ? "Match" : "Excluded");
    const doc = el("div", "doc");
    doc.append(el("b", "", r.title), el("span", "url", r.url));
    const meta = el("div", "meta-col");
    meta.append(el("span", "type", r.type_label), el("span", "", r.date_label));
    row.append(pill, doc, meta, el("div", "why", r.reason));
    return row;
  }
  async function runSample() {
    if (!sampleCard || sampleCard.hidden) return;
    const mine = ++sampleSeq;
    try {
      const r = await post("/studio/api/simulate", { query: current.query || "" });
      if (mine !== sampleSeq) return;
      $("#sample-summary").textContent = current.query
        ? r.matched + " of " + r.total + " files match" : r.total + " fictional files from Northfield College";
      $("#sample-supported").textContent = "Understood: " + r.supported.join("  ") + "." +
        (r.ignored.length ? "  Not tested here: " + r.ignored.join(", ") + "." : "");
      sampleList.textContent = "";
      if (!current.query) { sampleList.appendChild(el("p", "muted small", "Write a dork in the panel above to test it.")); sampleAll.hidden = true; return; }
      const near = r.rows.filter((x) => x.match || x.fails === 1);
      const rows = showAll ? r.rows : near.slice(0, Math.max(6, r.matched));
      rows.forEach((x) => sampleList.appendChild(sampleRow(x)));
      if (!r.matched) sampleList.prepend(el("p", "small muted", "No sample file matches every rule. The closest misses are below."));
      sampleAll.hidden = rows.length >= r.rows.length && !showAll;
      sampleAll.textContent = showAll ? "Show only matches and near misses" : "Show all " + r.total + " files";
      if (r.ignored.length) sampleList.appendChild(el("p", "small faint", "Not tested here: " + r.ignored.join(", ")));
    } catch (err) { toast("Sample test failed: " + err.message, "error"); }
  }
  if (sampleBtn) {
    sampleBtn.addEventListener("click", () => {
      sampleCard.hidden = !sampleCard.hidden;
      sampleBtn.setAttribute("aria-expanded", String(!sampleCard.hidden));
      sampleBtn.classList.toggle("on", !sampleCard.hidden);
      if (!sampleCard.hidden) { runSample(); sampleCard.scrollIntoView({ behavior: "smooth", block: "nearest" }); }
    });
    $("#sample-close").addEventListener("click", () => { sampleCard.hidden = true; sampleBtn.classList.remove("on"); sampleBtn.setAttribute("aria-expanded", "false"); });
    sampleAll.addEventListener("click", () => { showAll = !showAll; runSample(); });
  }

  // ---------- dock: the run button follows you down the page ----------
  const dock = $("#dock");
  let lensVisible = true;
  function syncDock() {                       // shown only when the lens is off screen AND there is a dork to run
    const show = !lensVisible && !!current.query;
    dock.classList.toggle("show", show);
    dock.setAttribute("aria-hidden", String(!show));
  }
  function renderDock(r) {
    const q = $("#dock-q");
    if (r.query) renderTokens(q, r.tokens); else q.textContent = "";
    syncDock();
  }
  if ("IntersectionObserver" in window) {
    new IntersectionObserver((entries) => {
      lensVisible = entries[0].isIntersecting;
      syncDock();
    }, { threshold: 0.05 }).observe($("#lens"));
  }
  $("#rail-run").addEventListener("click", (e) => {
    const g = $("button[value=google]", goForm);
    if (!g.disabled) { e.preventDefault(); g.focus(); g.classList.remove("flash-ring"); void g.offsetWidth; g.classList.add("flash-ring"); }
  });

  // ---------- inputs ----------
  form.addEventListener("input", (e) => { if (!e.target.closest("[data-chips]")) changed(); });
  form.addEventListener("submit", (e) => e.preventDefault());
  raw.addEventListener("input", schedule);
  $("#btn-reset").addEventListener("click", () => {
    clearFields(); raw.value = ""; setMode("builder"); setChips("site", [target.value]);
    saveForm.hidden = true; update();
  });
  target.addEventListener("change", () => { setChips("site", [target.value]); chose = true; changed(); });

  // ---------- step 1: categories and starters ----------
  function showCategory(cat) {
    $$(".cat-pill").forEach((p) => p.classList.toggle("on", p.dataset.cat === cat));
    category.value = cat;
    $("#custom-hint").hidden = cat !== "Custom";
    $$(".starter").forEach((s) => { s.hidden = cat === "Custom" ? !s.dataset.featured : s.dataset.cat !== cat; });
  }
  $$(".cat-pill").forEach((p) => p.addEventListener("click", () => {
    showCategory(p.dataset.cat);
    if (p.dataset.cat === "Custom") { chose = true; }
    renderRail(current); saveDraft();
  }));

  async function useDork(dork, cat, title) {
    if (cat) showCategory(cat);
    chose = true;
    let q = dork;
    if (target.value !== "example.com") q = q.replace(/site:(\*\.)?example\.com\b/g, (m, w) => "site:" + (w || "") + target.value);
    try {
      const r = await post("/studio/api/parse", { query: q });
      if (r.exact) { fillFields(r.fields); setMode("builder"); }
      else { raw.value = q; setMode("raw"); }
    } catch (_) { raw.value = q; setMode("raw"); }
    if (title) $("#save-title").value = title;
    await update();
    return q;
  }
  $$(".starter").forEach((s) => s.addEventListener("click", async () => {
    await useDork(s.dataset.dork, s.dataset.cat, s.dataset.title);
    toast("Starter loaded: " + s.dataset.title + ".", "success");
    $("#lens").scrollIntoView({ behavior: "smooth", block: "start" });
  }));

  // ---------- copy, pin, run ----------
  function engagementId() {
    const opt = target.selectedOptions[0];
    return (current.gate && current.gate.engagement_id) || (opt && opt.dataset.eng ? Number(opt.dataset.eng) : null);
  }
  function log(extra) {
    return post("/vault/api/log", Object.assign({ dork: current.query, source: "studio", category: category.value,
                                                  engagement_id: engagementId() }, extra));
  }
  btnCopy.addEventListener("click", async () => {
    if (!current.query) return;
    if (await copyText(current.query)) { toast("Dork copied and logged.", "success"); log({ action: "copy" }).catch(() => {}); }
    else toast("Could not copy. Select the dork and press Ctrl+C.", "error");
  });
  goForm.addEventListener("submit", () => {
    $("#go-category").value = category.value;
    if (current.gate && current.gate.ok) toast("Opened through the Live Gate and logged.", "info");
  });
  btnSave.addEventListener("click", () => {
    saveForm.hidden = !saveForm.hidden;
    if (!saveForm.hidden) {
      const t = $("#save-title");
      if (!t.value) t.value = (current.plain || "My dork").slice(0, 150);
      t.focus(); t.select();
    }
  });
  $("#save-cancel").addEventListener("click", () => { saveForm.hidden = true; });
  saveForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const label = $("#save-title").value.trim();
    if (!label) { toast("Give the dork a title.", "error"); return; }
    try {
      await log({ action: "save", label, notes: $("#save-notes").value.trim() });
      toast("Pinned to your Query Vault.", "success");
      saveForm.hidden = true; $("#save-notes").value = "";
    } catch (err) { toast(err.message, "error"); }
  });

  if (btnResults) btnResults.addEventListener("click", async () => {
    if (!current.query) return;
    btnResults.disabled = true;
    const card = $("#results-card"), box = $("#results");
    try {
      const r = await post("/studio/api/results", { query: current.query, category: category.value });
      card.hidden = false; box.textContent = "";
      $("#results-total").textContent = (r.total || "0") + " results";
      if (!r.items.length) box.appendChild(el("p", "muted small", "No results. Try fewer operators or the Any toggle."));
      r.items.forEach((it) => {
        const d = el("div", "result");
        const a = el("a", "", it.title); a.href = it.link; a.target = "_blank"; a.rel = "noopener noreferrer";
        d.append(a, el("div", "url", it.link), el("p", "", it.snippet));
        box.appendChild(d);
      });
      card.scrollIntoView({ behavior: "smooth", block: "start" });
      toast("Results loaded and logged.", "success");
    } catch (err) { toast(err.message, "error"); }
    finally { btnResults.disabled = !(current.gate && current.gate.ok); }
  });

  // ---------- draft ----------
  function saveDraft() {
    try { sessionStorage.setItem(DRAFT_KEY, JSON.stringify({ mode, raw: raw.value, fields: fields(), cat: category.value, target: target.value })); }
    catch (_) { /* storage unavailable */ }
  }
  function loadDraft() {
    try {
      const d = JSON.parse(sessionStorage.getItem(DRAFT_KEY) || "null");
      if (!d) return false;
      if ([...target.options].some((o) => o.value === d.target)) target.value = d.target;
      showCategory(d.cat || "Custom");
      fillFields(d.fields || {});
      raw.value = d.raw || "";
      setMode(d.mode === "raw" ? "raw" : "builder");
      return true;
    } catch (_) { return false; }
  }

  // ---------- AI Quick Query (Developer mode, closed drawer at the bottom) ----------
  const aiForm = $("#ai-form");
  if (aiForm) {
    const aiGoal = $("#ai-goal"), aiGo = $("#ai-go"), planBox = $("#ai-plan");
    function goBtn(query, engine, label) {
      const f = el("form", "go-form"); f.method = "post"; f.action = "/go"; f.target = "_blank";
      Object.entries({ csrf_token: ($('meta[name="csrf-token"]') || {}).content || "", dork: query, engine, source: "assistant",
                       category: "Custom" }).forEach(([k, v]) => {
        const i = document.createElement("input"); i.type = "hidden"; i.name = k; i.value = v; f.appendChild(i); });
      const b = el("button", "btn btn-sm btn-yt"); b.type = "submit";
      b.append(svgIcon("external"), document.createTextNode(" " + label)); f.appendChild(b);
      return f;
    }
    async function generate(goal) {
      goal = (goal || "").trim();
      if (!goal) { toast("Describe what you want to find.", "info"); aiGoal.focus(); return; }
      aiGo.disabled = true; $("span", aiGo).textContent = "Thinking";
      try {
        const r = await post("/assistant/api/chat", { message: goal, site: target.value });
        const googles = (r.suggestions || []).filter((s) => s.engine === "google");
        const yt = (r.suggestions || []).find((s) => s.engine === "youtube");
        $("#plan-reply").textContent = r.reply || "";
        const list = $("#plan-google"); list.textContent = "";
        for (const g of googles) {
          const item = el("div", "plan-item");
          const head = el("p", "plan-title");
          head.append(el("span", "eng-badge g", "Google"), document.createTextNode(" " + g.title));
          const box = el("div", "query-box"), txt = el("div", "query-text");
          renderTokens(txt, (await post("/studio/api/explain", { query: g.query })).tokens);
          box.appendChild(txt);
          const actions = el("div", "plan-actions");
          const apply = el("button", "btn btn-primary btn-sm"); apply.type = "button";
          apply.append(svgIcon("check"), document.createTextNode(" Apply to Studio"));
          apply.addEventListener("click", async () => {
            await useDork(g.query, g.category && g.category !== "Custom" ? g.category : null, g.title);
            landOnLens("Applied: " + g.title + ". Now open it in Google.");
          });
          const pill = el("span", "gate"); paintGate(pill, null, g.gate);
          actions.append(apply, pill);
          item.append(head);
          if (g.reads && g.reads.length) {                 // how the request was read, before anything is applied
            const row = el("div", "reads"); row.appendChild(el("span", "reads-lead", "Read as"));
            g.reads.forEach((x) => { const c = el("span", "read"); c.append(el("b", "", x.label), document.createTextNode(" " + x.value)); row.appendChild(c); });
            item.appendChild(row);
          }
          item.append(box);
          if (g.explanation) item.appendChild(el("p", "small muted", g.explanation));
          item.appendChild(actions);
          list.appendChild(item);
        }
        const ytBox = $("#plan-yt"); ytBox.textContent = "";
        if (yt) ytBox.append(el("span", "eng-badge y", "YouTube"), el("span", "small", yt.query), goBtn(yt.query, "youtube", "Open in YouTube"));
        const engBox = $("#plan-engine"); engBox.textContent = "";
        if (r.engine_detail) {
          const d = el("details", "engine-line"); d.append(el("summary", "", "Engine: " + r.engine), el("div", "", r.engine_detail));
          engBox.appendChild(d);
        } else engBox.textContent = "Engine: " + r.engine;
        planBox.hidden = false;
      } catch (err) { toast(err.message, "error"); }
      finally { aiGo.disabled = false; $("span", aiGo).textContent = "Generate"; }
    }
    aiForm.addEventListener("submit", (e) => { e.preventDefault(); generate(aiGoal.value); });
    $$("[data-ai-example]").forEach((b) => b.addEventListener("click", () => { aiGoal.value = b.dataset.aiExample; generate(aiGoal.value); }));
  }

  function landOnLens(msg) {
    toast(msg, "success");
    $("#lens").scrollIntoView({ behavior: "smooth", block: "start" });
    const g = $("button[value=google]", goForm);
    if (!g.disabled) { g.classList.remove("flash-ring"); void g.offsetWidth; g.classList.add("flash-ring"); }
  }

  // ---------- arriving with a query in the address ----------
  const params = new URLSearchParams(location.search);
  if (params.get("from") === "ai") {                         // AI chat "Apply": the fields come in the address
    const incoming = {};
    CHIP_FIELDS.concat(TEXT_FIELDS, ["intitle_mode", "inurl_mode", "intext_mode"]).forEach((k) => { incoming[k] = params.get(k) || ""; });
    history.replaceState(null, "", location.pathname);
    clearFields(); fillFields(incoming); setMode("builder"); chose = true;
    if (params.get("category")) showCategory([...$$(".cat-pill")].some((p) => p.dataset.cat === params.get("category")) ? params.get("category") : "Custom");
    if (params.get("title")) $("#save-title").value = params.get("title");
    update().then(() => landOnLens("Applied" + (params.get("title") ? ": " + params.get("title") : "") + ". Now open it in Google."));
    return;
  }
  if (params.get("dork")) {                                  // "Use in Studio" from Playbooks and the Academy
    const d = params.get("dork"), c = params.get("category"), t = params.get("title");
    history.replaceState(null, "", location.pathname);
    useDork(d, [...$$(".cat-pill")].some((p) => p.dataset.cat === c) ? c : null, t)
      .then(() => landOnLens(t ? "Applied: " + t + ". Now open it in Google." : "Loaded into the Studio. Review it, then run it."));
    return;
  }
  if (!loadDraft()) {                                         // a first visit leads with one editable example
    fillFields({ exact_phrase: "student handbook", filetype: "pdf", after: "2023-01-01" });
  }
  update();
})();
