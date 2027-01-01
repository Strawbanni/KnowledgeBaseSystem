"""User management: signing up, signing in, and your own account."""
from flask import (Blueprint, abort, current_app, flash, redirect, render_template, request,
                   session, url_for)
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .extensions import db, login_manager
from .models import User
from .validation import clean_email, clean_name, clean_password

bp = Blueprint("accounts", __name__)


@login_manager.user_loader
def load_user(session_id):
    user_id, _, _ = session_id.partition(":")
    user = db.session.get(User, int(user_id)) if user_id.isdigit() else None
    if user and user.is_active and user.get_id() == session_id:
        return user
    return None


def save_user(user):
    """Commit a new or changed user, reporting a taken email as ValueError."""
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ValueError("That email address is already in use.")


def _next_url():
    target = request.args.get("next", "")
    # Only paths on this site. "//host" and "/\host" lead elsewhere.
    if target.startswith("/") and target[1:2] not in ("/", "\\") and target.isprintable():
        return target
    return url_for("knowledge_bases.home")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if not current_app.config["ALLOW_REGISTRATION"]:
        abort(404)
    if current_user.is_authenticated:
        return redirect(url_for("knowledge_bases.home"))
    if request.method == "POST":
        try:
            user = User(name=clean_name(request.form.get("name")),
                        email=clean_email(request.form.get("email")))
            user.set_password(clean_password(request.form.get("password")))
            save_user(user)
        except ValueError as error:
            flash(str(error), "error")
        else:
            session.clear()
            login_user(user)
            return redirect(url_for("knowledge_bases.home"))
    return render_template("register.html")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(_next_url())
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = db.session.scalar(select(User).where(User.email == email))
        if user is None or not user.check_password(request.form.get("password", "")):
            flash("Wrong email or password.", "error")
        elif not user.is_active:
            flash("This account has been deactivated. Contact an administrator.", "error")
        else:
            session.clear()
            login_user(user)
            return redirect(_next_url())
    return render_template("login.html")


@bp.post("/logout")
@login_required
def logout():
    logout_user()
    session.clear()
    return redirect(url_for("accounts.login"))


@bp.get("/account")
@login_required
def account():
    return render_template("account.html")


@bp.post("/account/profile")
@login_required
def update_profile():
    try:
        name = clean_name(request.form.get("name"))
        email = clean_email(request.form.get("email"))
        current_user.name, current_user.email = name, email
        save_user(current_user._get_current_object())
        flash("Profile saved.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("accounts.account"))


@bp.post("/account/password")
@login_required
def change_password():
    user = current_user._get_current_object()
    try:
        if not user.check_password(request.form.get("current_password", "")):
            raise ValueError("Your current password is not correct.")
        user.set_password(clean_password(request.form.get("new_password")))
        db.session.commit()
        login_user(user)  # the old session id stopped being valid
        flash("Password changed. Other devices have been signed out.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("accounts.account"))
