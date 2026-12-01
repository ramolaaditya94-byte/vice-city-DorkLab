"""Mission control: engagements, open findings, activity and health check."""
from collections import Counter
from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify, render_template
from flask_login import current_user, login_required
from sqlalchemy import func, text

from database import db
from models import SEVERITIES, Finding, Playbook, Query
from routes.common import my_engagements

bp = Blueprint("dashboard", __name__)


@bp.route("/")
@login_required
def index():
    uid = current_user.id
    engagements = my_engagements()
    findings = Finding.query.filter_by(user_id=uid).all()
    open_findings = [f for f in findings if f.status in ("Open", "Reported")]
    by_severity = Counter(f.severity for f in open_findings)

    # Seven-day activity; empty days stay as zero so the chart always has seven bars.
    today = date.today()
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    since = datetime.combine(days[0], datetime.min.time())
    rows = (db.session.query(func.date(Query.created_at), func.count())
            .filter(Query.user_id == uid, Query.created_at >= since)
            .group_by(func.date(Query.created_at)).all())
    per_day = {d.isoformat(): 0 for d in days}
    for d, n in rows:
        if str(d) in per_day:
            per_day[str(d)] = n
    activity = [{"label": date.fromisoformat(k).strftime("%a"), "date": k, "value": v} for k, v in per_day.items()]

    ops: Counter[str] = Counter()
    for (o,) in db.session.query(Query.operators).filter(Query.user_id == uid).all():
        ops.update(x for x in (o or "").split(",") if x)

    actions = dict(db.session.query(Query.action, func.count()).filter(Query.user_id == uid).group_by(Query.action).all())
    recent = Query.query.filter_by(user_id=uid).order_by(Query.created_at.desc()).limit(6).all()
    latest_findings = Finding.query.filter_by(user_id=uid).order_by(Finding.updated_at.desc()).limit(5).all()
    return render_template(
        "dashboard.html", engagements=engagements, live=sum(e.is_live for e in engagements),
        open_count=len(open_findings), total_findings=len(findings), by_severity=by_severity, severities=SEVERITIES,
        activity=activity, week_total=sum(per_day.values()), top_ops=ops.most_common(6), actions=actions,
        recent=recent, latest_findings=latest_findings,
        pinned=Query.query.filter_by(user_id=uid, pinned=True).count(), playbooks=Playbook.query.count())


@bp.route("/healthz")
def healthz():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify(status="ok")
    except Exception:
        return jsonify(status="error"), 503
