"""End-to-end behaviour of every module."""
from datetime import date, timedelta

from database import db
from models import Engagement, Finding, Playbook, Query
from tests.conftest import make_engagement
from utils import gate


def test_register_lands_on_engagements(client):
    r = client.post("/auth/register", data={"full_name": "Aditya Ramola", "username": "aditya",
                                            "email": "aditya@example.com", "password": "Password123",
                                            "confirm": "Password123"})
    assert r.status_code == 302 and r.headers["Location"].endswith("/engagements/")


def test_register_validation(client, login):
    login("taken")
    client.post("/auth/logout")
    r = client.post("/auth/register", data={"full_name": "X", "username": "TAKEN", "email": "n@example.com",
                                            "password": "short", "confirm": "short"})
    assert b"already taken" in r.data and b"at least 8" in r.data


def test_every_page_renders(client, login):
    user = login()
    e = make_engagement(user, "acme.test")
    for url in ["/", "/studio/", "/playbooks/", "/playbooks/?severity=Critical", "/engagements/",
                "/engagements/new", f"/engagements/{e.id}", f"/engagements/{e.id}/edit", f"/engagements/{e.id}/recon",
                "/findings/", "/findings/new", "/reports/", "/vault/", "/vault/?tab=log", "/account/"]:
        assert client.get(url).status_code == 200, url


def test_playbooks_seeded(app):
    items = Playbook.query.all()
    assert len(items) == 24 and len({p.category for p in items}) == 15
    practice = [p for p in items if p.category != "OSINT Research"]
    assert len(practice) == 18 and all("example.com" in p.dork for p in practice)
    research = [p for p in items if p.category == "OSINT Research"]
    assert len(research) == 6 and all(gate.check(p.dork, [])["ok"] for p in research)
    assert {p.severity for p in items} <= {"Critical", "High", "Medium", "Low", "Info"}


def test_engagement_lifecycle(client, login):
    login()
    r = client.post("/engagements/new", data={"name": "Site review", "owner": "Acme", "scope": "https://www.acme.test/, bad domain!"})
    assert b"Not a valid domain" in r.data
    client.post("/engagements/new", data={"name": "Site review", "owner": "Acme", "scope": "https://www.acme.test/ shop.acme.test"})
    e = Engagement.query.one()
    assert e.domains == ["www.acme.test", "shop.acme.test"] and not e.is_live
    assert client.post("/go", data={"dork": "site:shop.acme.test"}).status_code == 403
    # declaration box is mandatory
    client.post(f"/engagements/{e.id}/sign", data={"authorised_by": "Mr Owner", "auth_reference": "Mail",
                                                   "signed_on": date.today().isoformat()})
    assert not e.is_signed
    client.post(f"/engagements/{e.id}/sign", data={"authorised_by": "Mr Owner", "auth_reference": "Mail",
                                                   "signed_on": date.today().isoformat(), "confirmed": "y"})
    assert e.is_live
    assert client.post("/go", data={"dork": "site:shop.acme.test filetype:pdf"}).status_code == 303
    assert Query.query.filter_by(action="open").one().engagement_id == e.id
    # adding a domain removes the signature
    client.post(f"/engagements/{e.id}/edit", data={"name": "Site review", "scope": "www.acme.test shop.acme.test new.test"})
    assert not e.is_signed
    client.post(f"/engagements/{e.id}/status")
    assert e.status == "Closed"


def test_future_signature_rejected(client, login):
    user = login()
    e = make_engagement(user, "acme.test", signed=False)
    client.post(f"/engagements/{e.id}/sign", data={"authorised_by": "X", "auth_reference": "Y", "confirmed": "y",
                                                   "signed_on": (date.today() + timedelta(days=3)).isoformat()})
    assert not e.is_signed


def test_recon_pack_targets_domain(client, login):
    user = login()
    e = make_engagement(user, "acme.test")
    html = client.get(f"/engagements/{e.id}/recon").data.decode()
    assert "acme.test" in html and "example.com</span>" not in html
    assert html.count('class="recon-item') == 18


def test_findings_flow(client, login):
    user = login()
    e = make_engagement(user, "acme.test")
    r = client.post("/findings/new", data={"engagement_id": e.id, "title": "Open folder", "severity": "High",
                                           "status": "Open", "category": "Directory Listings", "url": "ftp://x"})
    assert b"Start the URL with" in r.data
    client.post("/findings/new", data={"engagement_id": e.id, "title": "Open folder", "severity": "High",
                                       "status": "Open", "category": "Directory Listings", "url": "https://acme.test/up/"})
    f = Finding.query.one()
    assert client.post(f"/findings/{f.id}/status", json={"status": "Fixed"}).get_json()["status"] == "Fixed"
    assert client.post(f"/findings/{f.id}/status", json={"status": "Gone"}).status_code == 400
    assert b"Open folder" in client.get("/findings/?severity=High").data
    pdf = client.get(f"/reports/engagement/{e.id}.pdf")
    assert pdf.mimetype == "application/pdf" and pdf.data.startswith(b"%PDF")


def test_vault_log_pin_edit_clear(client, login):
    login()
    assert client.post("/vault/api/log", json={}).status_code == 400
    r = client.post("/vault/api/log", json={"site": "example.com", "filetype": "pdf", "action": "copy"}).get_json()
    assert r["dork"] == "site:example.com filetype:pdf" and not r["pinned"]
    client.post("/vault/api/log", json={"dork": "site:example.com", "action": "save", "label": "Mine", "source": "playbook"})
    assert Query.query.filter_by(pinned=True).count() == 1
    qid = r["id"]
    assert client.post(f"/vault/{qid}/pin", headers={"X-Requested-With": "fetch"}).get_json()["pinned"]
    client.post(f"/vault/{qid}/edit", data={"label": "PDFs", "dork": "site:example.com filetype:pdf",
                                            "category": "Exposed Documents", "engagement_id": 0, "notes": "n"})
    assert db.session.get(Query, qid).label == "PDFs"
    for i in range(12):
        client.post("/vault/api/log", json={"dork": f"site:example.com w{i}"})
    assert b"Page 1 / 2" in client.get("/vault/?tab=log").data
    client.post("/vault/clear")
    assert Query.query.count() == 2 == Query.query.filter_by(pinned=True).count()


def test_studio_preview_includes_gate(client, login):
    login()
    r = client.post("/studio/api/preview", json={"site": "example.com", "filetype": "pdf"}).get_json()
    assert r["query"] == "site:example.com filetype:pdf" and r["gate"]["ok"]
    assert client.post("/studio/api/preview", json={"site": "someone.test"}).get_json()["gate"]["level"] == "research"
    assert not client.post("/studio/api/preview", json={"site": "someone.test", "filetype": "sql"}).get_json()["gate"]["ok"]


def test_assistant_explains_pasted_dork(client, login):
    login("devi", role="developer")
    r = client.post("/assistant/api/chat", json={"message": 'site:example.com intitle:"index of"'}).get_json()
    assert "Here is what that query does" in r["reply"] and r["suggestions"][0]["gate"]["ok"]


def test_theme_profile_and_exports(client, login):
    login()
    assert client.post("/account/theme", json={"theme": "light"}).get_json()["theme"] == "light"
    assert b'data-theme="light"' in client.get("/").data
    client.post("/account/", data={"full_name": "New Name", "theme": "dark"})
    assert b"New Name" in client.get("/account/").data
    assert client.get("/reports/queries.csv").mimetype == "text/csv"


def test_healthz_and_404(client):
    assert client.get("/healthz").get_json() == {"status": "ok"}
    assert client.get("/missing").status_code == 404
