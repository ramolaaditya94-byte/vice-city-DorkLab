"""Version 3: multi-value builder, dork parsing, normal-search comparison, the Academy, Use in Studio and the
optional in-app results (Programmable Search API, mocked here so no request leaves the test)."""
from utils import cse
from utils.dorks import build_query, explain, parse_dork, plain_words


def test_builder_joins_several_values_with_or():
    q = build_query({"site": ["github.com", "gitlab.com"], "exclude_site": "gist.github.com", "filetype": "pdf, docx",
                     "intitle": ["osint", "cheat sheet"], "intitle_mode": "any", "inurl": "awesome",
                     "exact_phrase": ["google dorking", "field guide"], "any_words": "tool panel", "exclude_words": "test",
                     "numrange": "2020..2026", "after": "2025-01-01"}).query
    assert q == ('(site:github.com OR site:gitlab.com) -site:gist.github.com (filetype:pdf OR filetype:docx) '
                 '(intitle:osint OR intitle:"cheat sheet") inurl:awesome "google dorking" "field guide" (tool OR panel) '
                 '-test 2020..2026 after:2025-01-01')
    assert not explain(q)["issues"]


def test_builder_all_mode_and_warnings():
    r = build_query({"intitle": ["dune", "review"], "inurl": "awesome osint", "after": "2026-05-01", "before": "2026-01-01"})
    assert "intitle:dune intitle:review" in r.query
    assert any("no spaces" in w for w in r.warnings)                     # inurl with a space finds nothing
    assert any("after" in w and "before" in w for w in r.warnings)


def test_price_range_keeps_the_dollar_sign():
    assert build_query({"all_words": "camera", "numrange": "$50 to $100"}).query == "camera $50..$100"


def test_parse_round_trips_written_dorks():
    for dork in ("site:github.com inurl:awesome-osint",
                 'site:reddit.com "interstellar" (explained OR ending OR theory) -meme',
                 '(site:github.com OR site:gitlab.com) intitle:"osint" filetype:pdf',
                 "camera $50..$100", 'site:owasp.org filetype:pdf "top 10"'):
        r = parse_dork(dork)
        assert r["exact"], dork
        assert build_query(r["fields"]).query == r["query"]


def test_parse_flags_what_the_fields_cannot_hold():
    assert parse_dork('site:example.com -"internal only"')["exact"] is False
    assert parse_dork("allintitle:index of backup")["exact"] is False


def test_plain_words_is_the_normal_search():
    assert plain_words("site:github.com inurl:awesome-osint") == "github awesome osint"
    assert plain_words('site:owasp.org filetype:pdf "top 10"') == "owasp pdf top 10"


def test_studio_parse_and_preview_api(client, login):
    login()
    r = client.post("/studio/api/parse", json={"query": "site:imdb.com intitle:interstellar"}).get_json()
    assert r["exact"] and r["fields"]["site"] == "imdb.com" and r["fields"]["intitle"] == "interstellar"
    p = client.post("/studio/api/preview", json={"site": ["imdb.com"], "intitle": ["interstellar"]}).get_json()
    assert p["query"] == "site:imdb.com intitle:interstellar" and p["plain"] == "imdb interstellar"
    assert p["gate"]["ok"] and p["gate"]["level"] == "research"
    e = client.post("/studio/api/explain", json={"query": 'intitle:"index of" filetype:env'}).get_json()
    assert not e["gate"]["ok"] and e["gate"]["level"] == "unscoped"


def test_studio_page_has_the_workflow_and_no_ai_for_users(client, login):
    login()
    page = client.get("/studio/").data
    for marker in (b'id="lens"', b'id="step-build"', b'id="step-review"', b'id="compare-card"', b'id="f-category"',
                   b'data-mode="raw"', b'data-chips="site"', b'rail-no">3<'):
        assert marker in page
    assert b"ai-drawer" not in page and b"Run inside DorkLab" not in page   # results button only when configured


def test_developer_sees_the_ai_drawer_closed_at_the_bottom(client, login):
    login(role="developer")
    page = client.get("/studio/").data.decode()
    assert '<details class="ai-drawer"' in page and "<details class=\"ai-drawer\" id=\"ai-drawer\" open" not in page
    assert page.index('id="ai-drawer"') > page.index('id="step-review"')


def test_academy_and_use_in_studio_links(client, login):
    login()
    page = client.get("/academy/").data.decode()
    assert "Dork or normal search?" in page and "Try in Studio" in page and "Responsible use" in page
    assert "/studio/?dork=" in page
    lib = client.get("/playbooks/?category=OSINT+Research").data.decode()
    assert "What you learn" in lib and "Use in Studio" in lib and "How to fix" not in lib


def test_results_api_is_off_without_keys(client, login):
    login()
    assert client.post("/studio/api/results", json={"query": "site:github.com osint"}).status_code == 404


def test_results_api_runs_through_the_gate(app, client, login, monkeypatch):
    app.config.update(GOOGLE_CSE_KEY="k", GOOGLE_CSE_ID="cx")
    calls = []
    monkeypatch.setattr(cse, "search", lambda q, key, cx, timeout=10.0: (calls.append(q) or
                        ([{"title": "Awesome OSINT", "link": "https://github.com/x/awesome-osint", "snippet": "A list"}], "1", "")))
    login()
    assert b"Run inside DorkLab" in client.get("/studio/").data
    blocked = client.post("/studio/api/results", json={"query": 'intitle:"index of" filetype:sql'})
    assert blocked.status_code == 403 and not calls                    # the gate stops it before any request
    ok = client.post("/studio/api/results", json={"query": "site:github.com inurl:awesome-osint"}).get_json()
    assert ok["items"][0]["title"] == "Awesome OSINT" and calls == ["site:github.com inurl:awesome-osint"]
    from models import Query
    row = Query.query.filter_by(action="run").one()
    assert row.dork == "site:github.com inurl:awesome-osint" and "1 results" in row.notes


def test_owner_stays_signed_in_after_a_restart(app):
    """Render's free plan wipes the database on restart; the owner's session token must come back the same."""
    from database import db
    from models import User
    from seed import seed_owner
    assert seed_owner("owner1", "OwnerPass123", "Owner One")
    first = User.query.filter_by(username="owner1").one().session_token
    db.session.delete(User.query.filter_by(username="owner1").one()); db.session.commit()     # the wipe
    assert seed_owner("owner1", "OwnerPass123", "Owner One")
    assert User.query.filter_by(username="owner1").one().session_token == first
    assert seed_owner("owner2", "OtherPass123") and User.query.filter_by(username="owner2").one().session_token != first


def _verdicts(query):
    from utils.simulator import simulate
    return {(r["title"], r["type"]): r for r in simulate(query)["rows"]}


def test_sample_documents_follow_each_rule():
    csf2, csf1 = "The NIST Cybersecurity Framework (CSF) 2.0", "Framework for Improving Critical Infrastructure Cybersecurity, Version 1.1"
    v = _verdicts('filetype:pdf "cybersecurity framework" after:2023-01-01')
    assert v[(csf2, "pdf")]["match"]
    assert not v[(csf1, "pdf")]["match"] and "before" in v[(csf1, "pdf")]["reason"]
    assert not v[("Cybersecurity Framework | NIST", "html")]["match"] and "not PDF" in v[("Cybersecurity Framework | NIST", "html")]["reason"]
    assert "Missing the phrase" in v[("OWASP Top 10 - 2017", "pdf")]["reason"]
    # remove the date rule and CSF 1.1 comes straight back
    assert _verdicts('filetype:pdf "cybersecurity framework"')[(csf1, "pdf")]["match"]
    # site: keeps one organisation and drops the others
    v = _verdicts('site:owasp.org "top 10"')
    assert v[("OWASP Top 10:2021", "html")]["match"] and not v[("Attention Is All You Need", "html")]["match"]


def test_sample_documents_are_real_and_each_loads_a_working_dork():
    from utils.simulator import DOCUMENTS, simulate
    from utils import gate
    assert len(DOCUMENTS) == 8
    assert {u.split("/")[2].split(".")[-2] for _, u, *_ in DOCUMENTS} == {"nist", "owasp", "arxiv", "github"}
    assert not any("example." in u for _, u, *_ in DOCUMENTS)
    for title, url, ftype, *_rest, dork in DOCUMENTS:
        row = next(r for r in simulate(dork)["rows"] if r["title"] == title)
        assert row["match"] and row["dork"] == dork, title
        assert gate.check(dork, [])["level"] == "research", dork          # Open in Google stays enabled


def test_sample_documents_or_exclusions_ranges_and_unsupported():
    from utils.simulator import simulate
    v = _verdicts("(site:owasp.org OR site:arxiv.org) -filetype:pdf")
    assert v[("OWASP Top 10:2021", "html")]["match"] and v[("Attention Is All You Need", "html")]["match"]
    assert not v[("OWASP Top 10 - 2017", "pdf")]["match"]
    assert _verdicts('"top 10" 2015..2019')[("OWASP Top 10 - 2017", "pdf")]["match"]
    assert not _verdicts('"top 10" 2018..2019')[("OWASP Top 10 - 2017", "pdf")]["match"]
    r = simulate("inurl:cyberframework allintitle:backup cache:old")
    assert r["ignored"] == ["allintitle:backup", "cache:old"] and r["matched"] == 1
    assert simulate("")["matched"] == 0 and len(simulate("")["rows"]) == 8


def test_simulate_api(client, login):
    login()
    r = client.post("/studio/api/simulate", json={"query": '"cybersecurity framework" filetype:pdf'}).get_json()
    assert r["matched"] == 2 and r["total"] == 8 and r["rows"][0]["match"] and r["rows"][0]["dork"]
    page = client.get("/studio/").data
    assert b'id="btn-sample"' in page and b'id="sample-card"' in page
    assert b"step-choose" not in page and b"f-target" not in page          # the starting-point box is gone


def test_ai_fallback_reads_format_and_dates(app):
    from utils.assistant import chat, interpret
    r = chat("solar eclipses in PDF published after 2022")
    first = r["suggestions"][0]
    assert first["query"] == 'filetype:pdf "solar eclipse" after:2023-01-01'
    assert {x["label"]: x["value"] for x in first["reads"]} == {"Topic": "solar eclipse", "Format": "PDF", "Date": "2023 onward"}
    assert r["engine"] == "Built-in mode" and r["engine_detail"]
    assert interpret("papers between 2020 and 2023")["before"] == "2024-01-01"
    assert interpret("handbooks before 2020")["before"] == "2020-01-01"
    assert interpret("free pdf of a paid book")["format"] == ""          # piracy wording never becomes a filetype search
    assert chat("budget spreadsheets in excel")["suggestions"][0]["query"] == 'filetype:xlsx "budget"'


def test_demo_records_are_labelled_sample_and_new_ones_are_not(app, client):
    from datetime import timedelta
    from database import db
    from models import Engagement, User
    from seed import seed_owner
    seed_owner("owner3", "OwnerPass123", "Owner Three")
    client.post("/auth/login", data={"identity": "owner3", "password": "OwnerPass123"})
    user = User.query.filter_by(username="owner3").one()
    mine = Engagement(user_id=user.id, name="My new client", scope="newclient.test")
    mine.created_at = user.created_at + timedelta(minutes=3)        # made later, by the person
    db.session.add(mine); db.session.commit()
    page = client.get("/engagements/").data.decode()
    assert page.count("sample-tag") == 3 and "My new client" in page
    assert "sample-tag" in client.get("/findings/").data.decode()
