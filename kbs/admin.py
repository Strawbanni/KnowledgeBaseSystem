"""User management for administrators.

Accounts are deactivated rather than deleted, so that the knowledge bases they
own stay intact.
"""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func, or_, select

from .accounts import save_user
from .extensions import db
from .models import KnowledgeBase, User
from .permissions import admin_required
from .validation import clean_email, clean_name, clean_password

bp = Blueprint("admin", __name__, url_prefix="/admin/users")


@bp.get("")
@admin_required
def users():
    q = request.args.get("q", "").strip()
    owned = (select(func.count(KnowledgeBase.id))
             .where(KnowledgeBase.owner_id == User.id).scalar_subquery())
    query = select(User, owned).order_by(User.name, User.id)
    if q:
        query = query.where(or_(User.name.contains(q, autoescape=True),
                                User.email.contains(q, autoescape=True)))
    return render_template("users.html", rows=db.session.execute(query).all(), q=q)


@bp.post("")
@admin_required
def create():
    try:
        user = User(name=clean_name(request.form.get("name")),
                    email=clean_email(request.form.get("email")),
                    is_admin="is_admin" in request.form)
        user.set_password(clean_password(request.form.get("password")))
        save_user(user)
        flash(f"Created an account for {user.email}.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("admin.users"))


@bp.post("/<int:user_id>")
@admin_required
def update(user_id):
    user = db.get_or_404(User, user_id)
    is_admin, is_active = "is_admin" in request.form, "is_active" in request.form
    try:
        name = clean_name(request.form.get("name"))
        email = clean_email(request.form.get("email"))
        # Also guarantees that at least one active administrator remains.
        if user.id == current_user.id and not (is_admin and is_active):
            raise ValueError("You cannot deactivate yourself or remove your own admin role.")
        user.name, user.email, user.is_admin, user.is_active = name, email, is_admin, is_active
        save_user(user)
        flash("User saved.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("admin.users"))


@bp.post("/<int:user_id>/password")
@admin_required
def reset_password(user_id):
    user = db.get_or_404(User, user_id)
    if user.id == current_user.id:
        flash("Change your own password on your account page.", "error")
        return redirect(url_for("admin.users"))
    try:
        user.set_password(clean_password(request.form.get("password")))
        db.session.commit()
        flash(f"Password reset for {user.email}.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("admin.users"))
