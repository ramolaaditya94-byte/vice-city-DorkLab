"""Query Vault: the activity log of every query, and the pinned collection with labels and notes."""
from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from flask_wtf import FlaskForm
from wtforms import SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length

from database import db
from models import ACTIONS, SOURCES, Query
from routes.common import CATEGORIES, engagement_or_none, log_query, my_engagements, owned, page_num
from utils.dorks import build_query, operators_in

bp = Blueprint("vault", __name__, url_prefix="/vault")


class VaultForm(FlaskForm):
    label = StringField("Label", validators=[DataRequired(), Length(max=160)])
    dork = TextAreaField("Dork", validators=[DataRequired(), Length(max=2000)])
    category = SelectField("Category", choices=CATEGORIES)
    engagement_id = SelectField("Engagement", coerce=int)
    notes = TextAreaField("Notes", validators=[Length(max=2000)])


def _auto_label(dork: str) -> str:
    return dork if len(dork) <= 60 else dork[:57] + "..."


@bp.route("/")
@login_required
def index():
    tab = "log" if request.args.get("tab") == "log" else "pinned"
    q = request.args.get("q", "").strip()[:100]
    source = request.args.get("source", "")
    engagement = engagement_or_none(request.args.get("engagement"))
    query = Query.query.filter_by(user_id=current_user.id)
    if tab == "pinned":
        query = query.filter_by(pinned=True)
    if q:
        like = f"%{q}%"
        query = query.filter(Query.dork.ilike(like) | Query.label.ilike(like) | Query.notes.ilike(like))
    if source in SOURCES:
        query = query.filter_by(source=source)
    if engagement:
        query = query.filter_by(engagement_id=engagement.id)
    page = query.order_by(Query.created_at.desc()).paginate(
        page=page_num(), per_page=current_app.config["PER_PAGE"], error_out=False)
    counts = {"pinned": Query.query.filter_by(user_id=current_user.id, pinned=True).count(),
              "log": Query.query.filter_by(user_id=current_user.id).count()}
    return render_template("vault.html", page=page, tab=tab, q=q, source=source, engagement=engagement,
                           sources=SOURCES, engagements=my_engagements(), counts=counts)


@bp.route("/api/log", methods=["POST"])
@login_required
def api_log():
    """Record a copy or a save. Studio fields are rebuilt on the server; raw dorks come from other pages."""
    data = request.get_json(silent=True) or {}
    raw = str(data.get("dork") or "").strip()[:2000]
    dork = raw or build_query(data).query
    if not dork:
        return jsonify(error="Nothing to record: the query is empty."), 400
    action = data.get("action") if data.get("action") in ACTIONS else "copy"
    source = data.get("source") if data.get("source") in SOURCES else "studio"
    eng = engagement_or_none(data.get("engagement_id"))
    pinned = action == "save"
    label = str(data.get("label") or "").strip()[:160] or (_auto_label(dork) if pinned else "")
    row = log_query(dork, source, action, str(data.get("category") or "Custom"), eng.id if eng else None,
                    pinned=pinned, label=label, notes=str(data.get("notes") or "").strip())
    return jsonify(ok=True, id=row.id, dork=dork, pinned=row.pinned)


@bp.route("/<int:qid>/pin", methods=["POST"])
@login_required
def pin(qid):
    row = owned(Query, qid)
    row.pinned = not row.pinned
    if row.pinned and not row.label:
        row.label = _auto_label(row.dork)
    db.session.commit()
    if request.is_json or request.headers.get("X-Requested-With") == "fetch":
        return jsonify(ok=True, pinned=row.pinned)
    return redirect(request.referrer or url_for("vault.index"))


@bp.route("/<int:qid>/edit", methods=["GET", "POST"])
@login_required
def edit(qid):
    row = owned(Query, qid)
    form = VaultForm(obj=row)
    form.engagement_id.choices = [(0, "None")] + [(e.id, e.name) for e in my_engagements()]
    if request.method == "GET":
        form.engagement_id.data = row.engagement_id or 0
        form.label.data = row.label or _auto_label(row.dork)
    if form.validate_on_submit():
        eng = engagement_or_none(form.engagement_id.data)
        row.label, row.dork = form.label.data.strip(), form.dork.data.strip()
        row.category, row.notes = form.category.data, (form.notes.data or "").strip()
        row.engagement_id = eng.id if eng else None
        row.operators = operators_in(row.dork)
        row.pinned = True
        db.session.commit()
        flash("Saved to your pinned queries.", "success")
        return redirect(url_for("vault.index"))
    from utils.dorks import explain
    return render_template("vault_edit.html", form=form, row=row, check=explain(row.dork))


@bp.route("/<int:qid>/delete", methods=["POST"])
@login_required
def delete(qid):
    db.session.delete(owned(Query, qid))
    db.session.commit()
    flash("Query deleted.", "success")
    return redirect(request.referrer or url_for("vault.index"))


@bp.route("/clear", methods=["POST"])
@login_required
def clear():
    n = Query.query.filter_by(user_id=current_user.id, pinned=False).delete()
    db.session.commit()
    flash(f"Activity log cleared ({n} entries). Pinned queries were kept.", "success")
    return redirect(url_for("vault.index", tab="log"))
