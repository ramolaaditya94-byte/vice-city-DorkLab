"""Findings: exposures recorded during an engagement, with severity, status and remediation."""
from collections import Counter

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from flask_wtf import FlaskForm
from sqlalchemy import case
from wtforms import SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional, Regexp

from database import db
from models import SEVERITIES, STATUSES, Finding
from routes.common import CATEGORIES, engagement_or_none, my_engagements, owned, page_num

bp = Blueprint("findings", __name__, url_prefix="/findings")


class FindingForm(FlaskForm):
    engagement_id = SelectField("Engagement", coerce=int)
    title = StringField("Title", validators=[DataRequired(), Length(max=160)])
    severity = SelectField("Severity", choices=SEVERITIES)
    status = SelectField("Status", choices=STATUSES)
    category = SelectField("Category", choices=CATEGORIES)
    url = StringField("URL where it was found", validators=[
        Optional(), Length(max=500), Regexp(r"^https?://\S+$", message="Start the URL with http:// or https://")])
    dork = TextAreaField("Dork that found it", validators=[Length(max=2000)])
    description = TextAreaField("What was exposed", validators=[Length(max=4000)])
    remediation = TextAreaField("How to fix it", validators=[Length(max=4000)])


def _form(**kwargs) -> FindingForm:
    form = FindingForm(**kwargs)
    form.engagement_id.choices = [(e.id, e.name) for e in my_engagements()]
    return form


def _fill(form: FindingForm, f: Finding) -> None:
    if engagement_or_none(form.engagement_id.data) is None:
        raise ValueError
    f.engagement_id = form.engagement_id.data
    for name in ("title", "severity", "status", "category", "url", "dork", "description", "remediation"):
        setattr(f, name, (getattr(form, name).data or "").strip())


@bp.route("/")
@login_required
def index():
    engagement = engagement_or_none(request.args.get("engagement"))
    severity = request.args.get("severity", "")
    status = request.args.get("status", "")
    q = request.args.get("q", "").strip()[:100]
    base = Finding.query.filter_by(user_id=current_user.id)
    if engagement:
        base = base.filter_by(engagement_id=engagement.id)
    counts = Counter(f.severity for f in base.filter(Finding.status.in_(["Open", "Reported"])).all())
    query = base
    if severity in SEVERITIES:
        query = query.filter_by(severity=severity)
    if status in STATUSES:
        query = query.filter_by(status=status)
    if q:
        like = f"%{q}%"
        query = query.filter(Finding.title.ilike(like) | Finding.url.ilike(like) | Finding.description.ilike(like))
    order = case({s: i for i, s in enumerate(SEVERITIES)}, value=Finding.severity)
    page = query.order_by((Finding.status == "Fixed"), order, Finding.updated_at.desc()).paginate(
        page=page_num(), per_page=current_app.config["PER_PAGE"], error_out=False)
    return render_template("findings.html", page=page, counts=counts, severities=SEVERITIES, statuses=STATUSES,
                           engagements=my_engagements(), engagement=engagement, severity=severity, status=status, q=q)


@bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    engagements = my_engagements()
    if not engagements:
        flash("Create an engagement first: every finding belongs to one.", "info")
        return redirect(url_for("engagements.new"))
    form = _form()
    if request.method == "GET":      # pre-fill from the Recon Pack or the Query Vault
        a = request.args
        eng = engagement_or_none(a.get("engagement"))
        form.engagement_id.data = eng.id if eng else engagements[0].id
        form.title.data = a.get("title", "")[:160]
        form.dork.data = a.get("dork", "")[:2000]
        form.severity.data = a.get("severity") if a.get("severity") in SEVERITIES else "Medium"
        form.category.data = a.get("category") if a.get("category") in CATEGORIES else "Custom"
        form.remediation.data = a.get("remediation", "")[:4000]
    if form.validate_on_submit():
        f = Finding(user_id=current_user.id)
        try:
            _fill(form, f)
        except ValueError:
            flash("Choose one of your engagements.", "error")
            return render_template("finding_form.html", form=form, finding=None)
        db.session.add(f)
        db.session.commit()
        flash("Finding recorded.", "success")
        return redirect(url_for("engagements.detail", eng_id=f.engagement_id))
    return render_template("finding_form.html", form=form, finding=None)


@bp.route("/<int:finding_id>/edit", methods=["GET", "POST"])
@login_required
def edit(finding_id):
    f = owned(Finding, finding_id)
    form = _form(obj=f)
    if form.validate_on_submit():
        try:
            _fill(form, f)
        except ValueError:
            flash("Choose one of your engagements.", "error")
            return render_template("finding_form.html", form=form, finding=f)
        db.session.commit()
        flash("Finding updated.", "success")
        return redirect(request.args.get("back") == "list" and url_for("findings.index")
                        or url_for("engagements.detail", eng_id=f.engagement_id))
    return render_template("finding_form.html", form=form, finding=f)


@bp.route("/<int:finding_id>/status", methods=["POST"])
@login_required
def set_status(finding_id):
    f = owned(Finding, finding_id)
    data = request.get_json(silent=True) or request.form
    if data.get("status") not in STATUSES:
        return jsonify(error="Unknown status."), 400
    f.status = data["status"]
    db.session.commit()
    if request.is_json:
        return jsonify(ok=True, status=f.status)
    return redirect(request.referrer or url_for("findings.index"))


@bp.route("/<int:finding_id>/delete", methods=["POST"])
@login_required
def delete(finding_id):
    f = owned(Finding, finding_id)
    eid = f.engagement_id
    db.session.delete(f)
    db.session.commit()
    flash("Finding deleted.", "success")
    return redirect(request.referrer or url_for("engagements.detail", eng_id=eid))
