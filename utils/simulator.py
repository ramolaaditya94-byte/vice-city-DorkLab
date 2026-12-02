"""Test on sample documents: runs a dork against a small list of real public documents, entirely offline.

The eight documents are real and public, from four sites: NIST, OWASP, arXiv and GitHub. Their titles, addresses, file
types and dates were checked against the documents themselves on 2 December 2026. The match test runs offline on that
saved list, so it works even when Google shows a captcha. Each document also carries a dork that finds it on Google:
clicking a document loads that dork into the builder, ready for Open in Google.

Supported in the simulator (the same meaning as on Google, simplified):
  site:  filetype: / ext:  intitle:  inurl:  intext:  "exact phrase"  plain words  -word  -"phrase"  -site:  -filetype:
  -intitle: / -inurl: / -intext:  OR (with or without brackets)  after:  before:  number ranges a..b ($ allowed)
  * inside a phrase (one word)
Not simulated (listed back to the user, never silently dropped): allintitle:, allinurl:, allintext:, related:, cache:,
link:, info: and any operator Google does not know.
"""
from __future__ import annotations

import re
from datetime import date

from utils.dorks import clean_domain, explain

SUPPORTED = ["site:", "filetype:", "ext:", "intitle:", "inurl:", "intext:", '"exact phrase"', "plain words", "-word",
             '-"phrase"', "-site:", "-filetype:", "-intitle:", "-inurl:", "-intext:", "OR", "( )", "after:", "before:",
             "a..b", "* inside a phrase"]

# (title, url, file type, published, text, a dork that finds it on Google). Real public documents.
DOCUMENTS = [
    ("The NIST Cybersecurity Framework (CSF) 2.0", "https://nvlpubs.nist.gov/nistpubs/CSWP/NIST.CSWP.29.pdf", "pdf",
     "2024-02-26", "NIST Cybersecurity Framework 2.0: govern, identify, protect, detect, respond and recover.",
     'site:nist.gov filetype:pdf intitle:"Cybersecurity Framework" "2.0"'),
    ("Framework for Improving Critical Infrastructure Cybersecurity, Version 1.1",
     "https://nvlpubs.nist.gov/nistpubs/CSWP/NIST.CSWP.04162018.pdf", "pdf", "2018-04-16",
     "Version 1.1 of the NIST Cybersecurity Framework for critical infrastructure.",
     'site:nist.gov filetype:pdf "Framework for Improving Critical Infrastructure Cybersecurity"'),
    ("Cybersecurity Framework | NIST", "https://www.nist.gov/cyberframework", "html", "2024-02-26",
     "NIST's home page for the Cybersecurity Framework, with CSF 2.0 guides and resources.",
     "site:nist.gov inurl:cyberframework"),
    ("Digital Identity Guidelines: Authentication and Lifecycle Management (NIST SP 800-63B)",
     "https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-63b.pdf", "pdf", "2017-06-22",
     "NIST SP 800-63B guidance on passwords, multi-factor authentication and authenticators.",
     'site:nist.gov filetype:pdf "800-63B"'),
    ("OWASP Top 10 - 2017", "https://owasp.org/www-pdf-archive/OWASP_Top_10-2017_(en).pdf.pdf", "pdf", "2017-11-20",
     "The Ten Most Critical Web Application Security Risks, 2017 edition.",
     'site:owasp.org filetype:pdf "Top 10" 2017'),
    ("OWASP Top 10:2021", "https://owasp.org/Top10/2021/", "html", "2021-09-24",
     "The 2021 edition of the OWASP Top 10 web application security risks, starting with broken access control.",
     'site:owasp.org intitle:"Top 10" 2021'),
    ("Attention Is All You Need", "https://arxiv.org/abs/1706.03762", "html", "2017-06-12",
     "The research paper that introduced the Transformer architecture behind modern AI models.",
     'site:arxiv.org intitle:"Attention Is All You Need"'),
    ("jivoi/awesome-osint", "https://github.com/jivoi/awesome-osint", "html", "2016-11-30",
     "A curated list of amazingly awesome OSINT tools and resources.",
     "site:github.com inurl:awesome-osint"),
]

COLLECTION = "Real public documents from NIST, OWASP, arXiv and GitHub"
TYPES = {"pdf": "PDF", "html": "Web page", "xlsx": "Excel", "docx": "Word", "env": "ENV file"}


def _host(url: str) -> str:
    return re.sub(r"^https?://", "", url).split("/")[0].lower()


def _words(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9$.]+", " ", text.lower()) + " "


def _has(haystack: str, needle: str) -> bool:
    """Whole-word, case-insensitive; a * inside the needle stands for exactly one word."""
    parts = [re.escape(w) if w != "*" else r"[a-z0-9]+" for w in re.sub(r"[^a-z0-9$.*]+", " ", needle.lower()).split()]
    if not parts:
        return True
    return re.search(r"(?<![a-z0-9])" + r"\s+".join(parts) + r"(?![a-z0-9])", haystack.strip()) is not None


def _day(value: str, end: bool = False) -> str | None:
    m = re.fullmatch(r"(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?", value.strip())
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2) or 1), int(m.group(3) or 1)
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


def _nice_date(iso: str) -> str:
    y, m, d = (int(x) for x in iso.split("-"))
    return f"{d} {['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][m - 1]} {y}"


def _term(t: dict) -> dict | None:
    """One token -> a test {kind, value, neg, label, area}. None for parts the simulator does not model."""
    kind, op, value = t["kind"], (t.get("operator") or "").lower(), (t.get("value") or "").strip()
    if kind in ("operator", "exclude-op"):
        neg = kind == "exclude-op"
        if op in ("site", "filetype", "ext", "intitle", "inurl", "intext", "after", "before") and value:
            return {"kind": "ext" if op == "filetype" else op, "value": value.lower(), "neg": neg, "text": t["text"]}
        return None
    if kind == "phrase":
        return {"kind": "phrase", "value": value.lower(), "neg": False, "text": t["text"]}
    if kind == "exclude":
        return {"kind": "phrase", "value": value.lower(), "neg": True, "text": t["text"]}
    if kind == "word" and value and value != "*":
        return {"kind": "phrase", "value": value.lower(), "neg": False, "text": t["text"], "word": True}
    if kind == "range":
        return {"kind": "range", "value": value, "neg": False, "text": t["text"]}
    return None


def _clauses(tokens: list[dict]) -> tuple[list[list[list[dict]]], list[str]]:
    """Tokens -> AND of clauses; a clause is a list of alternatives (OR); an alternative is a list of terms (AND)."""
    clauses, ignored, i, join_next = [], [], 0, False
    while i < len(tokens):
        t = tokens[i]
        if t["kind"] == "group" and t["text"] == "(":
            alts, cur, i = [], [], i + 1
            while i < len(tokens) and not (tokens[i]["kind"] == "group" and tokens[i]["text"] == ")"):
                u = tokens[i]
                if u["kind"] == "or":
                    if cur:
                        alts.append(cur)
                    cur = []
                else:
                    term = _term(u)
                    if term:
                        cur.append(term)
                    elif u["kind"] != "group":
                        ignored.append(u["text"])
                i += 1
            if cur:
                alts.append(cur)
            clause = alts
        elif t["kind"] == "or":
            join_next = bool(clauses)
            i += 1
            continue
        elif t["kind"] == "group":
            i += 1
            continue
        else:
            term = _term(t)
            if not term:
                if t["text"] != "*":
                    ignored.append(t["text"])
                i += 1
                continue
            clause = [[term]]
        if clause:
            if join_next and clauses:
                clauses[-1] = clauses[-1] + clause          # a OR b without brackets
            else:
                clauses.append(clause)
        join_next = False
        i += 1
    return clauses, ignored


def _test(term: dict, doc: dict) -> tuple[bool, str, str]:
    """(passes, reason it fails, what matched). Negated terms pass when the positive test fails."""
    k, v = term["kind"], term["value"]
    if k == "site":
        root = clean_domain(v) or v
        hit = doc["host"] == root or doc["host"].endswith("." + root)
        pos, why, ok = hit, f"On {doc['host']}, not {root}", "site"
        neg_why = f"On the excluded site {root}"
    elif k in ("ext", "filetype"):
        hit = doc["type"] == v
        pos, why, ok = hit, f"{TYPES.get(doc['type'], doc['type'].upper())}, not {v.upper()}", "file type"
        neg_why = f"Excluded file type {v.upper()}"
    elif k == "intitle":
        hit = _has(_words(doc["title"]), v)
        pos, why, ok = hit, f"Title lacks “{v}”", "title"
        neg_why = f"Title contains the excluded “{v}”"
    elif k == "inurl":
        hit = v in doc["url"].lower()
        pos, why, ok = hit, f"Address lacks “{v}”", "address"
        neg_why = f"Address contains the excluded “{v}”"
    elif k == "intext":
        hit = _has(_words(doc["text"]), v)
        pos, why, ok = hit, f"Body text lacks “{v}”", "body text"
        neg_why = f"Body text contains the excluded “{v}”"
    elif k == "phrase":
        hay = _words(doc["title"] + " " + doc["text"] + " " + doc["url"].replace("-", " ").replace("/", " "))
        hit = _has(hay, v)
        noun = "word" if term.get("word") else "phrase"
        pos, why, ok = hit, f"Missing the {noun} “{v}”", "words" if term.get("word") else "phrase"
        neg_why = f"Contains the excluded {noun} “{v}”"
    elif k in ("after", "before"):
        limit = _day(v)
        if not limit:
            return True, "", ""
        hit = doc["date"] >= limit if k == "after" else doc["date"] < limit
        rel = "before" if k == "after" else "on or after"
        pos, why, ok = hit, f"Published {_nice_date(doc['date'])}, {rel} {_nice_date(limit)}", "date"
        neg_why = why
    elif k == "range":
        m = re.fullmatch(r"(\$?)(\d+(?:\.\d+)?)\.\.\$?(\d+(?:\.\d+)?)", v)
        if not m:
            return True, "", ""
        lo, hi, money = float(m.group(2)), float(m.group(3)), bool(m.group(1))
        nums = re.findall(r"(\$?)(\d+(?:\.\d+)?)", doc["title"] + " " + doc["text"])
        hit = any(lo <= float(n) <= hi for d, n in nums if d or not money)
        pos, why, ok = hit, f"No number between {m.group(1)}{m.group(2)} and {m.group(1)}{m.group(3)}", "number range"
        neg_why = why
    else:
        return True, "", ""
    if term["neg"]:
        return (not pos), neg_why, "exclusions"
    return pos, why, ok


def _join(items: list[str]) -> str:
    items = list(dict.fromkeys(items))
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def simulate(query: str) -> dict:
    """Run the dork against every sample document. Matches first, then the nearest misses."""
    query = (query or "").strip()
    tokens = explain(query)["tokens"] if query else []
    clauses, ignored = _clauses(tokens)
    query_words = [w for c in clauses for alt in c for t in alt if t["kind"] in ("phrase", "intitle", "inurl")
                   and not t["neg"] for w in t["value"].split() if len(w) > 2]
    rows = []
    for title, url, ftype, published, text, own_dork in DOCUMENTS:
        doc = {"title": title, "url": url, "type": ftype, "date": published, "text": text, "host": _host(url)}
        fails, oks = [], []
        for clause in clauses:
            best = None
            for alt in clause:
                results = [_test(term, doc) for term in alt]
                bad = [why for passed, why, _ in results if not passed]
                if not bad:
                    best = None
                    oks += [what for _, _, what in results if what]
                    break
                if best is None or len(bad) < len(best):
                    best = bad
            if best is not None:
                if len(clause) == 1:
                    fails.append(best[0])
                else:
                    fails.append("None of the OR choices match: " + " / ".join(" ".join(t["text"] for t in alt)
                                                                              for alt in clause))
        match = bool(clauses) and not fails
        if match:
            parts = [p for p in ("phrase", "words", "title", "site", "file type", "address", "body text", "date",
                                 "number range") if p in oks]
            verb = " all match" if len(parts) > 2 else " match" if len(parts) == 2 or parts[:1] == ["words"] else " matches"
            reason = (_join(parts).capitalize() + verb) if parts else "Every rule matches"
            if "exclusions" in oks:
                reason += ", and nothing excluded appears"
        else:
            reason = fails[0] if fails else "Write a dork to test it"
        shared = sum(1 for w in query_words if _has(_words(title + " " + url.replace("-", " ")), w))
        rows.append({"shared": shared, "dork": own_dork, "title": title, "url": url, "type": ftype, "type_label": TYPES.get(ftype, ftype.upper()),
                     "date": published, "date_label": _nice_date(published), "match": match, "reason": reason,
                     "fails": len(fails)})
    rows.sort(key=lambda r: (not r["match"], r["fails"], -r.pop("shared"), r["title"]))
    return {"collection": COLLECTION, "total": len(rows), "matched": sum(r["match"] for r in rows), "rows": rows,
            "ignored": list(dict.fromkeys(ignored)), "supported": SUPPORTED}
