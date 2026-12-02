"""Access control, IDOR, the Live Gate route, CSV injection and headers."""
from database import db
from models import Engagement, Finding, Query
from tests.conftest import make_engagement, make_user
from utils.exporters import safe_cell


def test_pages_require_login(client):
    for url in ["/", "/studio/", "/playbooks/", "/assistant/", "/engagements/", "/findings/", "/reports/",
                "/vault/", "/account/", "/reports/findings.csv"]:
        r = client.get(url)
        assert r.status_code == 302 and "/auth/login" in r.headers["Location"], url


def test_idor_returns_404(client, login):
    bob = login("bob")
    e = make_engagement(bob, "bob.test")
    f = Finding(user_id=bob.id, engagement_id=e.id, title="bob's finding")
    q = Query(user_id=bob.id, dork="site:bob.test", source="studio", action="copy")
    db.session.add_all([f, q]); db.session.commit()
    login("mallory")
    for url in [f"/engagements/{e.id}", f"/engagements/{e.id}/recon", f"/findings/{f.id}/edit", f"/vault/{q.id}/edit",
                f"/reports/engagement/{e.id}.pdf"]:
        assert client.get(url).status_code == 404, url
    for url in [f"/engagements/{e.id}/delete", f"/engagements/{e.id}/sign", f"/findings/{f.id}/delete",
                f"/vault/{q.id}/pin", f"/vault/{q.id}/delete"]:
        assert client.post(url).status_code == 404, url
    assert db.session.get(Engagement, e.id) and db.session.get(Finding, f.id) and db.session.get(Query, q.id)


def test_cannot_file_finding_under_someone_elses_engagement(client, login):
    bob = login("bob")
    e = make_engagement(bob, "bob.test")
    login("mallory")
    client.post("/engagements/new", data={"name": "Mine", "scope": "mine.test"})
    r = client.post("/findings/new", data={"engagement_id": e.id, "title": "x", "severity": "High", "status": "Open",
                                           "category": "Custom"})
    assert Finding.query.count() == 0 and r.status_code == 200


def test_live_gate_route(client, login):
    user = login()
    ok = client.post("/go", data={"dork": "site:example.com filetype:pdf", "engine": "google"})
    assert ok.status_code == 303 and ok.headers["Location"].startswith("https://www.google.com/search?q=")
    assert client.post("/go", data={"dork": "site:target.test filetype:sql"}).status_code == 403   # leak hunt, no permission
    assert client.post("/go", data={"dork": "filetype:env"}).status_code == 403
    assert client.post("/go", data={"dork": "site:target.test annual report"}).status_code == 303  # information: allowed
    make_engagement(user, "target.test", signed=False)
    assert client.post("/go", data={"dork": "site:target.test annual report"}).status_code == 403  # declared target, unsigned
    assert Query.query.filter_by(action="open").count() == 2          # only the allowed searches were logged
    assert client.post("/go", data={"dork": "intitle:\"dorking panel\""}).status_code == 303   # research is allowed
    yt = client.post("/go", data={"dork": "elden ring guide", "engine": "youtube"})
    assert yt.status_code == 303 and yt.headers["Location"].startswith("https://www.youtube.com/results?search_query=")
    weird = client.post("/go", data={"dork": "site:example.com", "engine": "https://evil.com"})
    assert weird.headers["Location"].startswith("https://www.google.com/")   # no open redirect


def test_csv_formula_guard(client, login):
    for bad in ["=HYPERLINK(1)", "+1", "-2", "@SUM(A1)", "\tx"]:
        assert safe_cell(bad).startswith("'")
    user = login()
    e = make_engagement(user, "acme.test")
    client.post("/findings/new", data={"engagement_id": e.id, "title": "=cmd()", "severity": "High", "status": "Open",
                                       "category": "Custom"})
    body = client.get("/reports/findings.csv").data.decode("utf-8-sig")
    assert "\"'=cmd()\"" in body


def test_security_headers(client):
    h = client.get("/auth/login").headers
    assert "script-src 'self'" in h["Content-Security-Policy"] and "frame-ancestors 'none'" in h["Content-Security-Policy"]
    assert h["X-Frame-Options"] == "DENY" and h["X-Content-Type-Options"] == "nosniff"


def test_logout_needs_post_and_no_open_redirect(client, login):
    login()
    assert client.get("/auth/logout").status_code == 405
    client.post("/auth/logout")
    make_user("carol")
    r = client.post("/auth/login?next=https://evil.com/", data={"identity": "carol", "password": "Password123"})
    assert r.headers["Location"] == "/"


def test_password_hashed_and_change_needs_current(client, login):
    user = login("dave")
    assert "Password123" not in user.password_hash
    client.post("/account/password", data={"pw-current": "wrong", "pw-new": "NewPass123", "pw-confirm": "NewPass123"})
    assert user.check_password("Password123")
    client.post("/account/password", data={"pw-current": "Password123", "pw-new": "NewPass123", "pw-confirm": "NewPass123"})
    assert user.check_password("NewPass123")
