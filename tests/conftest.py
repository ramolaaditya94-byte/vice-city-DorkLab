import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app  # noqa: E402
from database import db  # noqa: E402
from models import Engagement, User  # noqa: E402


@pytest.fixture()
def app():
    application = create_app("testing")
    with application.app_context():
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def make_user(username, password="Password123", role="user"):
    u = User(username=username, email=f"{username}@example.com", full_name=username.title(), role=role)
    u.set_password(password)
    db.session.add(u)
    db.session.commit()
    return u


def make_engagement(user, scope="acme.test", signed=True, **kw):
    e = Engagement(user_id=user.id, name=kw.pop("name", f"Eng {scope}"), scope=scope, **kw)
    if signed:
        e.authorised_by, e.auth_reference, e.signed_on, e.confirmed = "Owner", "E-mail", date.today() - timedelta(days=1), True
    db.session.add(e)
    db.session.commit()
    return e


@pytest.fixture()
def login(client):
    def _login(username="alice", password="Password123", role="user"):
        user = User.query.filter_by(username=username).first() or make_user(username, password, role)
        client.post("/auth/logout")
        client.post("/auth/login", data={"identity": username, "password": password})
        return user
    return _login
