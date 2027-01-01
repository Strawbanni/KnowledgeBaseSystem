"""Knowledge base management: creating, editing, sharing, deleting, searching."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, or_, select
from sqlalchemy.orm import joinedload

from .extensions import db
from .models import EDITOR, MEMBER_ROLES, OWNER, Document, KBMember, KnowledgeBase, User
from .permissions import accessible_kbs, get_kb
from .validation import clean_name

bp = Blueprint("knowledge_bases", __name__)


def _accessible_documents():
    ids = accessible_kbs().with_only_columns(KnowledgeBase.id)
    return (select(Document).where(Document.kb_id.in_(ids))
            .options(joinedload(Document.kb), joinedload(Document.updated_by))
            .order_by(Document.updated_at.desc(), Document.id.desc()))


def _read_form():
    name = clean_name(request.form.get("name"), "Knowledge base name", 150)
    description = request.form.get("description", "").strip()
    if len(description) > 500:
        raise ValueError("Description must be at most 500 characters.")
    return name, description


@bp.get("/")
@login_required
def home():
    kbs = db.session.scalars(accessible_kbs().options(joinedload(KnowledgeBase.owner))
                             .order_by(KnowledgeBase.name, KnowledgeBase.id)).all()
    counts = dict(db.session.execute(
        select(Document.kb_id, func.count()).where(Document.kb_id.in_([kb.id for kb in kbs]))
        .group_by(Document.kb_id)).all())
    recent = db.session.scalars(_accessible_documents().limit(10)).all()
    return render_template("home.html", kbs=kbs, counts=counts, recent=recent)


@bp.post("/kb")
@login_required
def create():
    try:
        name, description = _read_form()
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for(".home"))
    kb = KnowledgeBase(name=name, description=description, owner_id=current_user.id)
    db.session.add(kb)
    db.session.commit()
    return redirect(url_for(".detail", kb_id=kb.id))


@bp.get("/kb/<int:kb_id>")
@login_required
def detail(kb_id):
    kb, role = get_kb(kb_id)
    docs = db.session.scalars(
        select(Document).where(Document.kb_id == kb.id).options(joinedload(Document.updated_by))
        .order_by(Document.updated_at.desc(), Document.id.desc())).all()
    members = db.session.scalars(
        select(KBMember).join(KBMember.user).where(KBMember.kb_id == kb.id)
        .options(joinedload(KBMember.user)).order_by(User.name)).all()
    return render_template("kb.html", kb=kb, role=role, docs=docs, members=members)


@bp.post("/kb/<int:kb_id>/edit")
@login_required
def edit(kb_id):
    kb, _ = get_kb(kb_id, OWNER)
    try:
        kb.name, kb.description = _read_form()
        db.session.commit()
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for(".detail", kb_id=kb.id))


@bp.post("/kb/<int:kb_id>/delete")
@login_required
def delete(kb_id):
    kb, _ = get_kb(kb_id, OWNER)
    name = kb.name
    db.session.delete(kb)  # MySQL removes its documents and members with it
    db.session.commit()
    flash(f"Deleted “{name}” and its documents.", "success")
    return redirect(url_for(".home"))


@bp.post("/kb/<int:kb_id>/members")
@login_required
def set_member(kb_id):
    """Share with a user by email, or change the role of an existing member."""
    kb, _ = get_kb(kb_id, OWNER)
    role = request.form.get("role")
    if role not in MEMBER_ROLES:
        abort(400)
    email = request.form.get("email", "").strip().lower()
    user = db.session.scalar(select(User).where(User.email == email, User.is_active))
    if user is None:
        flash(f"There is no active user with the email {email}.", "error")
    elif user.id == kb.owner_id:
        flash("The owner already has full access.", "error")
    else:
        db.session.merge(KBMember(kb_id=kb.id, user_id=user.id, role=role))
        db.session.commit()
        flash(f"{user.name} is now {'an editor' if role == EDITOR else 'a viewer'}.", "success")
    return redirect(url_for(".detail", kb_id=kb.id))


@bp.post("/kb/<int:kb_id>/members/<int:user_id>/remove")
@login_required
def remove_member(kb_id, user_id):
    """The owner can remove anyone; members can remove themselves."""
    kb, role = get_kb(kb_id)
    if role != OWNER and user_id != current_user.id:
        abort(403)
    member = db.session.get(KBMember, (kb.id, user_id)) or abort(404)
    db.session.delete(member)
    db.session.commit()
    if user_id == current_user.id:
        flash(f"You left “{kb.name}”.", "success")
        return redirect(url_for(".home"))
    flash("Access removed.", "success")
    return redirect(url_for(".detail", kb_id=kb.id))


@bp.get("/search")
@login_required
def search():
    q = request.args.get("q", "").strip()
    kbs, docs = [], []
    if q:
        kbs = db.session.scalars(accessible_kbs().where(
            or_(KnowledgeBase.name.contains(q, autoescape=True),
                KnowledgeBase.description.contains(q, autoescape=True)))
            .order_by(KnowledgeBase.name).limit(20)).all()
        docs = db.session.scalars(_accessible_documents().where(
            or_(Document.title.contains(q, autoescape=True),
                Document.content_text.contains(q, autoescape=True))).limit(50)).all()
    return render_template("search.html", q=q, kbs=kbs, docs=docs)
