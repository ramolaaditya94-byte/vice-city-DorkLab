"""Engagements: an authorised assessment with a scope, a signed authorisation note and a Recon Pack."""
import re
from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from flask_wtf import FlaskForm
from wtforms import BooleanField, DateField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional, ValidationError

from database import db
from models import SEVERITIES, Engagement, Finding, Playbook, Query
from routes.common import my_engagements, owned
from utils import gate
from utils.dorks import clean_domain

bp = Blueprint("engagements", __name__, url_prefix="/engagements")


def parse_scope(raw: str) -> tuple[list[str], list[str]]:
    """Split a comma or space separated list into clean root domains, and the entries that were invalid."""
    good, bad = [], []
    for part in re.split(r"[,\s]+", raw or ""):
        if not part.strip():
            continue
        d = clean_domain(part)
        d = d[2:] if d.startswith("*.") else d
        (good if d else bad).append(d or part.strip())
    return list(dict.fromkeys(good)), bad


class EngagementForm(FlaskForm):
    name = StringField("Engagement name", validators=[DataRequired(), Length(max=120)])
    owner = StringField("Domain owner (organisation or person)", validators=[Length(max=120)])
    scope = TextAreaField("Domains in scope", validators=[DataRequired(), Length(max=500)])
    starts_on = DateField("Testing starts", validators=[Optional()])
    ends_on = DateField("Testing ends", validators=[Optional()])
    notes = TextAreaField("Notes", validators=[Length(max=2000)])

    def validate_scope(self, field):
        good, bad = parse_scope(field.data)
        if bad:
            raise ValidationError(f"Not a valid domain: {', '.join(bad[:3])}")
        if not good:
            raise ValidationError("Add at least one domain.")
        if len(good) > 10:
            raise ValidationError("Use at most 10 domains per engagement.")

    def validate_ends_on(self, field):
        if field.data and self.starts_on.data and field.data < self.starts_on.data:
            raise ValidationError("The end date is before the start date.")


class SignForm(FlaskForm):
    authorised_by = StringField("Permission given by (name and role)", validators=[DataRequired(), Length(max=120)])
    auth_reference = StringField("Reference (e-mail, letter or ticket)", validators=[DataRequired(), Length(max=200)])
    signed_on = DateField("Date of permission", validators=[DataRequired()])
    confirmed = BooleanField("I confirm I hold written permission to test the domains listed for this engagement, "
                             "and I will only run passive search-engine queries.")

    def validate_confirmed(self, field):
        if not field.data:
            raise ValidationError("You must tick the declaration to sign.")

    def validate_signed_on(self, field):
        if field.data and field.data > date.today():
            raise ValidationError("The permission date cannot be in the future.")


def _save_form(form: EngagementForm, eng: Engagement) -> None:
    eng.name = form.name.data.strip()
    eng.owner = (form.owner.data or "").strip()
    eng.scope = ", ".join(parse_scope(form.scope.data)[0])
    eng.starts_on, eng.ends_on = form.starts_on.data, form.ends_on.data
    eng.notes = (form.notes.data or "").strip()


@bp.route("/")
@login_required
def index():
    engagements = my_engagements()
    stats = {}
    for e in engagements:
        stats[e.id] = {
            "open": Finding.query.filter(Finding.engagement_id == e.id, Finding.status.in_(["Open", "Reported"])).count(),
            "findings": Finding.query.filter_by(engagement_id=e.id).count(),
            "queries": Query.query.filter_by(engagement_id=e.id).count()}
    return render_template("engagements.html", engagements=engagements, stats=stats)


@bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    form = EngagementForm()
    if form.validate_on_submit():
        eng = Engagement(user_id=current_user.id)
        _save_form(form, eng)
        db.session.add(eng)
        db.session.commit()
        flash("Engagement created. Sign the authorisation note to unlock live search.", "success")
        return redirect(url_for("engagements.detail", eng_id=eng.id))
    return render_template("engagement_form.html", form=form, eng=None)


@bp.route("/<int:eng_id>")
@login_required
def detail(eng_id):
    eng = owned(Engagement, eng_id)
    findings = (Finding.query.filter_by(engagement_id=eng.id).all())
    findings.sort(key=lambda f: (f.status == "Fixed", SEVERITIES.index(f.severity), f.created_at))
    recent = Query.query.filter_by(engagement_id=eng.id).order_by(Query.created_at.desc()).limit(6).all()
    sign = SignForm(signed_on=date.today()) if not eng.is_signed else None
    return render_template("engagement.html", eng=eng, findings=findings, recent=recent, sign=sign,
                           n_queries=Query.query.filter_by(engagement_id=eng.id).count())


@bp.route("/<int:eng_id>/edit", methods=["GET", "POST"])
@login_required
def edit(eng_id):
    eng = owned(Engagement, eng_id)
    form = EngagementForm(obj=eng)
    if form.validate_on_submit():
        before = set(eng.domains)
        _save_form(form, eng)
        if eng.is_signed and set(eng.domains) - before:
            eng.confirmed = False      # new domains need a fresh signature
            flash("New domains were added, so the authorisation note must be signed again.", "info")
        db.session.commit()
        flash("Engagement updated.", "success")
        return redirect(url_for("engagements.detail", eng_id=eng.id))
    return render_template("engagement_form.html", form=form, eng=eng)


@bp.route("/<int:eng_id>/sign", methods=["POST"])
@login_required
def sign(eng_id):
    eng = owned(Engagement, eng_id)
    form = SignForm()
    if form.validate_on_submit():
        eng.authorised_by = form.authorised_by.data.strip()
        eng.auth_reference = form.auth_reference.data.strip()
        eng.signed_on = form.signed_on.data
        eng.confirmed = True
        db.session.commit()
        flash("Authorisation note signed. " + ("Live search is now unlocked for this scope." if eng.is_live
                                               else f"Live search is still locked: {eng.gate_reason.lower()}."),
              "success")
    else:
        for errors in form.errors.values():
            flash(errors[0], "error")
    return redirect(url_for("engagements.detail", eng_id=eng.id))


@bp.route("/<int:eng_id>/revoke", methods=["POST"])
@login_required
def revoke(eng_id):
    eng = owned(Engagement, eng_id)
    eng.confirmed = False
    db.session.commit()
    flash("Signature withdrawn. Live search for this scope is locked again.", "info")
    return redirect(url_for("engagements.detail", eng_id=eng.id))


@bp.route("/<int:eng_id>/status", methods=["POST"])
@login_required
def toggle_status(eng_id):
    eng = owned(Engagement, eng_id)
    eng.status = "Closed" if eng.status == "Active" else "Active"
    db.session.commit()
    flash(f"Engagement {'closed' if eng.status == 'Closed' else 'reopened'}.", "success")
    return redirect(url_for("engagements.detail", eng_id=eng.id))


@bp.route("/<int:eng_id>/delete", methods=["POST"])
@login_required
def delete(eng_id):
    eng = owned(Engagement, eng_id)
    db.session.delete(eng)
    db.session.commit()
    flash("Engagement and its findings deleted. Its queries stay in your activity log.", "success")
    return redirect(url_for("engagements.index"))


@bp.route("/<int:eng_id>/recon")
@login_required
def recon(eng_id):
    """Recon Pack: every playbook re-targeted at one domain of this engagement, ready to run in order."""
    eng = owned(Engagement, eng_id)
    domain = request.args.get("domain", "")
    if domain not in eng.domains:
        domain = eng.domains[0] if eng.domains else "example.com"
    playbooks = sorted((p for p in Playbook.query.all() if "example.com" in p.dork),      # exposure checks only
                       key=lambda p: (SEVERITIES.index(p.severity), p.category, p.title))
    pack = [{"pb": p, "dork": gate.retarget(p.dork, domain)} for p in playbooks]
    verdict = gate.check(f"site:{domain}", my_engagements())
    return render_template("recon.html", eng=eng, domain=domain, pack=pack, verdict=verdict)
