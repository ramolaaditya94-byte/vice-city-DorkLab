"""Query logic: clean the form fields, build a correctly quoted dork, and explain or check any dork.

Nothing here sends traffic anywhere. The panel only builds query strings and search-engine links.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import quote_plus, urlparse

MAX_FIELD = 190            # longest value accepted in one field
GOOGLE_WORD_LIMIT = 32     # Google ignores words after the 32nd

# Characters removed from free-text fields: they break quoting or are never needed in a query.
_UNSAFE = re.compile(r'[<>"`{}\\|^\[\]]')
_SPACES = re.compile(r"\s+")
_LABEL = r"(?!-)[a-z0-9-]{1,63}(?<!-)"
_DOMAIN = re.compile(rf"^(?:\*\.)?{_LABEL}(?:\.{_LABEL})*\.[a-z]{{2,63}}$")
_FILETYPE = re.compile(r"^[a-z0-9]{1,8}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# What each operator does, shown in the builder and used by the explainer.
OPERATOR_NOTES = {
    "site": ("Limits results to one domain or subdomain.",
             "Check what your own domain exposes: site:yourcompany.com"),
    "filetype": ("Returns only files of one type, such as pdf, xlsx or env.",
                 "Documents and config files are often published by mistake. Remove them or block indexing."),
    "ext": ("Same as filetype: (also understood by Bing).",
            "Treat it exactly like filetype:."),
    "intitle": ("The words must appear in the page title.",
                "Default titles such as 'Index of' or 'Login' reveal software and open folders."),
    "allintitle": ("Every following word must appear in the title.", "Use for precise title matches."),
    "inurl": ("The text must appear in the page address (URL).",
              "Paths like /admin or /backup in URLs show where sensitive pages live."),
    "allinurl": ("Every following word must appear in the URL.", "Use for precise URL matches."),
    "intext": ("The words must appear in the page body.",
               "Error messages and keywords in page text can leak internal details."),
    "allintext": ("Every following word must appear in the page body.", "Use for precise text matches."),
    "after": ("Only pages dated after this day (YYYY-MM-DD).", "Find recently published exposure first."),
    "before": ("Only pages dated before this day (YYYY-MM-DD).", "Find old pages that are still indexed."),
    "cache": ("Retired by Google in 2024; no longer works.", "Remove it from the query."),
    "related": ("Mostly retired; results are unreliable.", "Prefer site: and keywords."),
    "link": ("Retired by Google; no longer works.", "Remove it from the query."),
}
SUPPORTED = {"site", "filetype", "ext", "intitle", "allintitle", "inurl", "allinurl", "intext", "allintext",
             "after", "before"}
RETIRED = {"cache", "related", "link", "info", "inanchor", "daterange"}

FILETYPE_HINTS = {
    "pdf": "PDF documents", "doc": "Word documents", "docx": "Word documents", "xls": "Excel sheets",
    "xlsx": "Excel sheets", "csv": "CSV data files", "ppt": "PowerPoint files", "pptx": "PowerPoint files",
    "txt": "Plain text files", "log": "Log files", "sql": "Database dump files", "bak": "Backup files",
    "env": "Environment files (often hold passwords and API keys)", "ini": "Configuration files",
    "conf": "Configuration files", "cfg": "Configuration files", "yml": "YAML configuration files",
    "yaml": "YAML configuration files", "json": "JSON data files", "xml": "XML data files",
    "zip": "Compressed archives", "old": "Old copies of files",
}


# ---- cleaning ---------------------------------------------------------------
def clean_text(value, limit: int = MAX_FIELD) -> str:
    """Trim, drop unsafe characters, collapse spaces and cap the length."""
    if not value:
        return ""
    text = _UNSAFE.sub(" ", str(value))
    text = _SPACES.sub(" ", text).strip()
    return text[:limit].strip()


def clean_domain(value) -> str:
    """Accept 'example.com', 'www.example.com', '*.example.com' or a full URL; return the host or ''."""
    if not value:
        return ""
    raw = str(value).strip().lower()
    if "://" in raw or raw.startswith("//"):
        raw = urlparse(raw if "://" in raw else "http:" + raw).hostname or ""
    else:
        raw = raw.split("/")[0]
    raw = raw.split(":")[0].strip(".")          # drop a port such as :8080
    return raw if _DOMAIN.match(raw) else ""


def clean_filetype(value) -> str:
    """'PDF', '.pdf' and ' pdf ' all become 'pdf'. Anything that tries to add an operator is rejected."""
    if not value:
        return ""
    ft = str(value).strip().lower().lstrip(".")
    return ft if _FILETYPE.match(ft) else ""


def clean_date(value) -> str:
    if not value or not _DATE.match(str(value).strip()):
        return ""
    try:
        return date.fromisoformat(str(value).strip()).isoformat()
    except ValueError:
        return ""


def _quote(text: str) -> str:
    return f'"{text}"' if " " in text else text


def _words(value) -> list[str]:
    """Split a comma or space separated list; drop anything that looks like an operator (contains ':')."""
    out = []
    for part in re.split(r"[,\s]+", clean_text(value)):
        part = part.strip().lstrip("-")
        if part and ":" not in part and part.upper() != "OR":
            out.append(part)
    return out


# ---- building ---------------------------------------------------------------
@dataclass
class BuildResult:
    query: str
    operators: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"query": self.query, "operators": self.operators, "warnings": self.warnings,
                "explanation": explain(self.query)["tokens"] if self.query else []}


MAX_ITEMS = 10            # values per field
_NUMRANGE = re.compile(r"^(\$?)(\d+(?:\.\d+)?)\s*(?:\.\.|-|to)\s*\$?(\d+(?:\.\d+)?)$", re.I)
TEXT_OPERATORS = ("intitle", "inurl", "intext")


def _items(value, split_spaces: bool = False) -> list[str]:
    """A field may hold one value, a comma separated list, or a real list (several chips in the Studio)."""
    if value is None:
        return []
    raw = value if isinstance(value, (list, tuple)) else re.split(r"[,\n]+", str(value))
    out = []
    for item in raw:
        pieces = re.split(r"\s+", str(item)) if split_spaces else [item]
        for piece in pieces:
            piece = clean_text(piece)
            if piece and piece not in out:
                out.append(piece)
    return out[:MAX_ITEMS]


def _group(parts: list[str], any_mode: bool = True) -> str:
    """One part as is; several joined with OR in brackets (any) or side by side (all)."""
    if len(parts) == 1:
        return parts[0]
    return "(" + " OR ".join(parts) + ")" if any_mode else " ".join(parts)


def build_query(data: dict) -> BuildResult:
    """Turn the Studio fields into one correctly spaced, quoted and grouped query.

    Every field accepts several values: sites and file types are joined with OR; title, URL and text words can match
    all (AND) or any (OR); phrases are all required. Sites and file types can also be excluded.
    """
    parts: list[str] = []
    ops: list[str] = []
    warnings: list[str] = []

    def use(op: str) -> None:
        if op not in ops:
            ops.append(op)

    # sites to search (OR) and sites to leave out
    good, bad = [], []
    for v in _items(data.get("site"), split_spaces=True):
        d = clean_domain(v)
        (good if d else bad).append(d or v)
    if good:
        parts.append(_group([f"site:{d}" for d in dict.fromkeys(good)]))
        use("site")
    excluded_sites = []
    for v in _items(data.get("exclude_site"), split_spaces=True):
        d = clean_domain(v)
        (excluded_sites if d else bad).append(d or v)
    parts.extend(f"-site:{d}" for d in dict.fromkeys(excluded_sites))
    if bad:
        warnings.append(f"Not a valid domain, ignored: {', '.join(b[:40] for b in bad[:3])}.")

    # file types (OR) and file types to leave out
    fts, bad_ft = [], []
    for v in _items(data.get("filetype"), split_spaces=True):
        ft = clean_filetype(v)
        (fts if ft else bad_ft).append(ft or v)
    if fts:
        parts.append(_group([f"filetype:{f}" for f in dict.fromkeys(fts)]))
        use("filetype")
    for v in _items(data.get("exclude_filetype"), split_spaces=True):
        ft = clean_filetype(v)
        if ft:
            parts.append(f"-filetype:{ft}")
        else:
            bad_ft.append(v)
    if bad_ft:
        warnings.append(f"Not a valid file type (letters and digits only), ignored: {', '.join(bad_ft[:3])}.")

    # words in the title, the address or the page text
    for name in TEXT_OPERATORS:
        values = _items(data.get(name))
        if not values:
            continue
        any_mode = data.get(f"{name}_mode") == "any"
        parts.append(_group([f"{name}:{_quote(v)}" for v in values], any_mode))
        use(name)
        if name == "inurl":
            for v in values:
                if " " in v:
                    warnings.append(f"Web addresses have no spaces, so inurl:\"{v}\" rarely matches. "
                                    f"Try inurl:{v.replace(' ', '-')} or a single word.")

    # exact phrases (all required), keywords, alternatives and exclusions
    parts.extend(f'"{p}"' for p in _items(data.get("exact_phrase")))
    parts.extend(_words(data.get("all_words")))
    any_words = _words(data.get("any_words"))
    if any_words:
        parts.append(_group(any_words))
    raw_excl = data.get("exclude_words") or ""
    if ":" in str(raw_excl):
        warnings.append("Operators are not allowed in 'Exclude words'; those entries were removed.")
    parts.extend(f"-{w}" for w in _words(raw_excl))

    # number range such as 100..500
    raw_range = clean_text(data.get("numrange"))
    if raw_range:
        m = _NUMRANGE.match(raw_range)
        if m:
            cur = m.group(1)
            parts.append(f"{cur}{m.group(2)}..{cur}{m.group(3)}")
        else:
            warnings.append(f"'{raw_range[:30]}' is not a number range. Use two numbers, like 100..500.")

    for name in ("after", "before"):
        d = clean_date(data.get(name))
        if d:
            parts.append(f"{name}:{d}")
            use(name)
        elif data.get(name):
            warnings.append(f"'{data.get(name)}' is not a valid date for {name}:.")
    after, before = clean_date(data.get("after")), clean_date(data.get("before"))
    if after and before and after > before:
        warnings.append("The 'after' date is later than the 'before' date, so no page can match.")

    query = " ".join(parts)
    if len(query.split()) > GOOGLE_WORD_LIMIT:
        warnings.append(f"Google only reads the first {GOOGLE_WORD_LIMIT} words of a query.")
    return BuildResult(query=query, operators=ops, warnings=warnings)


def parse_dork(dork: str) -> dict:
    """Turn a written dork back into Studio fields. 'exact' is False when the fields cannot hold every part
    (for example an excluded phrase), so the Studio opens it in the free-writing editor instead."""
    fields: dict = {k: [] for k in ("site", "exclude_site", "filetype", "exclude_filetype", "intitle", "inurl",
                                    "intext", "exact_phrase")}
    fields.update({"all_words": [], "any_words": [], "exclude_words": [], "numrange": "", "after": "", "before": ""})
    modes, group, in_group, lossy = {}, [], False, False

    def flush_group():
        ops_in = {t.get("operator") for t in group if t["kind"] == "operator"}
        for t in group:
            if t["kind"] == "operator":
                op = "filetype" if t["operator"] == "ext" else t["operator"]
                if op in fields and isinstance(fields[op], list):
                    fields[op].append(t["value"])
                    if op in TEXT_OPERATORS and len([g for g in group if g.get("operator") == t["operator"]]) > 1:
                        modes[f"{op}_mode"] = "any"
            elif t["kind"] == "word":
                fields["any_words"].append(t["value"])
        return ops_in

    for t in explain(dork)["tokens"]:
        kind, op = t["kind"], t.get("operator", "")
        if kind == "group":
            if t["text"] == "(":
                in_group, group = True, []
            else:
                flush_group()
                in_group = False
            continue
        if kind == "or":
            continue
        if in_group:
            group.append(t)
            continue
        if kind == "operator":
            op = "filetype" if op == "ext" else op
            if op in ("after", "before"):
                fields[op] = t["value"]
            elif op in fields and isinstance(fields[op], list):
                fields[op].append(t["value"])
            else:
                lossy = True
        elif kind == "exclude-op":
            target = {"site": "exclude_site", "filetype": "exclude_filetype", "ext": "exclude_filetype"}.get(op)
            if target:
                fields[target].append(t["value"])
            else:
                lossy = True
        elif kind == "phrase":
            fields["exact_phrase"].append(t["value"])
        elif kind == "exclude":
            if " " in t["value"]:
                lossy = True
            else:
                fields["exclude_words"].append(t["value"])
        elif kind == "range":
            fields["numrange"] = t["text"]
        elif kind == "word":
            fields["all_words"].append(t["value"])
        else:
            lossy = True
    out = {k: (", ".join(v) if isinstance(v, list) and k not in ("all_words", "any_words", "exclude_words")
               else " ".join(v) if isinstance(v, list) else v) for k, v in fields.items()}
    out.update(modes)
    rebuilt = build_query(out).query

    def norm(q):
        found = re.findall(r'-?[a-z]+:"[^"]*"|-?"[^"]*"|-?[^\s()"]+', q.lower())
        return sorted(re.sub(r':"([^" ]*)"$', r":\1", x) for x in found if x != "or")
    return {"fields": out, "query": rebuilt, "exact": not lossy and norm(rebuilt) == norm(dork)}


# ---- explaining and checking any dork --------------------------------------
_TOKEN = re.compile(r'(-?)([a-zA-Z]+):("[^"]*"|[^\s()]+)|(-?)"([^"]*)"|(\()|(\))|(-?)([^\s()]+)')


def explain(query: str) -> dict:
    """Split a dork into parts, explain each part, and list problems (a small linter)."""
    query = (query or "").strip()
    tokens: list[dict] = []
    issues: list[str] = []
    if not query:
        return {"tokens": tokens, "issues": ["The query is empty."], "operators": []}
    if query.count('"') % 2:
        issues.append("Unbalanced quotation marks: a phrase is opened but never closed.")
    if query.count("(") != query.count(")"):
        issues.append("Unbalanced brackets around an OR group.")

    ops_seen: list[str] = []
    for m in _TOKEN.finditer(query):
        neg_op, op, val, neg_ph, phrase, lpar, rpar, neg_w, word = m.groups()
        if op:
            op_l = op.lower()
            value = val.strip('"')
            if op_l in RETIRED:
                kind, note = "retired", OPERATOR_NOTES.get(op_l, ("This operator is retired.", ""))[0]
                issues.append(f"'{op_l}:' no longer works on Google; remove it.")
            elif op_l in SUPPORTED:
                kind, note = "operator", OPERATOR_NOTES[op_l][0]
                ops_seen.append(op_l)
                if op_l in ("filetype", "ext") and value.lower() in FILETYPE_HINTS:
                    note += f" Here: {FILETYPE_HINTS[value.lower()]}."
                if op_l in ("after", "before") and not clean_date(value):
                    issues.append(f"'{op_l}:{value}' needs a date in YYYY-MM-DD form.")
            else:
                kind, note = "unknown", f"'{op_l}:' is not a recognised operator, so Google treats it as a plain word."
                issues.append(f"Unknown operator '{op_l}:'.")
            if not value:
                issues.append(f"'{op_l}:' has no value after it.")
            tokens.append({"text": m.group(0), "kind": "exclude-op" if neg_op else kind, "operator": op_l,
                           "value": value, "note": ("Excludes pages that match: " if neg_op else "") + note})
        elif phrase is not None:
            tokens.append({"text": m.group(0), "kind": "exclude" if neg_ph else "phrase", "value": phrase,
                           "note": ("Pages containing this exact phrase are excluded." if neg_ph
                                    else "Matches this exact phrase, word for word.")})
        elif lpar or rpar:
            tokens.append({"text": m.group(0), "kind": "group", "value": "", "note": "Groups alternatives joined by OR."})
        elif word:
            if word == "OR" or word == "|":
                tokens.append({"text": word, "kind": "or", "value": "", "note": "Either side may match (OR must be in capitals)."})
            elif word.lower() == "or" and not neg_w:
                tokens.append({"text": word, "kind": "word", "value": word,
                               "note": "Lower-case 'or' is a normal word; write OR in capitals."})
                issues.append("Write OR in capital letters, otherwise it is searched as a word.")
            elif re.fullmatch(r"\$?\d+(\.\d+)?\.\.\$?\d+(\.\d+)?", word) and not neg_w:
                tokens.append({"text": word, "kind": "range", "value": word,
                               "note": "Number range: matches any number between the two values, such as prices or years."})
            elif word == "*":
                tokens.append({"text": word, "kind": "word", "value": word,
                               "note": "Wildcard: stands for any word, most useful inside a phrase."})
            else:
                tokens.append({"text": m.group(0), "kind": "exclude" if neg_w else "word", "value": word,
                               "note": "Pages containing this word are excluded." if neg_w else "A normal search keyword."})

    sites = [t["value"] for t in tokens if t.get("operator") == "site" and t["kind"] == "operator"]
    if len(sites) > 1 and " OR " not in query:
        issues.append("More than one site: without OR means a page must be on every site at once, so nothing matches.")
    if len(query.split()) > GOOGLE_WORD_LIMIT:
        issues.append(f"Longer than {GOOGLE_WORD_LIMIT} words; Google ignores the rest.")
    return {"tokens": tokens, "issues": list(dict.fromkeys(issues)), "operators": sorted(set(ops_seen))}


def operators_in(query: str) -> str:
    """Comma-separated operator names used in a query, stored in history.operators."""
    return ",".join(explain(query)["operators"])


# ---- other search engines ---------------------------------------------------
def to_bing(query: str) -> str:
    """Bing understands most operators; it reads filetype: and ext: but ignores after:/before:."""
    return re.sub(r"\s?(after|before):\S+", "", query).strip()


def to_ddg(query: str) -> str:
    """DuckDuckGo supports site:, filetype:, intitle: and inurl:; drop the rest's operator prefix."""
    q = re.sub(r"\s?(after|before):\S+", "", query)
    return re.sub(r"\bintext:", "", q).strip()


ENGINES = {"google": "Google", "bing": "Bing", "ddg": "DuckDuckGo", "youtube": "YouTube"}


def plain_words(query: str) -> str:
    """What an ordinary person would type for the same idea: the values without any operator.
    The Studio's Compare button opens this next to the dork to show what the operators add."""
    words: list[str] = []
    for t in explain(query)["tokens"]:
        kind, op, value = t["kind"], t.get("operator", ""), t.get("value", "")
        if kind in ("exclude", "exclude-op", "group", "or", "retired", "unknown") or op in ("after", "before"):
            continue
        if op == "site":
            value = value.lstrip("*.").rsplit(".", 1)[0].replace("www.", "")
        words.extend(value.replace("-", " ").split())
    return " ".join(dict.fromkeys(w for w in words if w)).strip()


def to_youtube(query: str) -> str:
    """YouTube understands intitle:, allintitle:, "exact phrases" and -word. Other operators are dropped."""
    q = re.sub(r"(?<![\w-])-?(?!(?:all)?intitle:)[a-zA-Z]+:(\"[^\"]*\"|\S+)", " ", query)
    q = re.sub(r"[()]|\bOR\b", " ", q)
    return re.sub(r"\s+", " ", q).strip()


def search_url(dork: str, engine: str = "google") -> str:
    """The search-results address for one engine. Operators an engine does not support are dropped."""
    if engine == "bing":
        return "https://www.bing.com/search?q=" + quote_plus(to_bing(dork))
    if engine == "ddg":
        return "https://duckduckgo.com/?q=" + quote_plus(to_ddg(dork))
    if engine == "youtube":
        return "https://www.youtube.com/results?search_query=" + quote_plus(to_youtube(dork))
    return "https://www.google.com/search?q=" + quote_plus(dork)
