"""Live Gate: decides whether a query may be opened in a real search engine.

The project brief asks for a signed scope or authorisation note before any live testing. DorkLab enforces it:

* A query that targets sites (site:) opens only when every site is a practice domain (example.com) or belongs to an
  engagement whose authorisation note is signed, that is still active and inside its testing window.
* A query without site: is an open-web search. It is allowed for research (books, games, tutorials, news), but it is
  blocked when it hunts for exposures on other people's sites: sensitive file types, open folders, login and admin
  pages, passwords, keys or error dumps. Those need a site: from the rules above.

Copying is always allowed; opening goes through the server route /go, which applies this check every time.
"""
from __future__ import annotations

import re

from utils.dorks import clean_domain, explain

PRACTICE_DOMAINS = ("example.com", "example.org", "example.net")   # reserved for documentation by RFC 2606

# Public content platforms. site: on these only narrows a normal search (films, books, games, code, discussions);
# it is not an assessment of the platform, so it is allowed like any research search, but exposure patterns still block.
RESEARCH_SITES = (
    # code and developer docs
    "github.com", "gitlab.com", "bitbucket.org", "codeberg.org", "stackoverflow.com", "stackexchange.com", "superuser.com",
    "serverfault.com", "askubuntu.com", "npmjs.com", "pypi.org", "readthedocs.io", "docs.python.org",
    "developer.mozilla.org", "dev.to", "medium.com", "hashnode.dev", "substack.com", "geeksforgeeks.org", "w3schools.com",
    "freecodecamp.org", "kaggle.com", "huggingface.co",
    # security learning
    "exploit-db.com", "owasp.org", "hackerone.com", "bugcrowd.com", "portswigger.net", "nvd.nist.gov", "cve.org",
    "mitre.org", "cisa.gov", "sans.org", "tryhackme.com", "hackthebox.com", "ctftime.org", "kali.org",
    # reference, study and papers
    "wikipedia.org", "wikimedia.org", "wiktionary.org", "britannica.com", "wikihow.com", "archive.org", "arxiv.org",
    "researchgate.net", "semanticscholar.org", "springer.com", "ieee.org", "acm.org", "nature.com", "ncbi.nlm.nih.gov",
    "coursera.org", "edx.org", "khanacademy.org", "nptel.ac.in", "swayam.gov.in", "quora.com", "reddit.com",
    # books, films, shows, music, games, comics, food
    "goodreads.com", "openlibrary.org", "gutenberg.org", "imdb.com", "rottentomatoes.com", "letterboxd.com",
    "metacritic.com", "themoviedb.org", "justwatch.com", "myanimelist.net", "anilist.co", "youtube.com", "twitch.tv",
    "kick.com", "genius.com", "last.fm", "bandcamp.com", "soundcloud.com", "fandom.com", "steamcommunity.com",
    "store.steampowered.com", "ign.com", "gamespot.com", "polygon.com", "pcgamer.com", "rockstargames.com",
    "speedrun.com", "nexusmods.com", "marvel.com", "dc.com", "allrecipes.com", "bbcgoodfood.com",
    # news
    "bbc.com", "bbc.co.uk", "reuters.com", "apnews.com", "theguardian.com", "thehindu.com", "indianexpress.com",
    "ndtv.com", "theverge.com", "wired.com", "techcrunch.com", "arstechnica.com",
)


def _bare(domain: str) -> str:
    return domain[2:] if domain.startswith("*.") else domain


def matches(domain: str, root: str) -> bool:
    """True when domain is root itself or one of its subdomains (www.a.com matches a.com; xa.com does not)."""
    d = _bare(domain)
    return d == root or d.endswith("." + root)


def is_practice(domain: str) -> bool:
    d = _bare(domain)
    return any(matches(d, p) for p in PRACTICE_DOMAINS)


def is_research_site(domain: str) -> bool:
    d = _bare(domain)
    return any(matches(d, r) for r in RESEARCH_SITES)


def sites_in(dork: str) -> list[str]:
    """Domains targeted by site: operators (excluded -site: values are ignored)."""
    out = []
    for t in explain(dork)["tokens"]:
        if t.get("operator") == "site" and t["kind"] == "operator":
            d = clean_domain(t["value"])
            out.append(d or t["value"].lower())
    return out


# Patterns that turn an open-web search into an exposure hunt on other people's sites.
SENSITIVE_EXT = {"env", "sql", "bak", "old", "log", "ini", "conf", "cfg", "yml", "yaml", "key", "pem", "ppk", "p12", "pfx",
                 "dump", "db", "mdb", "sqlite", "sqlite3", "backup", "swp", "git", "config", "csv", "xls", "xlsx", "json",
                 "xml", "txt", "zip", "rar", "tar", "gz", "7z", "kdbx", "ovpn", "rdp"}
SENSITIVE_TITLE = ("index of", "login", "log in", "sign in", "admin", "dashboard", "phpinfo", "webcam", "camera",
                   "control panel", "phpmyadmin", "parent directory")
SENSITIVE_URL = ("admin", "login", ".git", ".env", "wp-", "phpmyadmin", "backup", "config", "passwd", "password",
                 "upload", "cgi-bin", "setup", "install", ".svn", "phpinfo", "/etc")
SENSITIVE_TEXT = ("password", "passwd", "api key", "api_key", "apikey", "secret", "stack trace", "insert into",
                  "confidential", "private key", "sql syntax", "warning: mysql", "index of", "internal use only")
SENSITIVE_WORDS = ("index of", "id_rsa", "id_ed25519", "private key", "api_key", "apikey", "db_password", "wp-config",
                   "insert into", "phpinfo", "begin rsa", "aws_access_key", "internal use only", "not for distribution",
                   "confidential", "parent directory")


def exposure_signature(dork: str) -> str:
    """The first part of a query that looks for exposed data, or '' when it is an ordinary search."""
    for t in explain(dork)["tokens"]:
        op, value = t.get("operator", ""), (t.get("value") or "").lower()
        if t["kind"] != "operator":
            continue
        if op in ("filetype", "ext") and value in SENSITIVE_EXT:
            return f"{op}:{value}"
        if op in ("intitle", "allintitle") and any(x in value for x in SENSITIVE_TITLE):
            return f"{op}:{value}"
        if op in ("inurl", "allinurl") and any(x in value for x in SENSITIVE_URL):
            return f"{op}:{value}"
        if op in ("intext", "allintext") and any(x in value for x in SENSITIVE_TEXT):
            return f"{op}:{value}"
    low = dork.lower()
    return next((w for w in SENSITIVE_WORDS if w in low), "")


def check(dork: str, engagements) -> dict:
    """Return {ok, level, title, detail, engagement_id}. level: practice | authorised | blocked | unscoped | empty."""
    dork = (dork or "").strip()
    if not dork:
        return {"ok": False, "level": "empty", "title": "Nothing to search", "detail": "", "engagement_id": None}
    sites = sites_in(dork)
    if not sites:
        hit = exposure_signature(dork)
        if hit:
            return {"ok": False, "level": "unscoped", "title": "Blocked: open-web exposure search",
                    "detail": f"'{hit}' looks for exposed data on other people's websites. Add site: with example.com "
                              "to practise, or a domain from a signed engagement.", "engagement_id": None}
        return {"ok": True, "level": "research", "title": "Open web: research search",
                "detail": "No target site and no exposure patterns, so this is an ordinary search for information.",
                "engagement_id": None}
    cleared = None
    research = [x for x in sites if is_research_site(x)]
    if research:
        hit = exposure_signature(dork)
        if hit:
            return {"ok": False, "level": "blocked", "title": f"Blocked: exposure search on {research[0]}",
                    "detail": f"'{hit}' hunts for exposed data. Public platforms may be searched for information only.",
                    "engagement_id": None}
    for site in sites:
        if is_research_site(site):
            continue
        owners = [e for e in engagements if any(matches(site, root) for root in e.domains)]
        owner = next((e for e in owners if e.is_live), owners[0] if owners else None)   # prefer a cleared one
        if is_practice(site):          # always allowed; filed under a live engagement if one covers it
            if owner is not None and owner.is_live:
                cleared = owner
            continue
        if owner is None:
            return {"ok": False, "level": "blocked", "title": f"Blocked: {site} is not in any engagement",
                    "detail": f"{site} is not a public research platform, so it counts as a target. Sign an engagement "
                              "for it first, or remove site: to run an ordinary open-web search.",
                    "engagement_id": None}
        if not owner.is_live:
            return {"ok": False, "level": "blocked", "title": f"Blocked: {owner.gate_reason.lower()}",
                    "detail": f"{site} belongs to the engagement '{owner.name}'. Fix this on the engagement page.",
                    "engagement_id": owner.id}
        cleared = owner
    if cleared:
        return {"ok": True, "level": "authorised", "title": f"Authorised: {cleared.name}",
                "detail": f"Signed by {cleared.authorised_by} on {cleared.signed_on:%d %b %Y}.",
                "engagement_id": cleared.id}
    if research and all(is_research_site(x) for x in sites):
        return {"ok": True, "level": "research", "title": f"Research: {research[0]}",
                "detail": "A public platform searched for information, not a target being assessed.", "engagement_id": None}
    return {"ok": True, "level": "practice", "title": "Practice domain",
            "detail": "example.com is reserved for learning, so live search is always allowed.", "engagement_id": None}


def retarget(dork: str, domain: str) -> str:
    """Swap the placeholder example.com in a playbook dork for a real (authorised) domain."""
    return re.sub(r"site:(\*\.)?example\.com\b", lambda m: f"site:{m.group(1) or ''}{domain}", dork)
