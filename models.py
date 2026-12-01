"""DorkLab data model: five tables built around an engagement (an authorised assessment).

    users        accounts, mode (user or developer) and personal preferences
    engagements  an assessment: owner, authorised scope domains and the signed authorisation note
    queries      every query a user copies, opens, generates or pins (pinned rows form the Query Vault)
    findings     exposures the user records, with severity, status and remediation
    playbooks    the read-only teaching library of dork templates
"""
import secrets
from datetime import date, datetime

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from database import db

SEVERITIES = ["Critical", "High", "Medium", "Low", "Info"]
STATUSES = ["Open", "Reported", "Fixed", "False positive"]
SOURCES = ["studio", "playbook", "assistant", "recon", "vault"]
ACTIONS = ["copy", "open", "save", "run"]


def now_local() -> datetime:
    """Laptop clock time. DorkLab runs on one machine, so times are shown exactly as stored."""
    return datetime.now().replace(microsecond=0)


class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(32), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(80), nullable=False, default="")
    password_hash = db.Column(db.String(255), nullable=False)
    theme = db.Column(db.String(10), nullable=False, default="dark")
    role = db.Column(db.String(10), nullable=False, default="user")          # user | developer
    # Random token stored in the session cookie instead of the numeric id. If the database is ever reset,
    # ids start again at 1, but old cookies can never match a new account's token.
    session_token = db.Column(db.String(64), unique=True, nullable=False, default=lambda: secrets.token_hex(24))
    created_at = db.Column(db.DateTime, nullable=False, default=now_local)

    engagements = db.relationship("Engagement", backref="user", cascade="all, delete-orphan", passive_deletes=True)
    queries = db.relationship("Query", backref="user", cascade="all, delete-orphan", passive_deletes=True)
    findings = db.relationship("Finding", backref="user", cascade="all, delete-orphan", passive_deletes=True)

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def display_name(self) -> str:
        return self.full_name or self.username

    @property
    def is_developer(self) -> bool:
        return self.role == "developer"

    def get_id(self) -> str:
        return self.session_token

    def rotate_token(self) -> None:
        """Sign this account out everywhere (used after a password change)."""
        self.session_token = secrets.token_hex(24)


class Engagement(db.Model):
    """One assessment. Live searching against its domains is allowed only after the note is signed."""
    __tablename__ = "engagements"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    owner = db.Column(db.String(120), nullable=False, default="")          # organisation that owns the domains
    scope = db.Column(db.String(500), nullable=False, default="")          # comma-separated domains
    authorised_by = db.Column(db.String(120), nullable=False, default="")  # person who gave permission
    auth_reference = db.Column(db.String(200), nullable=False, default="")  # e.g. "E-mail dated 28 Nov 2026"
    signed_on = db.Column(db.Date, nullable=True)
    confirmed = db.Column(db.Boolean, nullable=False, default=False)       # student ticked the declaration
    starts_on = db.Column(db.Date, nullable=True)
    ends_on = db.Column(db.Date, nullable=True)
    status = db.Column(db.String(10), nullable=False, default="Active")    # Active | Closed
    notes = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, nullable=False, default=now_local)

    queries = db.relationship("Query", backref="engagement", passive_deletes=True)
    findings = db.relationship("Finding", backref="engagement", cascade="all, delete-orphan", passive_deletes=True)

    @property
    def domains(self) -> list[str]:
        return [d.strip() for d in self.scope.split(",") if d.strip()]

    @property
    def is_signed(self) -> bool:
        return bool(self.confirmed and self.authorised_by.strip() and self.signed_on)

    @property
    def in_window(self) -> bool:
        today = date.today()
        return (not self.starts_on or self.starts_on <= today) and (not self.ends_on or today <= self.ends_on)

    @property
    def is_live(self) -> bool:
        """True when live searching is allowed: signed, active and inside its testing window."""
        return self.is_signed and self.status == "Active" and self.in_window

    @property
    def gate_reason(self) -> str:
        if not self.is_signed:
            return "Authorisation note not signed"
        if self.status != "Active":
            return "Engagement closed"
        if not self.in_window:
            return "Outside the testing window"
        return "Cleared for live testing"


class Query(db.Model):
    """Every query used. Pinned rows (with a label) make up the Query Vault."""
    __tablename__ = "queries"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    engagement_id = db.Column(db.Integer, db.ForeignKey("engagements.id", ondelete="SET NULL"), nullable=True)
    dork = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(64), nullable=False, default="Custom")
    operators = db.Column(db.String(200), nullable=False, default="")
    source = db.Column(db.String(12), nullable=False, default="studio")   # studio|playbook|assistant|recon|vault
    action = db.Column(db.String(8), nullable=False, default="copy")      # copy|open|save|run
    pinned = db.Column(db.Boolean, nullable=False, default=False)
    label = db.Column(db.String(160), nullable=False, default="")
    notes = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, nullable=False, default=now_local, index=True)

    __table_args__ = (db.Index("ix_queries_user_created", "user_id", "created_at"),
                      db.Index("ix_queries_user_pinned", "user_id", "pinned"))


class Finding(db.Model):
    __tablename__ = "findings"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    engagement_id = db.Column(db.Integer, db.ForeignKey("engagements.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    url = db.Column(db.String(500), nullable=False, default="")
    dork = db.Column(db.Text, nullable=False, default="")
    category = db.Column(db.String(64), nullable=False, default="Custom")
    severity = db.Column(db.String(10), nullable=False, default="Medium")
    status = db.Column(db.String(16), nullable=False, default="Open")
    description = db.Column(db.Text, nullable=False, default="")
    remediation = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, nullable=False, default=now_local)
    updated_at = db.Column(db.DateTime, nullable=False, default=now_local, onupdate=now_local)


class Playbook(db.Model):
    """Read-only teaching templates. Every dork uses the placeholder domain example.com."""
    __tablename__ = "playbooks"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False, unique=True)
    category = db.Column(db.String(64), nullable=False, index=True)
    dork = db.Column(db.String(300), nullable=False)
    description = db.Column(db.Text, nullable=False)
    purpose = db.Column(db.Text, nullable=False)
    remediation = db.Column(db.Text, nullable=False)
    severity = db.Column(db.String(10), nullable=False)          # same scale as findings
