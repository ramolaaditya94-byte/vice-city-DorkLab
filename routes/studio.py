"""Query Studio: the form-based dork builder with live preview, explanation and the Live Gate verdict."""
from flask import Blueprint, current_app, jsonify, render_template, request
from flask_login import login_required

from routes.common import CATEGORIES, log_query, my_engagements
from utils import cse, gate, simulator
from utils.dorks import FILETYPE_HINTS, OPERATOR_NOTES, build_query, explain, parse_dork, plain_words

bp = Blueprint("studio", __name__, url_prefix="/studio")
NOTE_KEYS = ("site", "filetype", "intitle", "inurl", "intext", "after", "before")


def cse_enabled() -> bool:
    return bool(current_app.config.get("GOOGLE_CSE_KEY") and current_app.config.get("GOOGLE_CSE_ID"))


@bp.route("/")
@login_required
def index():
    from models import Playbook
    starters = sorted(Playbook.query.all(), key=lambda p: (p.category, p.title))
    return render_template("studio.html", notes={k: OPERATOR_NOTES[k] for k in NOTE_KEYS}, categories=CATEGORIES,
                           filetypes=FILETYPE_HINTS, engagements=my_engagements(), starters=starters,
                           cse_enabled=cse_enabled())


@bp.route("/api/preview", methods=["POST"])
@login_required
def preview():
    data = request.get_json(silent=True) or {}
    out = build_query(data).to_dict()
    out["gate"] = gate.check(out["query"], my_engagements())
    out["plain"] = plain_words(out["query"])
    return jsonify(out)


def _with_gate(query: str) -> dict:
    out = explain(query)
    out["gate"] = gate.check(query, my_engagements())
    out["plain"] = plain_words(query)          # the same idea as an ordinary keyword search
    return out


@bp.route("/api/parse", methods=["POST"])
@login_required
def parse_api():
    """A written dork (from a playbook, the AI or the free editor) turned back into Studio fields."""
    dork = str((request.get_json(silent=True) or {}).get("query", ""))[:500]
    return jsonify(parse_dork(dork))


@bp.route("/api/simulate", methods=["POST"])
@login_required
def simulate_api():
    """Test on sample documents: run the dork against a fictional document set. Offline, so no Live Gate is needed."""
    dork = str((request.get_json(silent=True) or {}).get("query", ""))[:500]
    return jsonify(simulator.simulate(dork))


@bp.route("/api/results", methods=["POST"])
@login_required
def results_api():
    """Optional in-app results through Google's Programmable Search API. Same Live Gate as /go."""
    if not cse_enabled():
        return jsonify(error="In-app results are not configured."), 404
    data = request.get_json(silent=True) or {}
    dork = str(data.get("query", "")).strip()[:500]
    verdict = gate.check(dork, my_engagements())
    if not verdict["ok"]:
        return jsonify(error=verdict["title"], gate=verdict), 403
    items, total, error = cse.search(dork, current_app.config["GOOGLE_CSE_KEY"], current_app.config["GOOGLE_CSE_ID"])
    if error:
        return jsonify(error=error), 502
    log_query(dork, "studio", "run", str(data.get("category") or "Custom"), engagement_id=verdict["engagement_id"],
              notes=f"{total} results found in DorkLab")
    return jsonify(items=items, total=total)


@bp.route("/api/explain", methods=["POST"])
@login_required
def explain_api():
    dork = str((request.get_json(silent=True) or {}).get("query", ""))[:500]
    return jsonify(_with_gate(dork))
