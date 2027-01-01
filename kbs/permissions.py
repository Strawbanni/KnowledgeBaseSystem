"""Who may do what in a knowledge base.

Documents have no permissions of their own: access always comes from the
knowledge base they belong to.
"""
from functools import wraps

from flask import abort
from flask_login import current_user, login_required
from sqlalchemy import or_, select

from .extensions import db
from .models import EDITOR, OWNER, VIEWER, Document, KBMember, KnowledgeBase

_RANK = {None: 0, VIEWER: 1, EDITOR: 2, OWNER: 3}


def role_in(kb):
    if kb.owner_id == current_user.id:
        return OWNER
    member = db.session.get(KBMember, (kb.id, current_user.id))
    return member.role if member else None


def _check(kb, needed):
    role = role_in(kb)
    if role is None:
        abort(404)  # do not reveal that it exists
    if _RANK[role] < _RANK[needed]:
        abort(403)
    return role


def get_kb(kb_id, needed=VIEWER):
    kb = db.get_or_404(KnowledgeBase, kb_id)
    return kb, _check(kb, needed)


def get_document(doc_id, needed=VIEWER):
    doc = db.get_or_404(Document, doc_id)
    return doc, _check(doc.kb, needed)


def accessible_kbs(editable=False):
    """SELECT of the knowledge bases the current user can open (or edit)."""
    shared = select(KBMember.kb_id).where(KBMember.user_id == current_user.id)
    if editable:
        shared = shared.where(KBMember.role == EDITOR)
    return select(KnowledgeBase).where(
        or_(KnowledgeBase.owner_id == current_user.id, KnowledgeBase.id.in_(shared))
    )


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapped
