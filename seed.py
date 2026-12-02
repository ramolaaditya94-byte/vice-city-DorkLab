"""Load the playbook library, and optionally a demo account with engagements, findings and a week of activity.

    python seed.py          -> playbooks only (also done automatically at start-up)
    python seed.py --demo   -> playbooks + demo account 'demo'
"""
import hashlib
import hmac
import random
import sys
from datetime import date, timedelta

from flask import current_app

from database import db
from models import Engagement, Finding, Playbook, Query, User, now_local
from utils.dorks import operators_in
from utils.playbooks_data import PLAYBOOKS

DEMO_USER, DEMO_PASSWORD = "demo", "DorkLab@2026"


def seed_playbooks() -> int:
    existing = {p.title for p in Playbook.query.all()}
    added = 0
    for p in PLAYBOOKS:
        if p["title"] not in existing:
            db.session.add(Playbook(**p))
            added += 1
    db.session.commit()
    return added


def seed_demo() -> str:
    if User.query.filter_by(username=DEMO_USER).first():
        return "Demo account already exists."
    seed_account(DEMO_USER, DEMO_PASSWORD, "Demo Student", "demo@example.com")
    return f"Demo account created: username '{DEMO_USER}', password '{DEMO_PASSWORD}'."


def seed_owner(username: str, password: str, full_name: str = "") -> bool:
    """The site owner's Developer account, rebuilt at every start on a server whose storage is wiped (Render free).
    Username and password come from the OWNER_USERNAME and OWNER_PASSWORD environment variables, never from code."""
    username = (username or "").strip()
    if not username or len(password or "") < 8 or User.query.filter_by(username=username).first():
        return False
    user = seed_account(username, password, (full_name or username).strip(), f"{username.lower()}@owner.dorklab")
    # The free server wipes its database on every restart. A session token derived from the server's secret key and
    # the owner's credentials is the same after each rebuild, so the owner stays signed in through a restart.
    key = str(current_app.config.get("SECRET_KEY") or "").encode()
    user.session_token = hmac.new(key, f"owner:{username}:{password}".encode(), hashlib.sha256).hexdigest()[:48]
    db.session.commit()
    return True


def seed_account(username: str, password: str, full_name: str, email: str) -> User:
    """A Developer account with three sample engagements, five findings and a week of query activity."""
    user = User(username=username, email=email, full_name=full_name, role="developer")
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    today = date.today()

    # .test is reserved (RFC 2606) and can never be a real website, so the demo targets no one.
    lab = Engagement(user_id=user.id, name="Practice Lab", owner="IANA reserved example domains",
                     scope="example.com", authorised_by="Lab Instructor", auth_reference="Course practical sheet",
                     signed_on=today - timedelta(days=9), confirmed=True, starts_on=today - timedelta(days=9),
                     ends_on=today + timedelta(days=30), notes="Warm-up engagement used for learning each operator.")
    own = Engagement(user_id=user.id, name="My portfolio site", owner="Demo Student (site owner)",
                     scope="dorklab-demo.test", authorised_by="Demo Student", auth_reference="I own this domain",
                     signed_on=today - timedelta(days=4), confirmed=True, starts_on=today - timedelta(days=4),
                     ends_on=today + timedelta(days=20), notes="Self-assessment of my own website before it goes live.")
    pending = Engagement(user_id=user.id, name="Client site (awaiting permission)", owner="Pending Client Ltd",
                         scope="pending-client.test", notes="Waiting for the written permission e-mail. Live search stays blocked.")
    db.session.add_all([lab, own, pending])
    db.session.flush()

    rnd = random.Random(7)
    samples = [
        ("site:example.com filetype:pdf", "Exposed Documents", "studio", lab.id),
        ('site:example.com intitle:"index of"', "Directory Listings", "playbook", lab.id),
        ("site:example.com (filetype:env OR filetype:ini OR filetype:yml)", "Configuration Files", "playbook", lab.id),
        ('site:example.com intitle:"login"', "Login Pages", "studio", lab.id),
        ("site:example.com inurl:admin", "Login Pages", "assistant", lab.id),
        ("site:dorklab-demo.test (filetype:bak OR filetype:old OR filetype:zip)", "Backup Files", "recon", own.id),
        ("site:dorklab-demo.test filetype:log", "Log Files", "recon", own.id),
        ("site:*.dorklab-demo.test -www", "Attack Surface", "recon", own.id),
        ('site:example.com intext:"stack trace"', "Error Pages", "studio", lab.id),
        ("site:example.com filetype:xlsx after:2026-01-01", "Exposed Documents", "studio", lab.id),
        ('site:example.com inurl:".git" intitle:"index of"', "Source Code Exposure", "assistant", lab.id),
    ]
    now = now_local()
    for day in range(7):
        for _ in range(rnd.randint(2, 6)):
            dork, cat, src, eid = rnd.choice(samples)
            db.session.add(Query(user_id=user.id, engagement_id=eid, dork=dork, category=cat, operators=operators_in(dork),
                                 source=src, action=rnd.choice(["copy", "open", "open"]),
                                 created_at=now - timedelta(days=day, hours=rnd.randint(0, 8), minutes=rnd.randint(0, 59))))
    pins = [
        ("Monthly PDF check", "site:example.com filetype:pdf", "Exposed Documents", "Run on the 1st of every month.", lab.id),
        ("Open folders", 'site:example.com intitle:"index of"', "Directory Listings", "Fix: autoindex off.", lab.id),
        ("Leaked config files", "site:example.com (filetype:env OR filetype:ini OR filetype:yml)", "Configuration Files",
         "Rotate keys if anything shows up.", lab.id),
        ("Portfolio backups", "site:dorklab-demo.test (filetype:bak OR filetype:zip)", "Backup Files", "", own.id),
        ("Error pages", 'site:example.com intext:"stack trace"', "Error Pages", "Debug mode must be off.", lab.id),
    ]
    for i, (label, dork, cat, notes, eid) in enumerate(pins):
        db.session.add(Query(user_id=user.id, engagement_id=eid, dork=dork, category=cat, operators=operators_in(dork),
                             source="vault", action="save", pinned=True, label=label, notes=notes,
                             created_at=now - timedelta(days=i, hours=1)))

    findings = [
        (lab, "Open directory listing on /uploads/", "https://example.com/uploads/", 'site:example.com intitle:"index of"',
         "Directory Listings", "High", "Open", "The uploads folder shows a raw list of 214 files, including scanned ID cards.",
         "Turn off directory listing (autoindex off) and move private uploads behind a login."),
        (lab, "Environment file indexed", "https://example.com/.env", "site:example.com filetype:env",
         "Configuration Files", "Critical", "Reported", "A .env file with a database password and a mail API key is indexed.",
         "Delete the file from the web root, rotate both secrets and request removal from the search index."),
        (lab, "Stack trace on the login page", "https://example.com/login?debug=1", 'site:example.com intext:"stack trace"',
         "Error Pages", "Medium", "Fixed", "The login page printed a full framework stack trace with file paths.",
         "Debug mode switched off in production; a generic error page is now shown."),
        (own, "Old site backup archive", "https://dorklab-demo.test/backup-2025.zip",
         "site:dorklab-demo.test (filetype:bak OR filetype:zip)", "Backup Files", "High", "Open",
         "A zip of the previous version of the site, including the contact-form database, is downloadable.",
         "Delete the archive and keep backups outside the web root."),
        (own, "Staging subdomain indexed", "https://staging.dorklab-demo.test/", "site:*.dorklab-demo.test -www",
         "Attack Surface", "Low", "Open", "The staging copy of the site is public and indexed.",
         "Protect staging with a password and add a noindex header."),
    ]
    for i, (eng, title, url, dork, cat, sev, status, desc, fix) in enumerate(findings):
        ts = now - timedelta(days=6 - i, hours=3)
        db.session.add(Finding(user_id=user.id, engagement_id=eng.id, title=title, url=url, dork=dork, category=cat,
                               severity=sev, status=status, description=desc, remediation=fix,
                               created_at=ts, updated_at=ts))
    db.session.commit()
    return user


if __name__ == "__main__":
    from app import create_app
    app = create_app()
    with app.app_context():
        seed_playbooks()
        print(f"Playbook library ready: {Playbook.query.count()} playbooks.")
        if "--demo" in sys.argv:
            print(seed_demo())
