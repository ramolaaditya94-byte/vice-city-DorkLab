"""DorkLab AI chat (Developer mode).

Talk to it normally. It replies, and when you ask for a search it builds ready-to-use suggestions:
    * a Google suggestion as Query Studio fields (so "Apply" fills the Studio and "Open" runs it), and/or
    * a YouTube suggestion as plain search words.

With AI_API_KEY set, Gemini writes the reply and the suggestions as strict JSON. Gemini's output is never trusted as
a query: every field goes through build_query() like form input. Without a key, or if Gemini fails, a built-in engine
answers: greetings, a small knowledge base about dorking, pasted dorks, exposure checks on your target, and topic
searches for books, films, streamers, games and anything else.
"""
from __future__ import annotations

import json
import re

from utils.dorks import OPERATOR_NOTES, build_query, clean_domain, explain
from utils.gate import RESEARCH_SITES
from utils.planner import CATEGORIES, FIELDS, builtin_plan, call_gemini

FIELDS_ALL = FIELDS + ("all_words",)

# Ready-made questions shown as buttons. The two marked * answer with example queries.
STARTERS = [
    "What is Google dorking?",
    "Is Google dorking legal?",
    "What do site:, filetype: and intitle: do?",
    "Show example dorks for finding PDF reports",                    # *
    "Show example dorks to check my own site for open folders",      # *
    "How do I protect my website from dorking?",
    "What is the Live Gate?",
]

GREETINGS = {"hi", "hey", "hello", "hii", "heyy", "yo", "sup", "hola", "namaste", "good morning", "good evening",
             "good afternoon", "hey there", "hi there", "hello there", "wassup", "whats up", "what's up"}
THANKS = {"thanks", "thank you", "thx", "ty", "thanks a lot", "thank u", "nice", "great", "cool", "ok", "okay", "ok thanks"}
PIRACY = ("free download", "download free", "torrent", "pirate", "pirated", "crack", "cracked", "watch free",
          "full movie free", "123movies", "fmovies", "mkv", "mp4", "pdf download", "free pdf", "pdf free", "epub",
          "full pdf", "keygen", "repack")
FILLER = set("""i im i'm want wanna need show me find search look looking for get give gimme some any please pls plz
the a an on in at of to about related regarding stuff things thing info information results result query queries
dork dorks make create build can you could would bro hey hi hello like something tell me my just also and or with
google youtube yt video videos channel please kindly search engine on via using guides tutorials courses""".split())
TYPES = {
    "article": ("article", "articles", "blog", "blogs", "essay", "essays", "news", "story", "stories", "post", "posts",
                "writeup", "write-up", "read", "reading"),
    "paper": ("paper", "papers", "research", "study", "studies", "thesis", "journal"),
    "comics": ("comic", "comics", "superhero", "superheroes", "marvel", "dc"),
    "book": ("book", "books", "novel", "novels", "author"),
    "recipe": ("recipe", "recipes", "cook", "cooking", "dish", "dishes"),
    "review": ("review", "reviews", "unboxing", "specs", "specifications", "worth"),
    "movie": ("movie", "movies", "film", "films", "series", "tv show", "anime", "episode", "season"),
    "streamer": ("streamer", "streamers", "youtuber", "twitch", "stream", "streams", "creator"),
    "game": ("game", "games", "gaming", "gameplay", "walkthrough"),
    "music": ("song", "songs", "album", "music", "singer", "band", "lyrics"),
}
# Real dorks for each kind of topic: (label, Studio fields). {t} is the topic, {y} this year.
DORK_RECIPES = {
    "dorking": [("GitHub projects", {"site": "github.com", "exact_phrase": "{t}", "any_words": "panel tool dashboard"}),
                ("Google Hacking Database", {"site": "exploit-db.com", "intitle": "google hacking"}),
                ("Reddit discussions", {"site": "reddit.com", "exact_phrase": "{t}"}),
                ("PDF guides", {"filetype": "pdf", "exact_phrase": "{t}", "any_words": "guide cheatsheet tutorial"})],
    "book": [("Goodreads page", {"site": "goodreads.com", "intitle": "{t}"}),
             ("Reddit reviews", {"site": "reddit.com", "exact_phrase": "{t}", "any_words": "review summary thoughts"}),
             ("Open Library", {"site": "openlibrary.org", "exact_phrase": "{t}"})],
    "movie": [("IMDb page", {"site": "imdb.com", "intitle": "{t}"}),
              ("Rotten Tomatoes", {"site": "rottentomatoes.com", "exact_phrase": "{t}"}),
              ("Reddit explained", {"site": "reddit.com", "exact_phrase": "{t}", "any_words": "explained ending theory"})],
    "streamer": [("Twitch channel", {"site": "twitch.tv", "exact_phrase": "{t}"}),
                 ("Reddit community", {"site": "reddit.com", "exact_phrase": "{t}", "any_words": "clip stream highlights"}),
                 ("Fandom wiki", {"site": "fandom.com", "exact_phrase": "{t}"})],
    "game": [("Fandom wiki", {"site": "fandom.com", "exact_phrase": "{t}", "any_words": "guide walkthrough wiki"}),
             ("Reddit tips", {"site": "reddit.com", "exact_phrase": "{t}", "any_words": "tips build guide"}),
             ("Steam guides", {"site": "steamcommunity.com", "exact_phrase": "{t}", "any_words": "guide"})],
    "music": [("Genius lyrics", {"site": "genius.com", "exact_phrase": "{t}"}),
              ("Reddit fans", {"site": "reddit.com", "exact_phrase": "{t}", "any_words": "album song best"}),
              ("Wikipedia", {"site": "wikipedia.org", "intitle": "{t}"})],
    "learn": [("PDF guides", {"filetype": "pdf", "exact_phrase": "{t}", "any_words": "guide tutorial cheatsheet"}),
              ("GitHub resources", {"site": "github.com", "exact_phrase": "{t}", "any_words": "awesome resources tutorial"}),
              ("Reddit advice", {"site": "reddit.com", "exact_phrase": "{t}", "any_words": "learn beginner resources"})],
    "article": [("Wikipedia article", {"site": "wikipedia.org", "intitle": "{t}"}),
                ("Medium articles", {"site": "medium.com", "exact_phrase": "{t}"}),
                ("News articles this year", {"exact_phrase": "{t}", "any_words": "article analysis feature",
                                             "after": "{y}-01-01"})],
    "paper": [("Research PDFs", {"filetype": "pdf", "exact_phrase": "{t}", "any_words": "paper study research"}),
              ("arXiv papers", {"site": "arxiv.org", "exact_phrase": "{t}"}),
              ("Wikipedia overview", {"site": "wikipedia.org", "intitle": "{t}"})],
    "comics": [("Fandom wiki", {"site": "fandom.com", "exact_phrase": "{t}"}),
               ("Reddit comics talk", {"site": "reddit.com", "exact_phrase": "{t}", "any_words": "comics issue arc"}),
               ("Wikipedia", {"site": "wikipedia.org", "intitle": "{t}"})],
    "recipe": [("Recipe pages", {"intitle": "{t}", "all_words": "recipe"}),
               ("AllRecipes", {"site": "allrecipes.com", "exact_phrase": "{t}"}),
               ("Reddit cooking tips", {"site": "reddit.com", "exact_phrase": "{t}", "any_words": "recipe tips authentic"})],
    "review": [("Review pages", {"intitle": "{t}", "all_words": "review"}),
               ("Reddit opinions", {"site": "reddit.com", "exact_phrase": "{t}", "any_words": "review experience worth"}),
               ("Reviews this year", {"exact_phrase": "{t}", "any_words": "review hands-on verdict", "after": "{y}-01-01"})],
    "howto": [("How-to pages", {"intitle": "how to {t}"}),
              ("wikiHow", {"site": "wikihow.com", "exact_phrase": "{t}"}),
              ("Reddit tips", {"site": "reddit.com", "exact_phrase": "{t}", "any_words": "tips guide help"})],
    "general": [("Pages titled", {"intitle": "{t}"}),
                ("Wikipedia", {"site": "wikipedia.org", "intitle": "{t}"}),
                ("Reddit discussions", {"site": "reddit.com", "exact_phrase": "{t}"}),
                ("Latest news", {"exact_phrase": "{t}", "any_words": "news update announced", "after": "{y}-01-01"})],
}
YT_RECIPES = {"recipe": "{q} recipe", "review": "{q} review", "howto": "how to {t}", "article": "{q} explained", "paper": "{q} explained", "comics": "{q} comics explained",
              "dorking": "{q} tutorial", "book": "{q} book summary", "movie": "{q} official trailer",
              "streamer": "{q} best moments", "game": "{q} guide", "music": "{q} official video",
              "learn": "{q} tutorial for beginners", "general": "{q} explained"}
LABELS = {"recipe": "Recipe", "review": "Review", "howto": "How to", "article": "Article", "paper": "Research", "comics": "Comics", "dorking": "Dorking", "book": "Book", "movie": "Film", "streamer": "Streamer", "game": "Game",
          "music": "Music", "learn": "Learning", "general": "Topic"}
LEARN_WORDS = ("learn", "tutorial", "guide", "course", "how to", "cheat sheet", "cheatsheet", "basics", "beginner",
               "explained", "notes")

KNOWLEDGE = [
    (("what is google dork", "what is dorking", "what's google dork", "define dork", "meaning of dork", "what is a dork",
      "what are dorks", "what is google hacking"),
     "Google dorking means using advanced search operators such as site:, filetype:, intitle: and inurl: to make Google "
     "show very specific results. Defenders use it to find files and pages that were published by mistake, such as open "
     "folders, old backups or config files, and then fix them. It only searches what Google has already indexed; it does "
     "not break into anything.", "learn", "google dorking"),
    (("legal", "illegal", "allowed", "crime", "law"),
     "Searching is legal: the pages are already public in Google. Opening, downloading or using someone else's exposed "
     "data without permission can be an offence (in India, IT Act sections 43 and 66). That is why DorkLab asks for a "
     "signed engagement before it opens a search against a real site, and never downloads anything.", None, None),
    (("site:", "filetype:", "intitle:", "inurl:", "intext:", "operator", "operators"),
     None, "learn", "google search operators"),
    (("protect", "defend", "prevent", "secure my", "stop dork", "fix exposure", "hide from google"),
     "To protect a site from dorking:\n- turn off directory listing\n- keep .env, .git, backups and logs outside the web "
     "root, and rotate any key that leaked\n- switch off debug mode and detailed error pages\n- put admin and staging "
     "pages behind a login or VPN\n- add noindex to private pages and remove indexed ones with Google's removal tool. "
     "robots.txt alone is not security.", "learn", "protect website from google dorking"),
    (("live gate", "livegate", "why blocked", "blocked"),
     "The Live Gate is DorkLab's safety lock. Ordinary searches for information open freely, on any website. A search "
     "that hunts for leaks (open folders, passwords, .env files, admin logins, database dumps) opens only on example.com "
     "or on a domain in a signed engagement, and a domain you put in an engagement stays locked until it is signed.",
     None, None),
    (("osint", "open source intelligence"),
     "OSINT (open-source intelligence) means collecting information from public sources: search engines, websites, "
     "social media and public records. Google dorking is one of its most common techniques.", "learn", "osint"),
    (("how to start", "how do i learn", "where to start", "roadmap", "learn dorking"),
     "Start with the operators in the Query Studio's guide, try every Playbook on example.com, then create an engagement "
     "for your own website and run its Recon Pack. Here are searches to go further:", "learn", "google dorking"),
]


# ---------------------------------------------------------------- helpers
def _google(title: str, fields: dict, category: str = "Custom") -> dict:
    clean = {k: str(fields.get(k, "") or "")[:190] for k in FIELDS_ALL}
    return {"engine": "google", "title": title[:100], "category": category if category in CATEGORIES else "Custom",
            "fields": clean}


def _youtube(title: str, query: str) -> dict:
    query = re.sub(r"\s+", " ", query).strip()[:150]
    return {"engine": "youtube", "title": title[:100], "query": query}


def looks_like_dork(text: str) -> bool:
    return bool(re.search(r"(?<![\w/])-?[a-z]+:\S", text or "", re.I)) or '"' in (text or "")


def fields_from_dork(dork: str) -> dict:
    """Map a pasted dork onto Studio fields (first value of each operator; plain words become keywords)."""
    fields = {k: "" for k in FIELDS_ALL}
    words, excluded, group = [], [], []
    in_group = False
    for t in explain(dork)["tokens"]:
        kind, op, value = t["kind"], t.get("operator", ""), t.get("value", "")
        if kind == "operator" and op in ("site", "filetype", "intitle", "inurl", "intext", "after", "before"):
            fields[op] = fields[op] or value
        elif kind == "operator" and op == "ext":
            fields["filetype"] = fields["filetype"] or value
        elif kind == "phrase":
            fields["exact_phrase"] = fields["exact_phrase"] or value
        elif kind == "exclude":
            excluded.append(value)
        elif kind == "group":
            in_group = t["text"] == "("
        elif kind == "word":
            (group if in_group else words).append(value)
    fields["all_words"] = " ".join(words)
    fields["any_words"] = " ".join(group)
    fields["exclude_words"] = " ".join(excluded)
    return fields


PIRACY_WORDS = {"torrent", "torrents", "pirate", "pirated", "crack", "cracked", "mkv", "mp4", "epub", "keygen", "repack",
                "123movies", "fmovies", "pdf"}
MODIFIERS = {"best", "top", "latest", "new", "newest", "trailer", "trailers", "official", "download", "online",
             "watch", "full", "cheat", "sheet"}


def _topic(text: str) -> tuple[str, str]:
    """Return (topic words, type) from a request such as 'I want dorking panel related stuff on Google'."""
    low = re.sub(r"[^\w\s.'-]", " ", text.lower()).strip()
    m = re.match(r"(?:how to|how do i|how can i|how do you|steps to)\s+(.+)", low)
    if m:                                    # "how to make pizza" keeps its verb: topic "make pizza"
        words = [w for w in m.group(1).split() if w not in {"google", "youtube", "yt", "on", "in", "please"}]
        return " ".join(words[:6]), "howto"
    for phrase in ("free download", "download free", "free pdf", "pdf free", "watch free", "full movie free", "for free"):
        low = low.replace(phrase, " ")       # piracy phrases never become part of the topic
    kind = next((k for k, keys in TYPES.items() if any(re.search(rf"\b{re.escape(w)}\b", low) for w in keys)), "")
    if not kind and re.search(r"\bdork", low):
        kind = "dorking"
    if not kind and any(w in low for w in LEARN_WORDS):
        kind = "learn"
    type_words = {w for keys in TYPES.values() for w in keys for w in w.split()}
    drop = FILLER | type_words | set(LEARN_WORDS) | PIRACY_WORDS | MODIFIERS
    words = [w for w in low.split() if w not in drop and (len(w) > 1 or w.isdigit())]
    if not [w for w in words if not w.isdigit()]:          # "best anime 2026": the type word IS the subject
        words = [w for w in low.split() if w not in FILLER and (len(w) > 1 or w.isdigit())]
        kind = "general"
    if "dorking" in words or "dorks" in words:
        words = ["google"] + [w for w in words if w != "google"] if "google" in low else words
    return " ".join(words[:5]).strip(), kind or "general"


def _fill(template: dict, topic: str) -> dict:
    from datetime import date
    return {k: v.format(t=topic, y=date.today().year) for k, v in template.items()}


def _yt(kind: str, topic: str, text: str = "") -> dict:
    if "trailer" in text.lower():
        query = f'intitle:"{topic}" official trailer'
    else:                                    # intitle: only for short names; long phrases stay plain words
        q = f'intitle:"{topic}"' if len(topic.split()) <= 3 else topic
        query = YT_RECIPES[kind].format(q=q, t=topic)
    return _youtube(f"YouTube: {topic}", query)


# ---------------------------------------------------------------- reading format and dates out of a request
_FORMATS = [
    (r"\b(?:in |as |a )?pdfs?(?:\s+(?:format|files?|documents?|versions?|copies))?\b", "pdf"),
    (r"\b(?:in |as )?(?:ms\s+)?word\s+(?:docs?|documents?|files?|format)\b|\b(?:in |as )?docx?(?:\s+files?)?\b", "docx"),
    (r"\b(?:in |as )?(?:excel|spreadsheets?|xlsx)(?:\s+(?:files?|sheets?|format))?\b", "xlsx"),
    (r"\b(?:in |as )?csv(?:\s+files?)?\b", "csv"),
    (r"\b(?:in |as )?(?:powerpoint|pptx?|slide\s*decks?|presentations?)(?:\s+(?:files?|format))?\b", "pptx"),
]
_NOT_PLURAL = {"series", "news", "physics", "mathematics", "maths", "analysis", "status", "bus", "gas", "class", "glass",
               "chess", "business", "process", "access", "address", "access", "dress", "kiss", "boss", "loss", "less"}


def _singular(word: str) -> str:
    """Handbooks -> handbook, studies -> study, eclipses -> eclipse; leaves 'news' or 'class' alone."""
    w = word.lower()
    if w in _NOT_PLURAL or len(w) <= 3 or not w.endswith("s") or w.endswith(("ss", "us", "is", "ous")):
        return word
    if w.endswith("ies") and len(w) > 4:
        return word[:-3] + "y"
    if w.endswith(("sses", "xes", "ches", "shes", "zes")):
        return word[:-2]
    return word[:-1]


def interpret(text: str) -> dict:
    """Pull file format and dates out of a plain request, so 'solar eclipses in PDF published after 2022' becomes
    topic 'solar eclipses', format pdf, after 2023-01-01, and the date words never land inside the search phrase."""
    from datetime import date
    year = date.today().year
    low = " " + re.sub(r"\s+", " ", text.lower()) + " "
    out = {"format": "", "after": "", "before": "", "date_label": ""}
    if not re.search(r"\bfree\s+pdf|pdf\s+free|pdf\s+download", low):
        found = [(m.start(), ext) for pattern, ext in _FORMATS for m in re.finditer(pattern, low)]
        if found:
            out["format"] = min(found)[1]                     # the first format named wins
            for pattern, _ in _FORMATS:                       # every format word leaves the topic ("spreadsheets in excel")
                low = re.sub(pattern, " ", low)

    def take(pattern, fn):
        nonlocal low
        m = re.search(pattern, low)
        if m and not out["after"] and not out["before"]:
            fn(m)
            low = low[:m.start()] + " " + low[m.end():]

    def between(m):
        a, b = sorted((int(m.group(1)), int(m.group(2))))
        out.update(after=f"{a}-01-01", before=f"{b + 1}-01-01", date_label=f"{a} to {b}")

    def after_year(m):
        y = int(m.group(1)) + 1
        out.update(after=f"{y}-01-01", date_label=f"{y} onward")

    def since(m):
        y = int(m.group(1))
        out.update(after=f"{y}-01-01", date_label=f"{y} onward")

    def before(m):
        y = int(m.group(1))
        out.update(before=f"{y}-01-01", date_label=f"before {y}")

    def until(m):
        y = int(m.group(1))
        out.update(before=f"{y + 1}-01-01", date_label=f"up to {y}")

    def only(m):
        y = int(m.group(1))
        out.update(after=f"{y}-01-01", before=f"{y + 1}-01-01", date_label=f"{y} only")

    def last_n(m):
        y = year - int(m.group(1))
        out.update(after=f"{y}-01-01", date_label=f"{y} onward")

    pub = r"(?:(?:published|released|written|made|dated|uploaded)\s+)?"
    take(pub + r"(?:between|from)\s+(\d{4})\s+(?:and|to|till|until|-)\s+(\d{4})\b", between)
    take(pub + r"after\s+(\d{4})\b", after_year)
    take(pub + r"(?:since|from)\s+(\d{4})(?:\s+(?:onwards?|on|and later|or later|and after))?\b", since)
    take(r"\b(\d{4})\s+(?:onwards?|and later|or later|and after|or newer|and newer)\b", since)
    take(pub + r"before\s+(\d{4})\b", before)
    take(pub + r"(?:until|till|up to|upto)\s+(\d{4})\b", until)
    take(r"(?:published|released|written|dated)\s+(?:in\s+)?(\d{4})\b", only)
    take(r"\b(?:in the )?(?:last|past)\s+(\d{1,2})\s+years?\b", last_n)
    if not out["after"] and not out["before"] and re.search(r"\bthis year\b", low):
        out.update(after=f"{year}-01-01", date_label=f"{year} onward")
        low = low.replace("this year", " ")
    if not out["after"] and not out["before"] and re.search(r"\blast year\b", low):
        out.update(after=f"{year - 1}-01-01", before=f"{year}-01-01", date_label=f"{year - 1} only")
        low = low.replace("last year", " ")
    low = re.sub(r"\b(?:published|released|written|dated|format|documents?|files?|onwards?)\b", " ", low)
    out["rest"] = re.sub(r"\s+", " ", low).strip()
    return out


def document_search(text: str, reads: dict) -> tuple[str, list]:
    """A request with a format or a date: real filetype:/after:/before: dorks around the topic."""
    topic, kind = _topic(reads["rest"])
    if not topic:
        return "Tell me the topic too, for example: 'student handbooks in PDF from 2023 onward'.", []
    words = topic.split()
    phrase = " ".join(words[:-1] + [_singular(words[-1])]) if len(words) <= 4 else ""
    common = {"filetype": reads["format"], "after": reads["after"], "before": reads["before"]}
    what = {"pdf": "PDF files", "docx": "Word documents", "xlsx": "Spreadsheets", "csv": "CSV files",
            "pptx": "Presentations"}.get(reads["format"], "Pages")
    suggestions = [
        _google(f"{what}: {topic}", {**({"exact_phrase": phrase} if phrase else {"all_words": topic}), **common}),
        _google(f"{what} with it in the title: {topic}", {"intitle": phrase or topic, **common}),
    ]
    if kind in ("paper", "article") or "research" in text.lower():
        suggestions.append(_google(f"Research papers: {topic}", {"site": "arxiv.org", "exact_phrase": phrase or topic,
                                                                 "after": reads["after"], "before": reads["before"]}))
    suggestions.append(_youtube(f"YouTube: {topic}", f'intitle:"{phrase or topic}" explained'))
    return (f"Here are {sum(s['engine'] == 'google' for s in suggestions)} Google dorks and a YouTube search for "
            f"\u201c{topic}\u201d. Check how I read your request, then Apply one."), suggestions


def describe(fields: dict) -> list[dict]:
    """How a suggestion reads the request, shown before Apply: Topic, Site, Format, Date."""
    out = []
    topic = fields.get("exact_phrase") or fields.get("intitle") or fields.get("all_words") or fields.get("intext")
    if topic:
        out.append({"label": "Topic", "value": str(topic)})
    if fields.get("site"):
        out.append({"label": "Site", "value": str(fields["site"])})
    if fields.get("filetype"):
        out.append({"label": "Format", "value": str(fields["filetype"]).upper()})
    a, b = str(fields.get("after") or ""), str(fields.get("before") or "")
    if a or b:
        ya = a[:4] if a.endswith("-01-01") else a
        yb = str(int(b[:4]) - 1) if b.endswith("-01-01") and b[:4].isdigit() else b
        out.append({"label": "Date", "value": f"{ya} to {yb}" if a and b else f"{ya} onward" if a else f"before {b[:4]}"
                    if b.endswith("-01-01") else f"before {b}"})
    return out


def topic_search(text: str) -> tuple[str, list]:
    topic, kind = _topic(text)
    piracy = any(p in text.lower() for p in PIRACY)
    if not topic:
        return ("Tell me what to search for, for example: 'Elden Ring', 'Atomic Habits book', "
                "'dorking panel on Google' or 'MrBeast on YouTube'."), []
    low = text.lower()
    says_google = bool(re.search(r"\bgoogle\b(?!\s*dork)", low))           # 'google dorking' is a topic, not an engine
    says_youtube = bool(re.search(r"\b(youtube|yt)\b", low))
    want_google = says_google or not says_youtube
    want_youtube = says_youtube or not says_google or bool(re.search(r"\b(videos?|trailer)\b", low))
    suggestions = []
    if want_google:
        for label, template in DORK_RECIPES[kind][:3]:
            fields = _fill(template, topic)
            if kind == "dorking":           # "google dorking panel" -> "google dorking" (panel OR tool OR dashboard)
                extra = [w for w in topic.split() if w not in ("google", "dorking", "dorks", "dork")]
                fields = _fill(template, "google dorking")
                if fields.get("any_words"):
                    fields["any_words"] = " ".join(dict.fromkeys(extra + fields["any_words"].split()))
            suggestions.append(_google(f"{label}: {topic}", fields))
    if want_youtube:
        suggestions.append(_yt(kind, topic, text))
    n = sum(1 for x in suggestions if x["engine"] == "google")
    if n:
        reply = f"Here are {n} Google dorks{' and a YouTube search' if want_youtube else ''} for \u201c{topic}\u201d. " \
                "Apply one to the Studio, or open it straight away."
    else:
        reply = f"Here is a YouTube search for \u201c{topic}\u201d."
    if piracy:
        reply = ("I can't build searches for pirated copies (free downloads, torrents, cracked games or free PDFs of paid "
                 f"books). Here are legal searches for \u201c{topic}\u201d instead.")
    return reply, suggestions


def _exposure_intent(text: str) -> bool:
    low = f" {text.lower()} "
    if any(re.search(rf"\b{re.escape(w)}\b", low) for keys in TYPES.values() for w in keys):
        return False
    if any(w in low for w in LEARN_WORDS) or "what is" in low:
        return False
    keys = ("open folder", "index of", "directory listing", "config", ".env", " env ", "backup", "password", "credential",
            "admin", "login page", "log file", " logs", "database dump", "sql dump", "stack trace", "error page",
            ".git", "exposed", "leak", "staging", "phpinfo", "my site", "my website", "my domain", "my target",
            "camera", "webcam", "cctv")
    return any(k in low for k in keys)


def _knowledge(low: str) -> dict | None:
    for keys, answer, yt_kind, yt_topic in KNOWLEDGE:
        if any(k in low for k in keys) and (answer or "operator" in low or ":" in low):
            if answer is None:          # operator question: build the answer from the operator notes
                ops = [o for o in ("site", "filetype", "intitle", "inurl", "intext", "after") if f"{o}:" in low] \
                      or ["site", "filetype", "intitle", "inurl", "intext"]
                answer = "\n".join(f"- {o}: {OPERATOR_NOTES[o][0]}" for o in ops)
            sugg = [_yt(yt_kind, yt_topic)] if yt_kind else []
            return {"reply": answer, "suggestions": sugg}
    return None


# ---------------------------------------------------------------- built-in engine
def builtin_respond(message: str, default_site: str = "example.com") -> dict:
    msg = (message or "").strip()
    low = msg.lower().strip(" !.?,")
    if low in GREETINGS or (low.split() and low.split()[0] in {"hi", "hey", "hello", "yo"} and len(low.split()) <= 2):
        return {"reply": "Hey! \U0001F44B", "suggestions": []}
    if low in THANKS:
        return {"reply": "You're welcome! \U0001F64C", "suggestions": []}

    if "example dork" in low and "pdf" in low:
        return {"reply": "Two example dorks for PDF reports. The first checks your practice target; the second is an "
                         "open-web search for learning material about dorking:",
                "suggestions": [_google(f"PDF documents on {default_site}", {"site": default_site, "filetype": "pdf"},
                                        "Exposed Documents"),
                                _google("Dorking cheat sheets in PDF", {"filetype": "pdf", "exact_phrase": "google dorking",
                                                                        "any_words": "guide cheatsheet"})]}
    if "example dork" in low and ("folder" in low or "my own site" in low or "my site" in low):
        return {"reply": f"Two example dorks to check your own site (here the practice target {default_site}) for open "
                         "folders and leaked config files. Swap in a domain from a signed engagement for real use:",
                "suggestions": [_google(f"Open folders on {default_site}", {"site": default_site, "intitle": "index of"},
                                        "Directory Listings"),
                                _google(f"Config files on {default_site}", {"site": default_site, "filetype": "env"},
                                        "Configuration Files")]}

    is_question = "?" in msg or (low.split()[:1] and low.split()[0] in {
        "what", "why", "how", "who", "when", "where", "is", "are", "can", "does", "do", "should", "which", "explain"})
    if is_question:
        known = _knowledge(low)
        if known:
            return known

    if looks_like_dork(msg):
        ex = explain(msg)
        parts = "\n".join(f"- {t['text']}: {t['note']}" for t in ex["tokens"][:8])
        issues = ("\nProblems: " + " ".join(ex["issues"])) if ex["issues"] else "\nNo syntax problems found."
        return {"reply": "Here is what that query does:\n" + parts + issues,
                "suggestions": [_google("Your query", fields_from_dork(msg))]}

    known = _knowledge(low)
    if known:
        return known

    if _exposure_intent(msg):
        plan = builtin_plan(msg, default_site)
        return {"reply": f"Here is a check for your target: {plan['explanation']}",
                "suggestions": [_google(plan["title"], plan["fields"], plan["category"]),
                                _youtube("Learn how to fix it", f"{plan['title'].split(' on ')[0].lower()} security fix")]}

    if is_question and not re.match(r"how (to|do i|can i|do you)\b", low) \
            and not any(w in low for w in ("find", "search", "show me", "want")):
        words = " ".join(w for w in re.sub(r"[^\w\s]", " ", low).split() if w not in FILLER)[:120]
        return {"reply": "I don't have that in my offline notes, but these dorks will answer it:",
                "suggestions": [_google("Wikipedia", {"site": "wikipedia.org", "all_words": words}),
                                _google("Reddit answers", {"site": "reddit.com", "all_words": words}),
                                _google("Quora answers", {"site": "quora.com", "all_words": words}),
                                _youtube("YouTube", words + " explained")]}

    reads = interpret(msg)
    if reads["format"] or reads["after"] or reads["before"]:
        reply, suggestions = document_search(msg, reads)
    else:
        reply, suggestions = topic_search(msg)
    return {"reply": reply, "suggestions": suggestions}


# ---------------------------------------------------------------- Gemini engine
def gemini_respond(message: str, default_site: str, api_key: str, model: str, history: list | None = None):
    fields_spec = ", ".join(f'"{k}"' for k in FIELDS_ALL)
    convo = "\n".join(f"{h.get('role', 'user')}: {str(h.get('text', ''))[:300]}" for h in (history or [])[-6:])
    prompt = (
        "You are the assistant inside DorkLab, an educational Google-dorking panel. Reply with JSON only:\n"
        '{"reply": "friendly plain-text answer, under 120 words, may use new lines starting with - for lists",\n'
        ' "suggestions": [ {"engine": "google", "title": "short title", "category": one of ' + json.dumps(CATEGORIES) +
        ', "fields": {' + fields_spec + ' (strings, empty if unused; all_words and any_words are space separated words; '
        'after/before are YYYY-MM-DD)}} or {"engine": "youtube", "title": "short title", "query": "plain search words"} ]}\n'
        "Rules:\n"
        "- Greetings or small talk: a very short reply (for 'hey' just say 'Hey! 👋') and no suggestions.\n"
        "- Questions: answer in reply; add a search suggestion only if it truly helps.\n"
        "- Requests to find or search something (any topic: books, films, streamers, games, music, dorking): give 3 google "
        "suggestions that are REAL DORKS, never plain keyword searches: each uses site: on the most relevant public "
        "platform, or filetype:, plus intitle: or exact_phrase for the topic and any_words / after: to narrow it. "
        "Allowed site: platforms: " + ", ".join(RESEARCH_SITES) + ". Also give 1 youtube suggestion that uses "
        "intitle:\"topic\" plus a few words. If the user named only Google or only YouTube, give only that.\n"
        f"- Checking a website for exposures (open folders, config files, passwords, admin pages): set site to "
        f"\"{default_site}\" or the domain the user named.\n"
        "- Never build searches for pirated content (free movie downloads, torrents, cracked games, free PDFs of paid "
        "books, 'index of' for media). Offer legal searches instead (reviews, trailers, where to buy).\n"
        "- Never target real organisations the user did not name. Never put operators inside field values.\n"
        + (f"\nConversation so far:\n{convo}\n" if convo else "") + f"\nUser: {message[:500]}")
    raw, reason = call_gemini(prompt, api_key, model, json_mode=True)
    if raw is None:
        return None, reason
    try:
        data = json.loads(re.sub(r"^```(?:json)?|```$", "", raw.strip()).strip())
        suggestions = []
        for s in (data.get("suggestions") or [])[:5]:
            if s.get("engine") == "youtube" and s.get("query"):
                suggestions.append(_youtube(str(s.get("title") or "YouTube"), str(s["query"])))
            elif s.get("engine") == "google" and isinstance(s.get("fields"), dict):
                suggestions.append(_google(str(s.get("title") or "Google search"), s["fields"], s.get("category", "Custom")))
        return {"reply": str(data.get("reply") or "")[:1200], "suggestions": suggestions}, ""
    except Exception:
        return None, "Gemini replied, but not with valid JSON"


# ---------------------------------------------------------------- entry point
def chat(message: str, default_site: str = "example.com", api_key: str = "", model: str = "",
         history: list | None = None) -> dict:
    message = (message or "").strip()[:500]
    if not message:
        return {"error": "Type a message first."}
    default_site = clean_domain(default_site) or "example.com"
    result, reason = (gemini_respond(message, default_site, api_key, model, history) if api_key else (None, ""))
    engine, detail = f"Gemini ({model or 'gemini-2.5-flash'})", ""
    if result is None:
        result = builtin_respond(message, default_site)
        engine, detail = "Built-in mode", (f"Gemini was not used: {reason}" if reason else
                                           "No Gemini key is set, so the offline engine answered.")
    for s in result["suggestions"]:          # Google suggestions are rebuilt with the form's own cleaning
        if s["engine"] == "google":
            built = build_query(s["fields"])
            s["query"], s["warnings"] = built.query, built.warnings
            s["reads"] = describe(s["fields"])
    result["suggestions"] = [s for s in result["suggestions"] if s.get("query")]
    result["engine"], result["engine_detail"] = engine, detail
    return result
