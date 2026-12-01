"""Building blocks for the AI features (Developer mode).

* call_gemini(): one request to Gemini, with the key in a header, a 25-second limit, a fallback model when the
  configured one is missing, and Google's error reason returned so Developer mode can show why a call failed.
* builtin_plan(): the offline planner that turns an exposure goal ("open folders on my site") into Query Studio fields.

utils/assistant.py uses both to power the AI chat and the AI Quick Query card.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from datetime import date, timedelta

from utils.dorks import build_query, clean_domain
from utils.playbooks_data import PLAYBOOKS

FIELDS = ("site", "filetype", "intitle", "inurl", "intext", "exact_phrase", "any_words", "exclude_words", "after", "before")
CATEGORIES = ["Custom"] + sorted({p["category"] for p in PLAYBOOKS})
_DOMAIN_IN_TEXT = re.compile(r"\b((?:[a-z0-9-]+\.)+[a-z]{2,})\b", re.I)

# keyword -> value. Earlier entries win, so put the more specific words first.
_FILETYPES = [(("spreadsheet", "excel", "xlsx"), "xlsx"), (("csv",), "csv"), (("sql", "database dump", "db dump"), "sql"),
              ((".env", " env ", "environment file", "config file", "configuration", "secret", "api key"), "env"),
              (("yaml", "yml"), "yml"), (("log file", "logs", " log "), "log"), (("backup", ".bak", " bak "), "bak"),
              (("word doc", "docx"), "docx"), (("powerpoint", "presentation", "pptx"), "pptx"),
              (("text file", " txt "), "txt"), (("pdf", "document", "report", "invoice", "brochure"), "pdf")]
_INTITLE = [(("index of", "directory", "open folder", "folder listing", "listing"), "index of"),
            (("login", "sign in", "signin", "log in", "portal"), "login"), (("dashboard",), "dashboard"),
            (("phpinfo",), "phpinfo()"), (("webcam", "camera", "cctv"), "webcam")]
_INURL = [((".git", "git folder", "git repo", "source code", "repository"), ".git"), (("wordpress", "wp-admin"), "wp-admin"),
          (("admin", "control panel", "cpanel"), "admin"), (("staging", "test site", "dev site", "development"), "staging"),
          (("swagger", "api doc", "api"), "api"), (("upload",), "uploads")]
_INTEXT = [(("password", "credential"), "password"), (("stack trace", "error", "debug", "exception"), "stack trace"),
           (("confidential",), "confidential"), (("internal use", "internal only"), "internal use only")]
_CATEGORY_HINTS = [(".git", "Source Code Exposure"), ("env", "Configuration Files"), ("yml", "Configuration Files"),
                   ("sql", "Database Exports"), ("bak", "Backup Files"), ("log", "Log Files"),
                   ("password", "Credentials and Keys"), ("stack trace", "Error Pages"), ("phpinfo()", "Error Pages"),
                   ("wp-admin", "Login Pages"), ("admin", "Login Pages"), ("login", "Login Pages"),
                   ("api", "API Documentation"), ("staging", "Test and Staging"), ("confidential", "Sensitive Keywords"),
                   ("internal use only", "Sensitive Keywords"), ("index of", "Directory Listings"),
                   ("pdf", "Exposed Documents"), ("xlsx", "Exposed Documents"), ("docx", "Exposed Documents"),
                   ("csv", "Exposed Documents")]
_NICE = {"pdf": "PDF documents", "xlsx": "Spreadsheets", "csv": "CSV files", "sql": "Database dumps", "env": "Environment files",
         "yml": "YAML config files", "log": "Log files", "bak": "Backup files", "docx": "Word documents",
         "pptx": "Presentations", "txt": "Text files"}


def _first(text: str, table) -> str:
    for keys, value in table:
        if any(k in text for k in keys):
            return value
    return ""


def builtin_plan(goal: str, default_site: str = "example.com") -> dict:
    excl_re = re.compile(r"\b(?:without|except|excluding|exclude|not)\s+([a-z0-9][a-z0-9 ,-]{1,60})")
    excl = excl_re.findall(goal.lower())
    text = f" {excl_re.sub(' ', goal.lower())} "        # words after 'without' must not become search terms
    m = _DOMAIN_IN_TEXT.search(goal)
    site = clean_domain(m.group(1)) if m else ""
    fields = {k: "" for k in FIELDS}
    fields["site"] = site or default_site
    fields["filetype"] = _first(text, _FILETYPES)
    fields["intitle"] = _first(text, _INTITLE)
    fields["inurl"] = _first(text, _INURL)
    fields["intext"] = _first(text, _INTEXT)
    if fields["inurl"] == ".git":
        fields["intitle"] = fields["intitle"] or "index of"
    quoted = re.findall(r'"([^"]{3,80})"', goal)
    if quoted:
        fields["exact_phrase"] = quoted[0]
    if excl:
        noise = {"and", "or", "the", "a", "any", "page", "pages", "file", "files", "site", "sites", "results", "ones", "stuff"}
        fields["exclude_words"] = " ".join(w for w in re.split(r"[ ,]+", excl[0]) if w and w not in noise)[:80]
    today = date.today()
    if "this year" in text or f" {today.year}" in text:
        fields["after"] = f"{today.year}-01-01"
    elif "last month" in text:
        fields["after"] = (today - timedelta(days=30)).isoformat()
    elif any(w in text for w in (" recent", " latest", " new ")):
        fields["after"] = (today - timedelta(days=90)).isoformat()

    picked = [v for v in (fields["filetype"], fields["intitle"], fields["inurl"], fields["intext"]) if v]
    category = next((c for key, c in _CATEGORY_HINTS if key in picked), "Custom")
    what = (("Exposed Git folders" if fields["inurl"] == ".git" else "") or _NICE.get(fields["filetype"]) or
            {"index of": "Open folders", "login": "Login pages", "dashboard": "Dashboards", "phpinfo()": "PHP info pages",
             "webcam": "Webcam pages"}
            .get(fields["intitle"]) or
            {"admin": "Admin pages", "wp-admin": "WordPress admin pages", "staging": "Staging pages", "api": "API pages",
             "uploads": "Upload folders", ".git": "Exposed Git folders"}.get(fields["inurl"]) or
            {"password": "Pages mentioning passwords", "stack trace": "Error pages", "confidential": "Confidential content",
             "internal use only": "Internal-only content"}.get(fields["intext"]) or "Indexed pages")
    title = f"{what} on {fields['site']}"
    if fields["after"]:
        title += f" since {fields['after']}"
    reasons = [f"site:{fields['site']} keeps results on {'the domain you named' if site else 'your current target'}"]
    for key, label in (("filetype", "file type"), ("intitle", "page title"), ("inurl", "address"), ("intext", "page text")):
        if fields[key]:
            reasons.append(f"{key}: matches the {label} '{fields[key]}'")
    if fields["after"]:
        reasons.append(f"after:{fields['after']} keeps only recent pages")
    if fields["exclude_words"]:
        reasons.append(f"excludes {fields['exclude_words']}")
    return {"title": title[:100], "category": category, "fields": fields,
            "explanation": "; ".join(reasons) + ".", "engine": "built-in"}


FALLBACK_MODEL = "gemini-2.5-flash"


def call_gemini(prompt: str, api_key: str, model: str, json_mode: bool = False, timeout: float = 25.0) -> tuple[str | None, str]:
    """Send one prompt to Gemini. Returns (text, "") or (None, reason). The key is sent only in the x-goog-api-key
    header (never in the URL), and Google's error reason is returned so Developer mode can show why it failed."""
    config = {"temperature": 0.2}
    if json_mode:
        config["responseMimeType"] = "application/json"
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}], "generationConfig": config}).encode()
    reason = ""
    for name in dict.fromkeys([model or FALLBACK_MODEL, FALLBACK_MODEL]):       # try the configured model, then a fixed one
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{name}:generateContent"
        req = urllib.request.Request(url, data=body, method="POST",
                                     headers={"Content-Type": "application/json", "x-goog-api-key": api_key.strip()})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode())
            parts = data["candidates"][0]["content"].get("parts", [])
            text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
            if text:
                return text, ""
            reason = f"{name}: empty answer"
        except urllib.error.HTTPError as e:
            try:
                err = json.loads(e.read().decode(errors="replace")).get("error", {})
                why = next((d.get("reason") for d in err.get("details", []) if d.get("reason")), "")
                reason = f"{name}: HTTP {e.code} {err.get('status', '')} {why} {err.get('message', '')[:120]}".strip()
            except Exception:
                reason = f"{name}: HTTP {e.code}"
            if e.code != 404:          # only a missing model is worth retrying with the other model
                break
        except (TimeoutError, OSError) as e:
            reason = f"{name}: no answer within {int(timeout)} s ({type(e).__name__})"
            break
        except Exception as e:  # noqa: BLE001 - any odd reply falls back to the built-in engine
            reason = f"{name}: {type(e).__name__}"
            break
    return None, reason
