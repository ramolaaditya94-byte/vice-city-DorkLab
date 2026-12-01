"""Reports: the PDF engagement report and CSV exports. Only the signed-in user's own rows are exported."""
from datetime import datetime

from flask import Blueprint, Response, render_template, request
from flask_login import current_user, login_required

from models import SEVERITIES, Finding, Query
from routes.common import engagement_or_none, my_engagements, owned
from models import Engagement
from utils.exporters import engagement_pdf, findings_csv, queries_csv

bp = Blueprint("reports", __name__, url_prefix="/reports")


def _download(body: bytes, name: str, mime: str) -> Response:
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    return Response(body, mimetype=mime, headers={
        "Content-Disposition": f'attachment; filename="{name}-{stamp}.{"pdf" if mime == "application/pdf" else "csv"}"',
        "Cache-Control": "no-store"})


@bp.route("/")
@login_required
def index():
    engagements = my_engagements()
    summary = {}
    for e in engagements:
        fs = Finding.query.filter_by(engagement_id=e.id).all()
        summary[e.id] = {"findings": len(fs), "open": sum(f.status in ("Open", "Reported") for f in fs),
                         "worst": min((SEVERITIES.index(f.severity) for f in fs), default=None)}
    return render_template("reports.html", engagements=engagements, summary=summary, severities=SEVERITIES,
                           n_queries=Query.query.filter_by(user_id=current_user.id).count(),
                           n_pinned=Query.query.filter_by(user_id=current_user.id, pinned=True).count(),
                           n_findings=Finding.query.filter_by(user_id=current_user.id).count())


@bp.route("/engagement/<int:eng_id>.pdf")
@login_required
def engagement_report(eng_id):
    eng = owned(Engagement, eng_id)
    findings = Finding.query.filter_by(engagement_id=eng.id).all()
    findings.sort(key=lambda f: (f.status == "Fixed", SEVERITIES.index(f.severity), f.created_at))
    queries = Query.query.filter_by(engagement_id=eng.id).order_by(Query.created_at.desc()).all()
    slug = "".join(c if c.isalnum() else "-" for c in eng.name.lower()).strip("-")[:40] or "engagement"
    return _download(engagement_pdf(eng, findings, queries, current_user), f"dorklab-report-{slug}", "application/pdf")


@bp.route("/findings.csv")
@login_required
def findings_export():
    query = Finding.query.filter_by(user_id=current_user.id)
    eng = engagement_or_none(request.args.get("engagement"))
    if eng:
        query = query.filter_by(engagement_id=eng.id)
    return _download(findings_csv(query.order_by(Finding.created_at.desc()).all()), "dorklab-findings", "text/csv")


@bp.route("/queries.csv")
@login_required
def queries_export():
    query = Query.query.filter_by(user_id=current_user.id)
    if request.args.get("pinned") == "1":
        query = query.filter_by(pinned=True)
    rows = query.order_by(Query.created_at.desc()).limit(5000).all()
    return _download(queries_csv(rows), "dorklab-pinned" if request.args.get("pinned") == "1" else "dorklab-queries",
                     "text/csv")
