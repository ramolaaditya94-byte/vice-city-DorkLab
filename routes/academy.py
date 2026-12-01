"""Academy: the educational notes the brief asks for. An operator reference with examples, why a dork beats a
normal search, what each playbook category teaches, and the rules for responsible use."""
from collections import Counter

from flask import Blueprint, render_template
from flask_login import login_required

from utils.dorks import RETIRED
from utils.playbooks_data import PLAYBOOKS

bp = Blueprint("academy", __name__, url_prefix="/academy")

# (operator, what it does, example dork, what the example finds)
OPERATORS = [
    ("site:", "Keeps every result on one website or one part of it. Several sites can be joined with OR.",
     "site:owasp.org cheat sheet", "OWASP's own cheat sheets, not copies on other blogs."),
    ("filetype:", "Returns files of one type, such as pdf, docx or xlsx, instead of web pages.",
     'filetype:pdf "google dorking"', "PDF guides about dorking, not pages that mention PDFs."),
    ("intitle:", "The word or phrase must be in the page title, which says what the page is about.",
     'site:goodreads.com intitle:"dune"', "Goodreads pages whose title is about Dune."),
    ("inurl:", "The text must be in the web address. Addresses have no spaces, so join words with hyphens.",
     "site:github.com inurl:awesome-osint", "GitHub repositories named awesome-osint."),
    ("intext:", "The words must appear in the body of the page, not only in links or menus.",
     'site:stackoverflow.com intext:"sqlalchemy" "foreign key"', "Answers whose text covers SQLAlchemy foreign keys."),
    ('"exact phrase"', "Matches the words together and in this order. Without quotes Google may match them apart.",
     '"responsible disclosure" site:hackerone.com', "Pages that use the exact term responsible disclosure."),
    ("-word  and  -site:", "A minus sign removes results that contain a word, an operator match or a whole site.",
     "site:reddit.com interstellar ending -meme", "Reddit threads about the ending, without meme threads."),
    ("OR  and  ( )", "Any one of the alternatives may match. Brackets group them so OR does not swallow the rest.",
     "(site:imdb.com OR site:letterboxd.com) intitle:interstellar", "The film's pages on both review sites in one search."),
    ("after:  before:", "Keeps pages published after or before a date written as YYYY-MM-DD.",
     'site:arxiv.org "web vulnerability" after:2025-01-01', "Research papers on web vulnerabilities from 2025 on."),
    ("a..b", "Matches any number in the range, including prices with a $ sign and years.",
     "mechanical keyboard review $50..$100", "Reviews of keyboards priced between 50 and 100 dollars."),
    ("*", "A wildcard that stands for any one word inside a phrase.",
     '"how to * a dork"', "Phrases like how to write a dork or how to read a dork."),
]

# A normal search and the dork that does what it cannot.
VERSUS = [
    ("osint tools list github", "site:github.com inurl:awesome-osint",
     "Only repositories whose address contains awesome-osint. The normal search mixes in blogs and videos that talk about lists."),
    ("owasp top 10 pdf", 'site:owasp.org filetype:pdf "top 10"',
     "Only PDF files on the official site. The normal search returns pages that merely mention a PDF."),
    ("interstellar ending explained reddit", 'site:reddit.com "interstellar" (explained OR ending OR theory) -meme',
     "Three alternatives in one search, and meme threads removed."),
    ("web vulnerability research 2025", 'site:arxiv.org "web vulnerability" after:2025-01-01',
     "after: filters by publication date. The normal search only looks for the text 2025 somewhere on the page."),
]

CATEGORY_NOTES = {
    "API Documentation": "Public API docs reveal endpoints and parameters an attacker could study.",
    "Attack Surface": "Subdomains and services that widen what an organisation exposes.",
    "Backup Files": "Old copies such as .bak files that still sit on a live server.",
    "Configuration Files": "Settings files that can hold database passwords and API keys.",
    "Credentials and Keys": "Passwords, tokens and private keys published by mistake.",
    "Database Exports": "SQL dumps that may contain whole tables of user data.",
    "Directory Listings": "Folders shown as an 'Index of' list because the server lets anyone browse them.",
    "Error Pages": "Stack traces and debug pages that reveal software versions and file paths.",
    "Exposed Documents": "Spreadsheets and documents that were meant to stay internal.",
    "Log Files": "Logs that record users, addresses and errors.",
    "Login Pages": "Admin and sign-in portals that should not be found by search engines.",
    "OSINT Research": "Learning searches on public platforms: tool lists, papers, guides and disclosed reports.",
    "Sensitive Keywords": "Pages marked confidential or internal that were indexed anyway.",
    "Source Code Exposure": "Version-control folders such as .git that can leak a site's source code.",
    "Test and Staging": "Test copies of a site that are usually weaker than the real one.",
}


@bp.route("/")
@login_required
def index():
    counts = Counter(p["category"] for p in PLAYBOOKS)
    categories = [(c, counts[c], CATEGORY_NOTES.get(c, "")) for c in sorted(counts)]
    return render_template("academy.html", operators=OPERATORS, versus=VERSUS, categories=categories,
                           retired=sorted(RETIRED))
