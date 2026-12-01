/* DorkLab shared behaviour: theme, toasts, copy, record, save, favourites, confirm dialog,
   command palette and mobile menu. No inline scripts are used (the CSP blocks them). */
(function () {
  "use strict";
  const $ = (s, root) => (root || document).querySelector(s);
  const $$ = (s, root) => Array.from((root || document).querySelectorAll(s));
  const csrf = () => ($('meta[name="csrf-token"]') || {}).content || "";

  // ---------- network ----------
  async function post(url, data) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf(), "X-Requested-With": "fetch" },
      body: JSON.stringify(data || {}),
      credentials: "same-origin",
    });
    let body = {};
    try { body = await res.json(); } catch (_) { /* non-JSON reply */ }
    if (!res.ok) throw new Error(body.error || body.message || ("Request failed (" + res.status + ")"));
    return body;
  }

  // ---------- toasts ----------
  function toast(msg, kind) {
    const box = $("#toasts");
    if (!box) return;
    const t = document.createElement("div");
    t.className = "toast toast-" + (kind || "info");
    t.textContent = msg;
    box.appendChild(t);
    autoHide(t);
  }
  function autoHide(t) {
    setTimeout(() => { t.classList.add("out"); setTimeout(() => t.remove(), 350); }, 4000);
  }
  $$("#toasts .toast").forEach(autoHide);

  // ---------- clipboard ----------
  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (_) {
      const ta = document.createElement("textarea");
      ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select();
      let ok = false;
      try { ok = document.execCommand("copy"); } catch (_) { ok = false; }
      ta.remove();
      return ok;
    }
  }

  // Log a copy in the activity log. Failures are silent: logging must never block the user.
  function record(dork, source, category, engagementId) {
    if (!dork) return Promise.resolve();
    return post("/vault/api/log", { dork, source, action: "copy", category: category || "Custom",
                                    engagement_id: engagementId || null }).catch(() => {});
  }

  async function pinQuery(label, dork, category, source, engagementId) {
    const r = await post("/vault/api/log", { dork, label, category: category || "Custom", source: source || "playbook",
                                             action: "save", engagement_id: engagementId || null });
    toast("Pinned to your Query Vault.", "success");
    return r;
  }

  // ---------- query highlighter (same rules as the server-side macro) ----------
  function renderTokens(el, tokens) {
    el.textContent = "";
    tokens.forEach((t, i) => {
      const span = document.createElement("span");
      span.className = "tok tok-" + t.kind;
      span.title = t.note || "";
      if (t.kind === "operator") {
        const idx = t.text.indexOf(":");
        const b = document.createElement("b");
        b.textContent = t.text.slice(0, idx + 1);
        span.appendChild(b);
        span.appendChild(document.createTextNode(t.text.slice(idx + 1)));
      } else {
        span.textContent = t.text;
      }
      el.appendChild(span);
      const next = tokens[i + 1];
      if (next && t.text !== "(" && next.text !== ")") el.appendChild(document.createTextNode(" "));
    });
  }

  // ---------- event delegation ----------
  document.addEventListener("click", async (e) => {
    const copyBtn = e.target.closest("[data-copy]");
    if (copyBtn) {
      e.preventDefault();
      const q = copyBtn.getAttribute("data-copy");
      if (await copyText(q)) {
        toast("Copied to clipboard.", "success");
        if (copyBtn.dataset.record) record(q, copyBtn.dataset.record, copyBtn.dataset.category, copyBtn.dataset.eng);
      } else {
        toast("Could not copy. Select the text and press Ctrl+C.", "error");
      }
      return;
    }
    const pinBtn = e.target.closest("[data-pin-dork]");
    if (pinBtn) {
      pinBtn.disabled = true;
      const d = pinBtn.dataset;
      try { await pinQuery(d.pinLabel, d.pinDork, d.pinCategory, d.pinSource, d.eng); }
      catch (err) { toast(err.message, "error"); }
      finally { pinBtn.disabled = false; }
      return;
    }
    const toggler = e.target.closest("[data-toggle]");
    if (toggler) {
      const target = $(toggler.dataset.toggle);
      if (target) { target.hidden = !target.hidden; if (!target.hidden) { const f = $("input,textarea", target); if (f) f.focus(); } }
      return;
    }
    if (e.target.closest("[data-toggle-theme]")) { switchTheme(); return; }
    if (e.target.closest("[data-open-sidebar]")) { document.body.classList.add("nav-open"); return; }
    if (e.target.closest("[data-close-sidebar]")) { document.body.classList.remove("nav-open"); return; }
    if (e.target.closest("[data-open-palette]")) { openPalette(); return; }
    if (e.target.matches("#palette")) { closePalette(); }
  });

  // ---------- theme ----------
  function switchTheme() {
    const root = document.documentElement;
    const next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
    root.setAttribute("data-theme", next);
    post("/account/theme", { theme: next }).catch(() => toast("Theme changed for this page only (could not save).", "error"));
  }

  // ---------- pin toggles and finding status (no page reload) ----------
  document.addEventListener("change", (e) => {
    if (e.target.matches("select.auto-submit") && e.target.form) e.target.form.submit();
    if (e.target.matches("input[name=account_type]")) {
      const box = $("#dev-code-box");
      if (box) { box.hidden = e.target.value !== "developer"; if (!box.hidden) $("input", box).focus(); }
    }
  });
  document.addEventListener("change", async (e) => {
    const sel = e.target.closest("select[data-status-url]");
    if (!sel) return;
    try {
      const r = await post(sel.dataset.statusUrl, { status: sel.value });
      sel.className = "status-select st-" + r.status.replace(" ", "-");
      toast("Status set to " + r.status + ".", "success");
    } catch (err) { toast(err.message, "error"); }
  });

  document.addEventListener("submit", async (e) => {
    const form = e.target;
    if (form.matches("[data-pin]")) {
      e.preventDefault();
      try {
        const r = await post(form.action, {});
        const btn = $(".star-btn", form);
        btn.classList.toggle("on", r.pinned);
        btn.setAttribute("aria-pressed", String(r.pinned));
        const card = form.closest(".saved-item");
        if (card) card.classList.toggle("fav", r.pinned);
        toast(r.pinned ? "Pinned to the vault." : "Unpinned.", "info");
      } catch (err) { toast(err.message, "error"); }
      return;
    }
    if (form.matches("[data-confirm]") && !form.dataset.confirmed) {
      e.preventDefault();
      askConfirm(form.dataset.confirm, () => { form.dataset.confirmed = "1"; form.submit(); });
    }
  });

  // ---------- confirm dialog ----------
  let onConfirm = null;
  function askConfirm(text, cb) {
    const m = $("#confirm-modal");
    if (!m) { if (window.confirm(text)) cb(); return; }
    $("#confirm-text").textContent = text;
    onConfirm = cb;
    m.hidden = false;
    $("[data-confirm-ok]", m).focus();
  }
  function closeConfirm() { const m = $("#confirm-modal"); if (m) m.hidden = true; onConfirm = null; }
  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-confirm-ok]")) { const cb = onConfirm; closeConfirm(); if (cb) cb(); }
    else if (e.target.closest("[data-confirm-cancel]") || e.target.matches("#confirm-modal")) closeConfirm();
  });

  // ---------- command palette ----------
  let sel = 0;
  function items() { return $$("#palette-list li").filter((li) => !li.hidden); }
  function highlight() { items().forEach((li, i) => li.classList.toggle("sel", i === sel)); }
  function openPalette() {
    const p = $("#palette");
    if (!p) return;
    p.hidden = false;
    const inp = $("#palette-input");
    inp.value = ""; filterPalette(); inp.focus();
  }
  function closePalette() { const p = $("#palette"); if (p) p.hidden = true; }
  function filterPalette() {
    const q = $("#palette-input").value.trim().toLowerCase();
    $$("#palette-list li").forEach((li) => { li.hidden = q && !li.textContent.toLowerCase().includes(q); });
    sel = 0; highlight();
  }
  const pin = $("#palette-input");
  if (pin) pin.addEventListener("input", filterPalette);

  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k" && $("#palette")) {
      e.preventDefault();
      $("#palette").hidden ? openPalette() : closePalette();
      return;
    }
    if (e.key === "Escape") { closePalette(); closeConfirm(); document.body.classList.remove("nav-open"); return; }
    const p = $("#palette");
    if (p && !p.hidden) {
      const list = items();
      if (e.key === "ArrowDown") { e.preventDefault(); sel = Math.min(sel + 1, list.length - 1); highlight(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); sel = Math.max(sel - 1, 0); highlight(); }
      else if (e.key === "Enter" && list[sel]) { e.preventDefault(); $("a", list[sel]).click(); }
    }
  });

  window.DL = { post, toast, copyText, record, pinQuery, renderTokens, $, $$ };
})();

/* Login hero: types a few example dorks, then colours each one like the Studio does. */
(function () {
  "use strict";
  const el = document.getElementById("console-typed");
  if (!el || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  let examples = [];
  try { examples = JSON.parse(el.dataset.examples || "[]"); } catch (_) { return; }
  if (!examples.length) return;
  // one pass: operator, quoted phrase, OR, or anything else
  const TOKEN = /(-?(?:site|filetype|intitle|inurl|intext|after|before|ext):)("[^"]*"|[^\s()]+)|("[^"]*")|\b(OR)\b|([^"]+?(?=-?(?:site|filetype|intitle|inurl|intext|after|before|ext):|"|\bOR\b|$))/g;
  const esc = (t) => t.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
  function paint(text) {
    return text.replace(TOKEN, (m, op, val, phrase, or, rest) => {
      if (op) return '<span class="tok-operator"><b>' + esc(op) + "</b>" + esc(val) + "</span>";
      if (phrase) return '<span class="tok-phrase">' + esc(phrase) + "</span>";
      if (or) return '<span class="tok-or">OR</span>';
      return esc(m);
    });
  }
  let i = 0;
  function type(text, n) {
    el.textContent = text.slice(0, n);
    if (n < text.length) { setTimeout(() => type(text, n + 1), 38 + Math.random() * 40); return; }
    el.innerHTML = paint(text);
    setTimeout(() => { i = (i + 1) % examples.length; type(examples[i], 0); }, 2600);
  }
  setTimeout(() => type(examples[0], 0), 900);
})();
