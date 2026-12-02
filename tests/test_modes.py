"""User and Developer modes, AI Quick Query, token sessions and the sign-in limiter."""
from models import User
from utils import ratelimit
from utils.assistant import chat
from utils.planner import builtin_plan


def register(client, username, mode="user", code=""):
    return client.post("/auth/register", data={"full_name": username.title(), "username": username,
                                               "email": f"{username}@example.com", "password": "Password123",
                                               "confirm": "Password123", "account_type": mode, "dev_code": code})


def test_user_mode_has_no_ai(client, login):
    login()
    assert client.get("/assistant/").status_code == 403
    assert client.post("/assistant/api/chat", json={"message": "backups"}).status_code == 403
    page = client.get("/studio/").data          # User mode never sees the AI drawer at all
    assert b"AI Quick Query" not in page and b'id="ai-form"' not in page


def test_developer_signup_needs_the_code(client):
    r = register(client, "eve", "developer", "wrong")
    assert b"Wrong developer access code" in r.data and User.query.count() == 0
    r = register(client, "dev", "developer", "dev-code-for-tests")
    assert r.status_code == 302 and User.query.filter_by(username="dev").one().is_developer
    assert b'id="ai-form"' in client.get("/studio/").data
    assert client.get("/assistant/").status_code == 200


def test_switch_modes_from_account(client, login):
    user = login()
    client.post("/account/mode", data={"code": "nope"})
    assert not user.is_developer
    client.post("/account/mode", data={"code": "dev-code-for-tests"})
    assert user.is_developer
    client.post("/account/mode", data={"to": "user"})
    assert not user.is_developer


def test_chat_endpoint_and_suggestions(client, login):
    login("devi", role="developer")
    r = client.post("/assistant/api/chat", json={"message": "hey"}).get_json()
    assert r["reply"].startswith("Hey") and r["suggestions"] == []
    r = client.post("/assistant/api/chat", json={"message": "i want dorking panel related in google"}).get_json()
    assert [s["engine"] for s in r["suggestions"]] == ["google", "google", "google"]
    g = r["suggestions"][0]
    assert g["query"] == 'site:github.com "google dorking" (panel OR tool OR dashboard)'
    assert g["gate"]["ok"] and g["gate"]["level"] == "research" and g["fields"]["site"] == "github.com"
    assert all(s["fields"]["site"] or s["fields"]["filetype"] for s in r["suggestions"])     # real dorks, not keywords
    r = client.post("/assistant/api/chat", json={"message": "Interstellar movie"}).get_json()
    assert {s["engine"] for s in r["suggestions"]} == {"google", "youtube"}
    assert r["suggestions"][0]["query"] == "site:imdb.com intitle:interstellar" and r["suggestions"][0]["gate"]["ok"]
    assert r["suggestions"][-1]["query"] == 'intitle:"interstellar" official trailer'
    assert client.post("/assistant/api/chat", json={"message": ""}).status_code == 400
    r = client.post("/assistant/api/chat", json={"message": "open folders on someone.test"}).get_json()
    assert r["suggestions"][0]["fields"]["site"] == "someone.test" and not r["suggestions"][0]["gate"]["ok"]


def test_chat_knowledge_examples_and_piracy():
    assert "operators" in chat("What is Google dorking?")["reply"]
    ex = chat("Show example dorks for finding PDF reports")["suggestions"]
    assert len(ex) == 2 and all(s["engine"] == "google" for s in ex)
    assert len(chat("Show example dorks to check my own site for open folders")["suggestions"]) == 2
    p = chat("atomic habits pdf free download")
    assert "can't build searches for pirated" in p["reply"]
    assert all("pdf" not in s["query"] and "download" not in s["query"] for s in p["suggestions"])
    d = chat('site:example.com intitle:"index of" -test')
    assert d["suggestions"][0]["query"] == 'site:example.com intitle:"index of" -test'


def test_builtin_planner_examples():
    p = builtin_plan("Leaked config files with passwords", "acme.test")
    assert p["fields"]["filetype"] == "env" and p["fields"]["intext"] == "password" and p["fields"]["site"] == "acme.test"
    p = builtin_plan("Open folders with backups")
    assert p["fields"]["intitle"] == "index of" and p["fields"]["filetype"] == "bak"
    p = builtin_plan("exposed .git folder")
    assert p["fields"]["inurl"] == ".git" and p["category"] == "Source Code Exposure"
    assert chat("admin login pages on my site", "not a domain!")["suggestions"][0]["fields"]["site"] == "example.com"


def test_gemini_failure_falls_back_and_shows_reason(monkeypatch):
    import utils.assistant as assistant
    monkeypatch.setattr(assistant, "call_gemini", lambda *a, **k: (None, "m: HTTP 401 UNAUTHENTICATED"))
    r = chat("interstellar movie", "example.com", api_key="bad-key", model="m")
    assert r["engine"] == "Built-in mode" and r["suggestions"]
    assert r["engine_detail"].startswith("Gemini was not used: m: HTTP 401")      # the technical reason stays available


def test_gemini_success_and_model_fallback(monkeypatch):
    import io, json, urllib.error
    import utils.planner as planner
    calls = []

    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_urlopen(req, timeout):
        calls.append(req.full_url)
        assert req.get_header("X-goog-api-key") == "AQ.key" and "key=" not in req.full_url
        if "flash-latest" in req.full_url:          # pretend the alias is missing -> 404 -> fallback model
            raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, io.BytesIO(b'{"error":{"status":"NOT_FOUND"}}'))
        out = {"reply": "Here you go", "suggestions": [
            {"engine": "google", "title": "Env files", "category": "Configuration Files",
             "fields": {"site": "example.com", "filetype": "env", "intext": "password"}},
            {"engine": "youtube", "title": "Videos", "query": "env file security"}]}
        body = {"candidates": [{"content": {"parts": [{"thought": True, "text": "thinking..."}, {"text": json.dumps(out)}]}}]}
        return Resp(json.dumps(body).encode())

    monkeypatch.setattr(planner.urllib.request, "urlopen", fake_urlopen)
    r = chat("leaked env files", "example.com", api_key=" AQ.key ", model="gemini-flash-latest")
    assert r["engine"].startswith("Gemini") and r["reply"] == "Here you go"
    assert r["suggestions"][0]["query"] == "site:example.com filetype:env intext:password"
    assert r["suggestions"][1] == {"engine": "youtube", "title": "Videos", "query": "env file security"}
    assert len(calls) == 2 and "gemini-2.5-flash" in calls[1]


def test_session_cookie_uses_random_token(client, login):
    user = login()
    assert user.get_id() == user.session_token and not user.get_id().isdigit()
    client.post("/account/password", data={"pw-current": "Password123", "pw-new": "NewPass123", "pw-confirm": "NewPass123"})
    assert client.get("/").status_code == 200          # the browser that changed it stays signed in
    other = client.application.test_client()
    other.post("/auth/login", data={"identity": "alice", "password": "NewPass123"})
    old_token = user.session_token
    client.post("/account/password", data={"pw-current": "NewPass123", "pw-new": "Third123x", "pw-confirm": "Third123x"})
    assert user.session_token != old_token
    from flask import g
    g.pop("_login_user", None)       # the test keeps one app context open; a real request starts with an empty g
    assert other.get("/").status_code == 302           # other devices were signed out


def test_login_rate_limit(client):
    ratelimit._failures.clear()
    for _ in range(ratelimit.MAX_FAILURES):
        client.post("/auth/login", data={"identity": "ghost", "password": "x"})
    assert client.post("/auth/login", data={"identity": "ghost", "password": "x"}).status_code == 429
    ratelimit._failures.clear()


def test_owner_account_rebuilt_at_start(app):
    from seed import seed_owner
    assert not seed_owner("boss", "short")                    # password too short: nothing created
    assert seed_owner("apollo_hex", "LongEnough1", "Aditya Ramola")
    owner = User.query.filter_by(username="apollo_hex").one()
    assert owner.is_developer and owner.check_password("LongEnough1") and owner.full_name == "Aditya Ramola"
    assert len(owner.engagements) == 3 and len(owner.findings) == 5
    assert not seed_owner("apollo_hex", "LongEnough1")         # second start: already there, unchanged


def test_articles_papers_and_comics_get_real_dorks():
    q = [x["query"] for x in chat("superman article")["suggestions"]]
    assert q[0] == "site:wikipedia.org intitle:superman" and q[1] == 'site:medium.com "superman"'
    assert "after:" in q[2] and q[-1] == 'intitle:"superman" explained'
    q = [x["query"] for x in chat("articles about black holes")["suggestions"]]
    assert q[0] == 'site:wikipedia.org intitle:"black holes"'
    q = [x["query"] for x in chat("research papers on quantum computing")["suggestions"]]
    assert q[0].startswith('filetype:pdf "quantum computing"') and q[1] == 'site:arxiv.org "quantum computing"'
    assert chat("batman comics")["suggestions"][0]["query"] == 'site:fandom.com "batman"'
