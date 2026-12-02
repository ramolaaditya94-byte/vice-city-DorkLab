"""DorkLab: Advanced Google Dorking Panel with AI Integration (version 2).

Run with:  python app.py      (or double-click start.bat on Windows)
"""
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:  # python-dotenv is optional
    pass

from flask import Flask, render_template

from config import Config, TestConfig
from database import csrf, db, login_manager


def create_app(config_name: str = "default") -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(TestConfig if config_name == "testing" else Config)
    Path(app.instance_path).mkdir(exist_ok=True)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please sign in to continue."
    login_manager.login_message_category = "info"
    # "basic", not "strong": strong signs you out whenever your IP address changes between two clicks, which
    # happens on college Wi-Fi, mobile data and behind Render's proxies.
    login_manager.session_protection = "basic"

    from models import User

    @login_manager.user_loader
    def load_user(token):
        return User.query.filter_by(session_token=str(token)).first() if token else None

    if app.config["PUBLIC_SERVER"]:
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)   # Render sits behind one proxy

    from routes import (academy, account, assistant, auth, dashboard, engagements, findings, live, playbooks, reports,
                        studio, vault)
    for module in (auth, dashboard, studio, playbooks, academy, assistant, engagements, findings, reports, vault, account,
                   live):
        app.register_blueprint(module.bp)

    @app.context_processor
    def inject_globals():
        from flask_login import current_user
        theme = current_user.theme if current_user.is_authenticated else "dark"
        return {"theme": theme, "app_name": "DorkLab", "ai_enabled": bool(app.config.get("AI_API_KEY")),
                "public_server": app.config["PUBLIC_SERVER"],
                "is_dev": current_user.is_authenticated and current_user.is_developer}

    from flask import g

    from utils import gate
    from utils.dorks import explain
    from models import SEVERITIES, STATUSES
    app.jinja_env.globals["explain"] = explain   # used by the query highlighter in templates
    app.jinja_env.globals.update(SEVERITIES=SEVERITIES, STATUSES=STATUSES)

    @app.template_global()
    def is_sample(row) -> bool:
        """True for records that came with the demo account: they were written when the account was created (or
        backdated to before it), so anything the person does later is never labelled as sample data."""
        from datetime import timedelta

        from flask_login import current_user
        made = getattr(row, "created_at", None)
        return bool(made and current_user.is_authenticated and made <= current_user.created_at + timedelta(seconds=5))

    @app.template_global()
    def live_verdict(dork):
        """Live Gate verdict for a dork, so templates can disable Open buttons that the server would block."""
        if "engagements" not in g:
            from routes.common import my_engagements
            g.engagements = my_engagements()
        return gate.check(dork, g.engagements)

    @app.template_filter("ago")
    def ago(dt):
        """'just now', '5 min ago', '3 h ago', 'yesterday', '4 d ago', or the date."""
        if not dt:
            return ""
        secs = (datetime.now() - dt).total_seconds()
        if secs < 60:
            return "just now"
        if secs < 3600:
            return f"{int(secs // 60)} min ago"
        if secs < 86400:
            return f"{int(secs // 3600)} h ago"
        if secs < 172800:
            return "yesterday"
        if secs < 7 * 86400:
            return f"{int(secs // 86400)} d ago"
        return dt.strftime("%d %b %Y")

    @app.template_filter("when")
    def when(dt):
        return dt.strftime("%d %b %Y, %H:%M") if dt else ""

    @app.after_request
    def security_headers(resp):
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; "
            # the Live Gate form posts to /go, which redirects to one of these three search engines
            "form-action 'self' https://www.google.com https://www.bing.com https://duckduckgo.com https://www.youtube.com")
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        return resp

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("errors/error.html", code=404, title="Page not found",
                               message="This page does not exist, or it belongs to another account."), 404

    @app.errorhandler(403)
    def forbidden(_e):
        return render_template("errors/error.html", code=403, title="Developer mode only",
                               message="AI features are available in Developer mode. Unlock it from your Account page "
                                       "with the developer access code."), 403

    @app.errorhandler(429)
    def too_many(_e):
        return render_template("errors/error.html", code=429, title="Too many attempts",
                               message="Too many failed sign-ins from this network. Wait 10 minutes and try again."), 429

    @app.errorhandler(413)
    def too_large(_e):
        return render_template("errors/error.html", code=413, title="Request too large",
                               message="The request was larger than 1 MB."), 413

    @app.errorhandler(500)
    def server_error(_e):
        return render_template("errors/error.html", code=500, title="Something went wrong",
                               message="An unexpected error happened. Please try again."), 500

    with app.app_context():
        db.create_all()
        from seed import seed_owner, seed_playbooks
        seed_playbooks()
        seed_owner(app.config.get("OWNER_USERNAME", ""), app.config.get("OWNER_PASSWORD", ""),
                   app.config.get("OWNER_NAME", ""))
    return app


def _free_port(start: int) -> int:
    """Use the requested port, or the next free one if another program already uses it."""
    import socket
    for port in range(start, start + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start


if __name__ == "__main__":
    port = _free_port(int(os.environ.get("PORT", "5000")))
    application = create_app()
    url = f"http://127.0.0.1:{port}"
    print(f"\n  DorkLab is running:  {url}\n  Keep this window open. Press Ctrl+C to stop.\n")
    if os.environ.get("DORKLAB_OPEN_BROWSER") == "1":
        import threading
        import webbrowser
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    try:
        from waitress import serve          # production-grade WSGI server, works on Windows
        serve(application, host="127.0.0.1", port=port, threads=8, ident="DorkLab")
    except ImportError:
        application.run(host="127.0.0.1", port=port, debug=False)
