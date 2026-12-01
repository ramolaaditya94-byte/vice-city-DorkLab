"""Sign-up, sign-in and sign-out."""
import hmac
from urllib.parse import urlparse

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from flask_wtf import FlaskForm
from sqlalchemy import func
from wtforms import BooleanField, EmailField, PasswordField, RadioField, StringField
from wtforms.validators import DataRequired, EqualTo, Length, Regexp, ValidationError

from database import db
from models import User
from utils import ratelimit

bp = Blueprint("auth", __name__, url_prefix="/auth")


class LoginForm(FlaskForm):
    identity = StringField("Username or e-mail", validators=[DataRequired(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired(), Length(max=128)])
    remember = BooleanField("Keep me signed in")


class RegisterForm(FlaskForm):
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=80)])
    username = StringField("Username", validators=[
        DataRequired(), Length(min=3, max=32),
        Regexp(r"^[A-Za-z0-9_.]+$", message="Use letters, numbers, dots and underscores only.")])
    email = EmailField("E-mail", validators=[DataRequired(), Length(max=120),
        Regexp(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", message="Enter a valid e-mail address.")])
    password = PasswordField("Password", validators=[
        DataRequired(), Length(min=8, max=128, message="Use at least 8 characters.")])
    confirm = PasswordField("Confirm password", validators=[DataRequired(), EqualTo("password", "Passwords do not match.")])
    account_type = RadioField("Mode", choices=[("user", "User"), ("developer", "Developer")], default="user")
    dev_code = PasswordField("Developer access code", validators=[Length(max=128)])

    def validate_dev_code(self, field):
        if self.account_type.data != "developer":
            return
        if not dev_code_ok(field.data):
            raise ValidationError("Wrong developer access code." if current_app.config["DEV_ACCESS_CODE"]
                                  else "Developer sign-up is turned off on this server.")

    def validate_username(self, field):
        if User.query.filter(func.lower(User.username) == field.data.lower()).first():
            raise ValidationError("This username is already taken.")

    def validate_email(self, field):
        if User.query.filter(func.lower(User.email) == field.data.lower()).first():
            raise ValidationError("An account with this e-mail already exists.")


def dev_code_ok(code: str | None) -> bool:
    """Constant-time comparison with the configured developer access code."""
    expected = current_app.config.get("DEV_ACCESS_CODE", "")
    return bool(expected) and hmac.compare_digest((code or "").strip().encode(), expected.encode())


def _client() -> str:
    return request.remote_addr or "unknown"


def _safe_next(target: str | None) -> str:
    if target and not urlparse(target).netloc and target.startswith("/"):
        return target
    return url_for("dashboard.index")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    form = LoginForm()
    if request.method == "POST" and ratelimit.blocked(_client()):
        abort(429)
    if form.validate_on_submit():
        ident = form.identity.data.strip().lower()
        user = User.query.filter((func.lower(User.username) == ident) | (func.lower(User.email) == ident)).first()
        if user and user.check_password(form.password.data):
            ratelimit.reset(_client())
            login_user(user, remember=form.remember.data)
            flash(f"Welcome back, {user.display_name}.", "success")
            return redirect(_safe_next(request.args.get("next")))
        ratelimit.record_failure(_client())
        flash("Incorrect username/e-mail or password.", "error")
    return render_template("auth/login.html", form=form)


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    form = RegisterForm()
    if form.validate_on_submit():
        user = User(username=form.username.data.strip(), email=form.email.data.strip().lower(),
                    full_name=form.full_name.data.strip(),
                    role="developer" if form.account_type.data == "developer" else "user")
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        login_user(user)
        if user.is_developer:
            flash("Developer account created. AI Quick Query is ready in the Query Studio.", "success")
            return redirect(url_for("studio.index"))
        flash("Account created. Start with an engagement, or practise in the Query Studio with example.com.", "success")
        return redirect(url_for("engagements.index"))
    return render_template("auth/register.html", form=form)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))
