# DorkLab v3: Advanced Google Dorking Panel with AI Integration

TSN Security, Project 6: Web Panel for Advanced Google Dorking. A workspace for learning search-engine OSINT the way a
professional assessor works: choose or build a query, read what every part does, check permission, run it, record what
you find and hand the owner a report with the fix.

Built with Python, Flask and SQLite. Runs on a laptop (offline after the first setup) or online on Render's free plan.

> For education and authorised assessment only. DorkLab never sends traffic to a target itself, and it will not open
> an exposure search for a domain unless a signed authorisation note covers it.
> Read [docs/RESPONSIBLE_USE.md](docs/RESPONSIBLE_USE.md) first.

## How it meets the brief

| Brief | Where in DorkLab |
|---|---|
| Form builder: `site:`, `filetype:`, `intitle:`, `inurl:`, `intext:`, date ranges, exclusions | Query Studio, step 1: 14 fields, several values per field joined with OR, Any/All toggles, `-site:`, `-filetype:`, `-word`, number ranges, `after:` and `before:` |
| Categorised template library | Playbooks: 24 templates in 15 categories, each with **Use in Studio** |
| One-click open in Google and copy | The Query Lens: Open in Google, Bing, DuckDuckGo, Copy, Pin |
| Saved query history | Query Vault: pinned queries and the full activity log |
| Educational notes | Studio step 3 (what each part does, syntax checks), the Academy page, notes on every playbook |
| Select category or build custom, assemble an escaped string, review, then open | Pick a template in Playbooks or build your own, then Studio steps 1 to 3 (Build, Review, Run), tracked by the line in the Query Lens |
| Open in Google, or the Custom Search API if configured, with results logged | `/go` logs every live search; `GOOGLE_CSE_KEY` and `GOOGLE_CSE_ID` add "Run inside DorkLab" |
| Optional AI to suggest and explain | AI Assistant chat and AI Quick Query (Developer mode only) |
| Signed scope or authorisation note before live testing | Engagements and the server-side Live Gate |
| Deliverables | This README, [docs/TEMPLATE_LIBRARY.md](docs/TEMPLATE_LIBRARY.md), [docs/RESPONSIBLE_USE.md](docs/RESPONSIBLE_USE.md) |

## Modules

| Module | What it does |
|---|---|
| **Mission Control** | Live engagements, open findings by severity, recent queries and findings. Records that came with the demo account carry a **Sample** label |
| **Query Studio** | The **Query Lens** shows the dork live and colour-coded, with the Live Gate verdict and every way to run it. Below it: **1 Build** with chip fields, **2 Review** syntax and a part-by-part explanation, then **3 Run**. Templates come from Playbooks through **Use in Studio**. **Test on sample documents** checks the dork against 8 real documents from NIST, OWASP, arXiv and GitHub; click one to load a dork that finds it. **Write it yourself** lets you type any dork with the same live checks, and loads it back into the fields when it fits. **Dork or normal search?** shows the same idea as plain words next to what the dork adds, so you can open both and compare |
| **Playbooks** | 24 templates, sorted Critical to Info. 18 exposure checks on example.com say how to fix what they find; 6 OSINT Research searches say what you learn. **Use in Studio** loads any of them |
| **Academy** | Every operator with a working example, four dork-versus-normal-search pairs, what each category teaches, and the rules for responsible use |
| **AI Assistant** *(Developer)* | Listed under Query Studio. A chat: greetings, 7 ready-made questions (two give example queries), pasted dorks explained, and any topic (book, film, streamer, game, article) turned into real operator dorks on the right platform, plus a YouTube search. Each suggestion first shows how it read the request (Topic, Site, Format, Date), so 'solar eclipses in PDF published after 2022' becomes `filetype:pdf "solar eclipse" after:2023-01-01`. **Apply to Studio** or **Open in Google** |
| **AI Quick Query** *(Developer)* | The same brain in a closed drawer at the bottom of the Studio, so it stays out of the way unless you open it |
| **Engagements** | Scope (up to 10 domains), owner, testing window and the **authorisation note** that must be signed before live testing |
| **Recon Pack** | The 18 exposure playbooks re-aimed at one engagement domain, most severe first |
| **Findings** | Severity, status (Open, Reported, Fixed, False positive), URL, dork, description and fix |
| **Reports** | PDF engagement report and CSV exports |
| **Query Vault** | Pinned queries with labels and notes, and the activity log of everything copied, opened, pinned or run |
| **Account** | Profile, dark or light theme, password, User or Developer mode |

### Two modes

* **User mode:** everything except AI. User accounts never see the AI drawer.
* **Developer mode:** adds AI Quick Query and the AI Assistant. It needs the **developer access code** (`DEV_ACCESS_CODE`).
  The owner account set by `OWNER_USERNAME` and `OWNER_PASSWORD` is a developer and is recreated, with sample data,
  every time the server starts, so it survives the free plan's wipes.

### The Live Gate

The brief requires a signed scope or authorisation note before live testing. Every Open button posts to `/go`, which:

1. finds every `site:` in the query (excluded `-site:` values are not targets);
2. allows an **ordinary search for information on any website**, with or without `site:` (for example
   `site:nasa.gov filetype:pdf "mars rover"`);
3. blocks **exposure hunting** (sensitive file types, open folders, login and admin pages, passwords, keys, error dumps)
   unless every site is a practice domain (`example.com`, `.org`, `.net`) or belongs to an engagement that is
   **signed, active and inside its testing window**;
4. treats a domain you have put in an engagement as a declared target: it opens only while that engagement is signed
   and active, whatever the search looks for;
5. logs the search and redirects, or shows a "Blocked by the Live Gate" page (HTTP 403).

YouTube searches only search videos, so they always pass. Copying is always allowed.

### Test on sample documents

A button in the Query Lens checks your dork against 8 real public documents from four sites: NIST (the Cybersecurity
Framework 2.0 and 1.1 PDFs, the framework's web page, SP 800-63B), OWASP (the Top 10 2017 PDF and the Top 10:2021 page),
arXiv ("Attention Is All You Need") and GitHub (awesome-osint). Their titles, addresses, file types and dates were checked
against the documents themselves. The match test runs offline on that list, so every operator visibly changes the answer,
for example "Published 16 Apr 2018, before 1 Jan 2023" or "Web page, not PDF", even when Google shows a captcha.
**Click any document** and a dork that finds it loads into the builder, ready for **Open in Google**.
Code: `utils/simulator.py`; route: `POST /studio/api/simulate`.

| Understood by the test | Meaning in the test |
|---|---|
| `site:` | the file's host is that domain or one of its subdomains |
| `filetype:` / `ext:` | the file type is exactly that extension |
| `intitle:` / `inurl:` / `intext:` | the word or phrase is in the title / address / body text |
| `"exact phrase"`, plain words | found as whole words in the title, body or address; `*` inside a phrase stands for one word |
| `-word`, `-"phrase"`, `-site:`, `-filetype:`, `-intitle:`, `-inurl:`, `-intext:` | the file is dropped when that part matches |
| `OR`, `( )` | any one alternative is enough |
| `after:` / `before:` | published on or after / before the date (a year alone means 1 January) |
| `a..b`, `$a..$b` | a number (or a $ amount) in the title or text falls in the range |
| `allintitle:`, `allinurl:`, `allintext:`, `cache:`, `related:`, unknown operators | not simulated; listed under the results as "Not tested here" |

## Quick start (Windows)

1. Install **Python 3.12 or newer** (3.14 works) from <https://www.python.org/downloads/> and tick **"Add python.exe to PATH"**.
2. Right-click `dorklab-v3.zip` > **Extract All...** > type `C:\` > **Extract**. You get `C:\dorklab`.
3. Double-click **`start.bat`**. The first run needs internet for about a minute. After that, no internet is needed.
4. Your browser opens <http://127.0.0.1:5000> (if it is not Chrome, paste that address into Chrome). Sign in:

   | Username | Password |
   |---|---|
   | `demo` | `DorkLab@2026` |

5. Keep the black window open while using the app. Close it to stop.

`reset-demo.bat` wipes all data and recreates the demo account. Linux or macOS: `./start.sh`.

The demo account has three engagements: **Practice Lab** (example.com, signed), **My portfolio site**
(`dorklab-demo.test`, signed) and **Client site (awaiting permission)** (`pending-client.test`, not signed, so the
Live Gate blocks it). `.test` domains are reserved and can never be real websites, so the demo targets nobody.

## Manual setup

```bash
python -m venv venv
venv\Scripts\activate            # Linux/macOS: source venv/bin/activate
pip install -r requirements.txt
python seed.py --demo            # optional demo data
python app.py                    # http://127.0.0.1:5000
```

Optional AI: copy `.env.example` to `.env`, set `AI_API_KEY=your-gemini-key`, restart.

## Put it online (free) on Render

`render.yaml` describes the service (free plan, Waitress). Upload the project to a GitHub repository,
then in Render choose **New > Blueprint** and pick the repository. Render asks for:

* `DEV_ACCESS_CODE`: your secret developer code;
* `AI_API_KEY`: a Gemini key from <https://aistudio.google.com/apikey>, or empty for the built-in engine;
* `OWNER_USERNAME` and `OWNER_PASSWORD`: your saved developer login.

Never paste keys into GitHub or a chat; they belong only in Render's environment settings.
To update a running site, upload the new files to the same repository; Render redeploys in about 3 minutes.
Step-by-step instructions are in `START-HERE.txt`.

**Free-plan behaviour:** the server sleeps after 15 minutes without visitors and takes about a minute to wake. Its
storage is temporary, so visitor accounts are wiped when it sleeps or redeploys. The owner account comes back on its own.

**In-app results (optional):** set `GOOGLE_CSE_KEY` and `GOOGLE_CSE_ID` to add "Run inside DorkLab", which shows Google
Programmable Search results in the Studio and logs the run. Google has closed this API to new customers and plans to
shut it down on 1 January 2027, so DorkLab opens results in Google by default.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

66 tests: the sample-document test, the AI's reading of formats and dates, sample-data labels, the owner staying signed in after a restart, multi-value query building, dork parsing, the normal-search comparison, the Academy, Use in Studio, in-app results through the gate (mocked), query building, the syntax checker, every Live Gate rule (practice, signed, closed, expired, look-alike domains,
OR queries), the `/go` route, engagements, findings, the Recon Pack, the vault, reports, IDOR on every record type,
CSV injection, security headers, open redirects, password changes, User and Developer modes, AI Quick Query (and its
fallback when Gemini fails), the AI chat (greetings, knowledge, examples, piracy refusal), the open-web research rule,
YouTube links, token-based sessions and the sign-in limiter.

## Architecture

```
dorklab/
  app.py               application factory, Live Gate template helper, security headers, error pages
  wsgi.py, render.yaml production entry point and the Render Blueprint
  config.py            settings (database path, secret key, AI key)
  database.py          SQLAlchemy, Flask-Login, CSRF; SQLite foreign keys and WAL
  models.py            5 tables: users, engagements, queries, findings, playbooks
  seed.py              playbook library and demo account
  routes/              12 blueprints: auth, dashboard, studio, playbooks, academy, assistant, engagements,
                       findings, reports, vault, account, live (the /go gate)
  utils/dorks.py       query builder, dork parser, input cleaning, explainer and linter, search-engine URLs
  utils/gate.py        Live Gate rules and the Recon Pack re-targeting
  utils/assistant.py   the AI chat: Gemini JSON replies with a built-in engine as fallback
  utils/planner.py     Gemini call helper and the offline exposure planner
  utils/ratelimit.py   10 failed sign-ins per 10 minutes per network
  utils/exporters.py   PDF engagement report and CSV exports
  utils/cse.py         optional Programmable Search API client
  utils/playbooks_data.py   the 24 playbooks
  templates/ static/   Jinja2 pages, the night-console design system (bundled Unbounded, Manrope and JetBrains Mono fonts), JavaScript, icons
  tests/               pytest suite
  docs/                template library, responsible use, viva guide
```

## Troubleshooting

| Problem | Fix |
|---|---|
| "Python 3.10 or newer was not found" | Install Python, tick *Add python.exe to PATH*, run `start.bat` again |
| "Windows protected your PC" | **More info > Run anyway** |
| "Installing the packages failed" | Connect to the internet once and run `start.bat` again |
| "This site can't be reached" | `start.bat` is not running. Start it |
| Different port such as :5001 | Port 5000 was busy; use the address printed in the black window |
| A button says "Blocked" | That is the Live Gate. Sign the engagement's authorisation note, or use example.com |
