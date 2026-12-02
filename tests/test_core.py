"""Query building, the syntax checker and the Live Gate rules."""
from datetime import date, timedelta
from types import SimpleNamespace

from models import Engagement
from utils import gate
from utils.dorks import build_query, clean_domain, explain, search_url


def eng(scope, signed=True, status="Active", starts=None, ends=None, name="E"):
    e = Engagement(name=name, scope=scope, status=status, starts_on=starts, ends_on=ends,
                   authorised_by="Owner" if signed else "", confirmed=signed,
                   signed_on=date.today() if signed else None)
    e.id = 1
    return e


def test_full_query_is_quoted_and_ordered():
    r = build_query({"site": "example.com", "filetype": "PDF", "intitle": "index of", "inurl": "admin",
                     "intext": "password", "exact_phrase": "internal use only", "any_words": "backup, old",
                     "exclude_words": "test demo", "after": "2026-01-01", "before": "2026-06-30"})
    assert r.query == ('site:example.com filetype:pdf intitle:"index of" inurl:admin intext:password '
                       '"internal use only" (backup OR old) -test -demo after:2026-01-01 before:2026-06-30')
    assert r.warnings == []


def test_domain_cleaning():
    assert clean_domain("https://www.Example.com:8080/x?y=1") == "www.example.com"
    assert clean_domain("not a domain") == ""
    assert clean_domain("javascript:alert(1)") == ""


def test_operator_injection_blocked():
    r = build_query({"site": "example.com", "exclude_words": "test site:evil.com"})
    assert r.query == "site:example.com -test"
    assert any("Operators are not allowed" in w for w in r.warnings)


def test_quotes_cannot_break_out():
    assert build_query({"intitle": 'index" OR site:evil.com "x'}).query.count('"') == 2


def test_checker_flags_mistakes():
    issues = " ".join(explain('site:a.com site:b.com cache:a.com intitle:"index of')["issues"])
    assert "Unbalanced quotation" in issues and "cache:" in issues and "More than one site" in issues
    assert any("capital letters" in i for i in explain("backup or old")["issues"])
    assert explain("backup OR old")["issues"] == []


def test_search_urls_per_engine():
    q = "site:example.com intext:secret after:2026-01-01"
    assert search_url(q).startswith("https://www.google.com/search?q=site%3Aexample.com")
    assert "after" not in search_url(q, "bing")
    assert "intext" not in search_url(q, "ddg") and search_url(q, "ddg").startswith("https://duckduckgo.com/")


def test_gate_practice_domain_always_allowed():
    v = gate.check("site:example.com filetype:pdf", [])
    assert v["ok"] and v["level"] == "practice"
    assert gate.check("site:docs.example.org", [])["ok"]


def test_gate_blocks_without_site_or_engagement():
    assert gate.check("filetype:env", [])["level"] == "unscoped"
    assert gate.check("site:acme.test", [])["level"] == "research"                     # information: any website
    assert not gate.check('site:acme.test intitle:"index of"', [])["ok"]               # exposure hunting: needs permission
    assert not gate.check("", [])["ok"]


def test_gate_open_web_research_vs_exposure_hunting():
    for ok in ['intitle:"atomic habits" (summary OR review)', "google dorking panel (github OR tool)",
               'filetype:pdf "google dorking"', "elden ring guide"]:
        assert gate.check(ok, [])["level"] == "research", ok
    for bad in ['intitle:"index of" backup', "inurl:admin login", '"confidential" filetype:pdf', "filetype:sql",
                "intext:password filetype:txt", '"id_rsa"']:
        assert not gate.check(bad, [])["ok"], bad


def test_youtube_url_keeps_intitle_and_drops_other_operators():
    assert search_url('intitle:"elden ring" (guide OR tips) site:x.com', "youtube") == \
        "https://www.youtube.com/results?search_query=intitle%3A%22elden+ring%22+guide+tips"


def test_gate_research_platforms():
    assert gate.check('site:imdb.com intitle:"interstellar"', [])["level"] == "research"
    assert gate.check('site:github.com "google dorking" (panel OR tool)', [])["ok"]
    assert not gate.check("site:github.com intext:password filetype:env", [])["ok"]       # secrets hunt is still blocked
    assert gate.check('site:randomcorp.test "x"', [])["ok"]
    assert gate.check('site:nasa.gov filetype:pdf "mars rover"', [])["level"] == "research"
    assert not gate.check("site:randomcorp.test filetype:sql", [])["ok"]


def test_gate_requires_signature_status_and_window():
    assert gate.check("site:acme.test", [eng("acme.test")])["level"] == "authorised"
    assert gate.check("site:www.acme.test", [eng("acme.test")])["ok"]               # subdomain
    assert not gate.check("site:notacme.test filetype:env", [eng("acme.test")])["ok"]  # look-alike gets no permission
    assert not gate.check("site:acme.test.evil.net filetype:sql", [eng("acme.test")])["ok"]
    assert gate.check("site:acme.test filetype:sql", [eng("acme.test")])["level"] == "authorised"
    assert "not signed" in gate.check("site:acme.test", [eng("acme.test", signed=False)])["title"]
    assert "closed" in gate.check("site:acme.test", [eng("acme.test", status="Closed")])["title"]
    past = eng("acme.test", ends=date.today() - timedelta(days=1))
    assert "window" in gate.check("site:acme.test", [past])["title"]


def test_gate_checks_every_site_in_or_query():
    e = eng("acme.test")
    assert not gate.check("(site:acme.test OR site:other.test) filetype:env", [e])["ok"]   # other.test is not covered
    assert not gate.check("site:acme.test OR site:locked.test", [e, eng("locked.test", signed=False)])["ok"]
    assert gate.check("site:acme.test -site:other.test", [e])["ok"]     # excluded sites are not targets


def test_retarget_swaps_placeholder():
    assert gate.retarget("site:example.com filetype:pdf", "acme.test") == "site:acme.test filetype:pdf"
    assert gate.retarget("site:*.example.com -www", "acme.test") == "site:*.acme.test -www"


def test_inurl_with_spaces_warns():
    r = build_query({"site": "github.com", "inurl": "awesome osint"})
    assert any("inurl:awesome-osint" in w for w in r.warnings)
    assert build_query({"site": "github.com", "inurl": "awesome-osint"}).warnings == []
