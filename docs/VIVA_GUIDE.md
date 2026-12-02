# DorkLab v3 Viva Guide

## 1. On the day

**Online (recommended):** five minutes before the viva, open your Render address (for example <https://dorklab-panel.onrender.com>) in Chrome so the
free server wakes up (about a minute). Sign in with your saved developer login. It already has sample engagements,
findings and queries.

**Offline backup:** double-click `C:\dorklab\start.bat`, wait for "DorkLab is running", open `127.0.0.1:5000` and sign
in as `demo` / `DorkLab@2026`. Keep the black window minimised, never closed.

## 2. Introduction (30 seconds)

> "My project is DorkLab, an Advanced Google Dorking Panel with AI integration. Google dorking uses operators such as
> `site:`, `filetype:` and `intitle:` to tell Google exactly where words must appear, which finds things a normal search
> cannot. DorkLab follows the brief's workflow: choose a category or build a custom query, assemble a correctly escaped
> string, review the query and its notes, then open it in Google with the search logged. Before anything touches a real
> website it needs a signed authorisation note, which my server-side Live Gate enforces. It is built with Python Flask
> and SQLite, and it never scans or attacks anything itself."

## 3. Demo flow (3 to 4 minutes)

| Step | Click | Say |
|---|---|---|
| 1 | Sign-in page | "DorkLab builds a search with rules, explains it, and checks permission before it opens." |
| 2 | **Mission Control** | "Two engagements are cleared, one is not. Records marked Sample came with the demo account." |
| 3 | **Query Studio** | "The top panel is the live dork, the permission check and the run buttons. The line under it shows the brief's four steps." |
| 4 | **Test on sample documents** | "This runs my dork offline on 19 invented college files. Student Handbook 2024 PDF matches. The 2021 one is excluded because of the date, the web page because it is not a PDF, the admissions guide because the phrase is missing." |
| 5 | Clear **Published after** | "Remove one rule and the 2021 handbook comes straight back. Ask me for any search and you can predict the result yourself." |
| 6 | Add `northfield.example.org` to **Sites** | "Now the other university's handbook drops out. Every operator changes the answer visibly." |
| 7 | **Write it yourself**, type `site:example.com cache:old intitle:"index of backup or log` | "The checker finds three mistakes before anything is searched: an unclosed quote, a retired operator and a lower-case or." |
| 8 | Type `intitle:"index of" filetype:sql` | "This hunts for database files on anyone's site. The badge says Checking permission, then Blocked, and the buttons lock." |
| 9 | Step 1 > **Target** > `dorklab-demo.test`, then `pending-client.test (locked)` | "Signed client: allowed. Unsigned client: blocked. The server enforces it, not just the page." |
| 10 | **Engagements** > **Client site (awaiting permission)** | "The authorisation note the brief asks for: who gave permission, the reference, the date and a declaration." |
| 11 | **My portfolio site** > **Recon Pack**, then **PDF report** | "All 18 exposure playbooks aimed at my own domain, and a professional report for the owner." |
| 12 | **Playbooks** > **Use in Studio** | "24 templates in 15 categories, each with how to fix it." |
| 13 | **AI Assistant** (under Query Studio) > "solar eclipses in PDF published after 2022" | "It shows how it read my request, Topic, Format and Date, before I apply anything. It works offline too." |
| 17 | **Query Vault**, moon icon, **Ctrl+K** | "Saved history and the activity log, dark and light themes, keyboard navigation." |

## 4. How it is built

* **Backend:** Python with Flask, application-factory pattern, **12 blueprints**
  (auth, dashboard, studio, playbooks, academy, assistant, engagements, findings, reports, vault, account, live).
* **Database:** SQLite through SQLAlchemy ORM. **5 tables:** users, engagements, queries (every copy, open, pin and
  run, with the engagement), findings, playbooks. Foreign keys with cascade delete, indexes, WAL mode.
* **Core logic:**
  * `utils/dorks.py`: `build_query()` turns 14 fields into one escaped string: values with spaces are quoted,
    unsafe characters are stripped, several values become `(a OR b)`, and operators typed into the exclusion field are
    removed. `parse_dork()` turns a written dork back into fields and says when it cannot. `explain()` tokenises any
    dork with a regular expression, labels each part and lists mistakes. `plain_words()` gives the normal-search version.
  * `utils/gate.py`: `check()` applies the Live Gate rules; `retarget()` builds the Recon Pack.
* **Frontend:** Jinja2 templates, a hand-written CSS design system (night console: plain dark surfaces with a sunset gradient used
  only for accents, dark and light themes, fonts bundled so it works offline), plain JavaScript with `fetch()` to JSON endpoints.
  A strict Content Security Policy forbids inline scripts.
* **AI:** `utils/assistant.py` asks Gemini for strict JSON (a reply, Google suggestions as Studio fields, YouTube
  suggestions). The JSON is never trusted as a query: every value is cleaned like form input and the dork is rebuilt by
  `build_query()`. Without a key, or on any error, a built-in engine answers.
* **Hosting:** locally with `start.bat`, online on Render's free plan through `render.yaml` and Waitress.
* **Exports:** ReportLab for the PDF report, the `csv` module for CSV. **Tests:** 66 pytest tests.

## 5. Security features (where to point)

| Feature | Where |
|---|---|
| User mode never sees the AI drawer, and AI routes return 403 | `routes/assistant.py`, `templates/studio.html` |
| Live Gate enforced on the server, not just a disabled button | `routes/live.py`, `utils/gate.py` |
| Look-alike domains rejected (`notacme.test`, `acme.test.evil.net`) | `matches()` in `utils/gate.py` |
| Salted password hashes; change password needs the current one | `models.py`, `routes/account.py` |
| CSRF token on every form and every `fetch()` | `database.py`, `static/js/app.js` |
| Owner check: another user's id returns 404 (IDOR) on every record type | `owned()` in `routes/common.py` |
| A finding cannot be filed under someone else's engagement | `engagement_or_none()` in `routes/common.py` |
| Operator injection blocked in exclusions; unsafe characters stripped | `utils/dorks.py` |
| CSV formula-injection guard | `utils/exporters.py` |
| Content Security Policy, X-Frame-Options, no-referrer | `app.py` |
| No open redirect: `/go` only redirects to fixed engines (Google, Bing, DuckDuckGo, YouTube); login `next` must be local | `routes/live.py`, `routes/auth.py` |
| Developer access code compared in constant time; AI routes need Developer mode | `routes/auth.py`, `routes/common.py` |
| Session cookie holds a random token, not the user id; password change signs out other devices | `models.py`, `routes/account.py` |
| 10 failed sign-ins per 10 minutes per network, then HTTP 429 | `utils/ratelimit.py` |
| Secure cookies and proxy headers when running on Render | `config.py`, `app.py` |

## 6. Likely questions and answers

**Q: What is the Live Gate and why did you build it?**
The brief says live testing needs a signed scope or authorisation note. The gate makes that a rule the software
enforces. Every Open button posts to `/go`; the server checks every `site:` in the query against my engagements and
only redirects to Google if each one is practice or signed, active and in its date window. Otherwise it returns 403.

**Q: Can't the user just copy the query and paste it into Google?**
Yes, copying is allowed for study and reports. The gate is a safety rail and an audit trail, not DRM: every live search
made through DorkLab is authorised and logged, and that log goes into the report.

**Q: What happens if I add a new domain to a signed engagement?**
The signature is removed automatically, because the old permission did not cover the new domain.

**Q: What is the Recon Pack?**
The 18 exposure playbooks are written for `example.com`. The Recon Pack replaces it with an engagement domain, so the whole
checklist is ready to run against an authorised target in one click, most severe first.

**Q: Why example.com and .test domains?**
Both are reserved by RFC 2606. They can never belong to a real organisation, so practice and the demo target nobody.

**Q: Is Google dorking legal?**
Searching is legal; the pages are already public. Opening or downloading someone else's exposed data without permission
can break the IT Act (Sections 43 and 66). That is why DorkLab asks for permission first and records only the URL.

**Q: How does the live preview work?**
JavaScript sends the fields as JSON to `/studio/api/preview` after each key press (with a short delay). Flask cleans
them, builds the query, explains it, runs the gate and returns JSON. JavaScript draws the coloured tokens. In
Write it yourself mode the text goes to `/studio/api/explain` instead.

**Q: What does "assemble an escaped string" mean in your project?**
The fields are never glued together in the browser. The server cleans every value, quotes values that contain spaces,
joins several values with OR inside brackets, puts exclusions behind a minus sign and refuses operators typed into the
exclusion field. When the dork is opened it is URL-encoded by `urllib.parse.quote_plus`.

**Q: What can a dork do that a normal search cannot?**
Pin words to a place: one site (`site:`), one file type (`filetype:`), the title, the address or the body. Remove whole
sites or file types, accept alternatives in one search, and filter by publication date or a number range. The Studio's
comparison card and the Academy show the same idea both ways so you can open them side by side.

**Q: Why is there a Custom Search API option if it is off?**
The brief says "open in Google, or the Custom Search API if configured". DorkLab supports it: with `GOOGLE_CSE_KEY` and
`GOOGLE_CSE_ID` set, "Run inside DorkLab" shows results in the Studio, after the same Live Gate check, and logs the run.
Google has closed that API to new customers and plans to shut it down on 1 January 2027, so the default is to open
results in Google.

**Q: What does the syntax checker find?**
Unbalanced quotes and brackets, retired operators like `cache:`, unknown operators, lower-case `or`, more than one
`site:` without `OR`, bad dates and queries longer than 32 words.

**Q: How is the AI integrated?**
Two layers. The built-in rule engine always answers, even offline. With a Gemini key the same question goes to Gemini
for strict JSON; on an error or after 25 seconds the built-in answer is used and Developer mode shows why.

**Q: Why is AI Quick Query at the bottom and closed?**
AI is optional in the brief. The manual workflow comes first; the AI drawer stays closed at the end of the Studio, only
developers see it, and its suggestions still go through the same review and the same Live Gate.

**Q: What is IDOR and how did you stop it?**
Changing an id in the URL to reach someone else's data. Every route loads records through `owned()`, which returns 404
if the row belongs to another user. Tests check this for engagements, findings, queries and reports.

**Q: What is CSRF?**
Another site making your browser submit a form here. Flask-WTF adds a secret token to every form and checks it;
JavaScript sends it in the `X-CSRFToken` header.

**Q: Why SQLite?**
It is a file, needs no server and runs on any laptop. Because I used SQLAlchemy, moving to MySQL only needs a new
database URL and a driver.

**Q: What is the difference between User and Developer mode?**
User mode has everything except AI. Developer mode adds AI Quick Query and the AI Assistant. Becoming a developer
needs a secret code set on the server, so on the public site strangers cannot spend my Gemini quota.

**Q: How does the AI chat work?**
The message goes to `/assistant/api/chat`. Gemini is asked for JSON: a reply, Google suggestions as Studio fields and
YouTube suggestions as words. I never trust that output as a query: each value is cleaned like form input and the query
is rebuilt by my own `build_query()`. If Gemini fails, a built-in engine answers. Apply sends the fields to the Studio;
Open still goes through the Live Gate.

**Q: Why can the AI open `site:imdb.com intitle:interstellar` without an engagement?**
IMDb is one of about 100 public research platforms in `utils/gate.py`, so site: there only narrows a normal search; it
is not an assessment of IMDb. The same applies to a search with no site: and no exposure patterns. The Live Gate allows research but blocks open-web
searches that hunt for leaks (open folders, sensitive file types, passwords, admin pages); those need example.com or a
signed engagement.

**Q: Why does the public site lose accounts?**
Render's free plan has temporary storage that is wiped whenever the server sleeps. For a permanent site I would attach
a database such as PostgreSQL; SQLAlchemy only needs a new database URL. Sessions use random tokens, so an old cookie
can never open a new account that reused the same id.

**Q: How do I know your dorks really work?**
Press **Test on sample documents**. It runs the dork on 19 invented files with different titles, types and years, and
says why each one matches or not. Change one rule, for example remove the date, and you can predict which file comes
back. It is offline, so it also works if Google shows a captcha.

**Q: Why were you signed out once on the public site?**
Two causes, both fixed: the free server restarts and wipes its database, so the owner account now gets the same
session after every restart; and "strong" session protection signed people out when their IP address changed between
clicks, so it is now "basic".

**Q: How did you test it?**
66 automated pytest tests on an in-memory database, including the sample-document test, every Live Gate rule, IDOR on every record type, both modes,
the AI chat, the AI fallback, the dork parser and the in-app results route with a mocked API.
Command: `python -m pytest`.

**Q: What would you add next?**
Engagements shared by a team with roles, scheduled re-checks that compare results over time, and an e-mail-ready
summary for the domain owner.

## 7. Key numbers

| Item | Count |
|---|---|
| Modules in the sidebar | 10 |
| Flask blueprints | 12 |
| Database tables | 5 |
| Playbooks / categories | 24 / 15 (18 exposure checks, 6 research) |
| Severity levels / finding statuses | 5 / 4 |
| Query Studio fields | 14, plus 3 Any/All toggles |
| Operators understood / retired flagged | 11 / 6 (plus quotes, OR, brackets, minus, ranges and *) |
| Research platforms in the Live Gate | about 100 |
| Automated tests | 66 |
| Sample documents in the offline test | 19 |
| Modes | 2 (User, Developer) |
