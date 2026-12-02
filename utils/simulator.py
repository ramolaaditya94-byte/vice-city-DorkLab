"""Test on sample documents: runs a dork against a small, fictional document collection, entirely offline.

Every document is invented. The domains end in .example.org or are example.com, which RFC 2606 reserves for
documentation, so no real site is described or searched. The point is to let anyone change one rule and watch the
result change: remove after: and the 2021 handbook comes back; add filetype:pdf and the web page drops out.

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

# (title, url, file type, published, text). All fictional.
DOCUMENTS = [
    ("Student Handbook 2024", "https://northfield.example.org/docs/student-handbook-2024.pdf", "pdf", "2024-02-12",
     "The student handbook for the 2024 session covers attendance, exams, fees and campus rules."),
    ("Student Handbook 2021", "https://northfield.example.org/docs/student-handbook-2021.pdf", "pdf", "2021-07-30",
     "The student handbook for the 2021 session covers attendance, exams, fees and campus rules."),
    ("Student Handbook 2024", "https://northfield.example.org/student-handbook-2024.html", "html", "2024-02-12",
     "Read the student handbook online: attendance, exams, fees and campus rules for 2024."),
    ("Admissions Guide 2024", "https://northfield.example.org/docs/admissions-guide-2024.pdf", "pdf", "2024-01-15",
     "How new students apply: eligibility, documents, interview dates and the $120 application fee."),
    ("Fee Structure 2025", "https://northfield.example.org/docs/fee-structure-2025.xlsx", "xlsx", "2025-03-01",
     "Tuition and hostel fees by course. Hostel rooms cost $450 to $900 per term."),
    ("Exam Timetable 2025", "https://northfield.example.org/exams/timetable-2025.pdf", "pdf", "2025-04-10",
     "End-semester exam timetable for BCA, BBA and B.Com, May 2025."),
    ("Exam Timetable 2023", "https://northfield.example.org/exams/timetable-2023.docx", "docx", "2023-04-05",
     "End-semester exam timetable for BCA, BBA and B.Com, May 2023."),
    ("BCA Computer Lab Manual 2024", "https://northfield.example.org/labs/bca-lab-manual-2024.pdf", "pdf", "2024-07-01",
     "Practicals in Python, SQL and web development for BCA students."),
    ("Library Rules", "https://library.northfield.example.org/rules.pdf", "pdf", "2022-09-01",
     "Borrowing rules for students and staff. Late returns are fined $2 per day."),
    ("E-Resources Guide 2024", "https://library.northfield.example.org/e-resources-guide-2024.pdf", "pdf", "2024-08-20",
     "How students reach online journals, e-books and research databases from home."),
    ("Google Dorking Workshop", "https://northfield.example.org/events/dorking-workshop-2025.html", "html", "2025-02-20",
     "Cyber Security Club workshop on ethical OSINT with site:, filetype: and intitle:."),
    ("Google Dorking Cheat Sheet", "https://northfield.example.org/events/dorking-cheat-sheet.pdf", "pdf", "2025-02-20",
     "A one-page cheat sheet of search operators handed out at the club workshop."),
    ("Placement Report 2024", "https://northfield.example.org/placements/placement-report-2024.pdf", "pdf", "2024-11-30",
     "Campus placements for 2024: recruiters, roles and packages by course."),
    ("Riverside University Student Handbook 2024", "https://riverside.example.org/handbook-2024.pdf", "pdf", "2024-03-02",
     "The Riverside student handbook: attendance, exams and fees for 2024."),
    ("Riverside Admissions 2025", "https://riverside.example.org/admissions-2025.html", "html", "2025-01-10",
     "Admissions for 2025 at Riverside University: courses, dates and fees."),
    ("Index of /backup", "https://example.com/backup/", "html", "2024-05-05",
     "Index of /backup. Parent Directory. db-2024.sql site-old.zip"),
    ("config", "https://example.com/.env", "env", "2024-05-05",
     "APP_NAME=practice DB_PASSWORD=not-a-real-password"),
    ("Staff Portal Login", "https://example.com/admin/login.php", "html", "2023-10-10",
     "Sign in to the staff portal with your username and password."),
    ("Budget 2024", "https://example.com/files/budget-2024.xlsx", "xlsx", "2024-01-20",
     "Confidential. Internal use only. Department budget for 2024."),
]

COLLECTION = "Northfield College (fictional), plus practice files on example.com"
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
    for title, url, ftype, published, text in DOCUMENTS:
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
        rows.append({"shared": shared, "title": title, "url": url, "type": ftype, "type_label": TYPES.get(ftype, ftype.upper()),
                     "date": published, "date_label": _nice_date(published), "match": match, "reason": reason,
                     "fails": len(fails)})
    rows.sort(key=lambda r: (not r["match"], r["fails"], -r.pop("shared"), r["title"]))
    return {"collection": COLLECTION, "total": len(rows), "matched": sum(r["match"] for r in rows), "rows": rows,
            "ignored": list(dict.fromkeys(ignored)), "supported": SUPPORTED}
