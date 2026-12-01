"""Application settings. Values can be overridden in a .env file (see .env.example)."""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"


def _secret_key() -> str:
    """Use SECRET_KEY from the environment, or create one and keep it in instance/secret.key."""
    key = os.environ.get("SECRET_KEY")
    if key:
        return key
    INSTANCE_DIR.mkdir(exist_ok=True)
    path = INSTANCE_DIR / "secret.key"
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip()


class Config:
    SECRET_KEY = _secret_key()
    SQLALCHEMY_DATABASE_URI = "sqlite:///" + (INSTANCE_DIR / "dorklab.db").as_posix()   # forward slashes work on Windows too
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024          # 1 MB request limit
    WTF_CSRF_TIME_LIMIT = None                    # token valid for the whole session
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_HTTPONLY = True
    PER_PAGE = 10
    AI_API_KEY = os.environ.get("AI_API_KEY", "").strip()          # optional Gemini key
    AI_MODEL = os.environ.get("AI_MODEL", "gemini-flash-latest")   # alias that always points to the newest Flash model
    # Secret code that turns an account into Developer mode (AI features). Empty = developer sign-up is off.
    DEV_ACCESS_CODE = os.environ.get("DEV_ACCESS_CODE", "").strip()
    # Optional: run dorks inside DorkLab with Google's Programmable Search API (brief: "or via the Custom Search API").
    GOOGLE_CSE_KEY = os.environ.get("GOOGLE_CSE_KEY", "").strip()
    GOOGLE_CSE_ID = os.environ.get("GOOGLE_CSE_ID", "").strip()
    # Optional owner account rebuilt at every start (for hosts that wipe storage, such as Render's free plan).
    OWNER_USERNAME = os.environ.get("OWNER_USERNAME", "").strip()
    OWNER_PASSWORD = os.environ.get("OWNER_PASSWORD", "")
    OWNER_NAME = os.environ.get("OWNER_NAME", "").strip()
    # Render sets RENDER=true. On a public server: secure cookies, proxy headers and a reset notice.
    PUBLIC_SERVER = bool(os.environ.get("RENDER") or os.environ.get("PUBLIC_SERVER"))
    SESSION_COOKIE_SECURE = PUBLIC_SERVER
    REMEMBER_COOKIE_SECURE = PUBLIC_SERVER
    TESTING = False


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    AI_API_KEY = ""
    DEV_ACCESS_CODE = "dev-code-for-tests"
    OWNER_USERNAME = OWNER_PASSWORD = OWNER_NAME = ""
    GOOGLE_CSE_KEY = GOOGLE_CSE_ID = ""
    PUBLIC_SERVER = False
    SESSION_COOKIE_SECURE = REMEMBER_COOKIE_SECURE = False
