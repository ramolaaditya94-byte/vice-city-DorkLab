"""The Live Gate route. Every 'Open in search engine' button posts here instead of linking out directly.

The server checks the query against the user's signed engagements, logs it, and only then redirects to the
search engine. A blocked query gets an explanation page instead (HTTP 403).
"""
from flask import Blueprint, redirect, render_template, request
from flask_login import login_required

from models import SOURCES
from routes.common import log_query, my_engagements
from utils import gate
from utils.dorks import ENGINES, search_url

bp = Blueprint("live", __name__)


@bp.route("/go", methods=["POST"])
@login_required
def go():
    dork = request.form.get("dork", "").strip()[:500]
    engine = request.form.get("engine", "google")
    engine = engine if engine in ENGINES else "google"
    source = request.form.get("source", "studio")
    if engine == "youtube":            # YouTube only searches videos, so it can never reach a target's files
        verdict = {"ok": True, "engagement_id": None}
    else:
        verdict = gate.check(dork, my_engagements())
    if not verdict["ok"]:
        return render_template("live_blocked.html", dork=dork, verdict=verdict), 403
    log_query(dork, source if source in SOURCES else "studio", "open", request.form.get("category", "Custom"),
              engagement_id=verdict["engagement_id"])
    return redirect(search_url(dork, engine), code=303)
