"""Playbook library: read-only teaching dorks with severity and remediation."""
from flask import Blueprint, render_template, request
from flask_login import login_required

from models import SEVERITIES, Playbook

bp = Blueprint("playbooks", __name__, url_prefix="/playbooks")


@bp.route("/")
@login_required
def index():
    q = request.args.get("q", "").strip()[:100]
    category = request.args.get("category", "")
    severity = request.args.get("severity", "")
    query = Playbook.query
    if q:
        like = f"%{q}%"
        query = query.filter(Playbook.title.ilike(like) | Playbook.description.ilike(like) | Playbook.dork.ilike(like))
    if category:
        query = query.filter_by(category=category)
    if severity in SEVERITIES:
        query = query.filter_by(severity=severity)
    items = sorted(query.all(), key=lambda p: (SEVERITIES.index(p.severity), p.category, p.title))
    categories = [c for (c,) in Playbook.query.with_entities(Playbook.category).distinct().order_by(Playbook.category)]
    return render_template("playbooks.html", items=items, q=q, category=category, severity=severity,
                           categories=categories, severities=SEVERITIES)
