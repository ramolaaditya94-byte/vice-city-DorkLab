"""Account: profile, theme and password."""
from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user
from flask_wtf import FlaskForm
from wtforms import PasswordField, RadioField, StringField
from wtforms.validators import DataRequired, EqualTo, Length

from database import db
from models import Engagement, Finding, Query
from routes.auth import dev_code_ok

bp = Blueprint("account", __name__, url_prefix="/account")


class ProfileForm(FlaskForm):
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=80)])
    theme = RadioField("Theme", choices=[("dark", "Dark"), ("light", "Light")])


class PasswordForm(FlaskForm):
    current = PasswordField("Current password", validators=[DataRequired()])
    new = PasswordField("New password", validators=[DataRequired(), Length(min=8, max=128, message="Use at least 8 characters.")])
    confirm = PasswordField("Confirm new password", validators=[DataRequired(), EqualTo("new", "Passwords do not match.")])


def _page(profile=None, password=None):
    uid = current_user.id
    return render_template("account.html", profile=profile or ProfileForm(obj=current_user),
                           password=password or PasswordForm(prefix="pw"),
                           counts={"engagements": Engagement.query.filter_by(user_id=uid).count(),
                                   "findings": Finding.query.filter_by(user_id=uid).count(),
                                   "queries": Query.query.filter_by(user_id=uid).count()})


@bp.route("/", methods=["GET", "POST"])
@login_required
def index():
    form = ProfileForm()
    if request.method == "POST" and form.validate_on_submit():
        current_user.full_name = form.full_name.data.strip()
        current_user.theme = form.theme.data if form.theme.data in ("dark", "light") else "dark"
        db.session.commit()
        flash("Profile saved.", "success")
        return redirect(url_for("account.index"))
    return _page(profile=form if request.method == "POST" else None)


@bp.route("/password", methods=["POST"])
@login_required
def password():
    form = PasswordForm(prefix="pw")
    if form.validate_on_submit():
        if not current_user.check_password(form.current.data):
            form.current.errors.append("The current password is wrong.")
        else:
            current_user.set_password(form.new.data)
            current_user.rotate_token()          # every other signed-in browser is signed out
            db.session.commit()
            login_user(current_user._get_current_object())   # re-issue this browser's cookie with the new token
            flash("Password changed. Other devices were signed out.", "success")
            return redirect(url_for("account.index"))
    return _page(password=form)


@bp.route("/theme", methods=["POST"])
@login_required
def theme():
    value = (request.get_json(silent=True) or {}).get("theme")
    current_user.theme = value if value in ("dark", "light") else "dark"
    db.session.commit()
    return jsonify(ok=True, theme=current_user.theme)


@bp.route("/mode", methods=["POST"])
@login_required
def mode():
    """Switch between User mode and Developer mode. Developer mode needs the access code."""
    if request.form.get("to") == "user":
        current_user.role = "user"
        db.session.commit()
        flash("Switched to User mode. AI features are hidden.", "info")
    elif dev_code_ok(request.form.get("code")):
        current_user.role = "developer"
        db.session.commit()
        flash("Developer mode unlocked. AI Quick Query is ready in the Query Studio.", "success")
    else:
        flash("Wrong developer access code.", "error")
    return redirect(url_for("account.index"))
