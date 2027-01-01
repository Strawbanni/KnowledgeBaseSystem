"""Document management. Every document is created inside a knowledge base."""
from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import select, update

from .extensions import db
from .models import EDITOR, VIEWER, Document, KnowledgeBase, utcnow
from .permissions import accessible_kbs, get_document, get_kb
from .validation import clean_delta

bp = Blueprint("documents", __name__)

UNTITLED = "Untitled document"


def _clean_title(value):
    if not isinstance(value, str):
        raise ValueError("Title is not valid.")
    return " ".join(value.split())[:255] or UNTITLED


@bp.post("/kb/<int:kb_id>/documents")
@login_required
def create(kb_id):
    kb, _ = get_kb(kb_id, EDITOR)
    doc = Document(kb_id=kb.id, title=UNTITLED,
                   created_by_id=current_user.id, updated_by_id=current_user.id)
    db.session.add(doc)
    db.session.commit()
    return redirect(url_for(".edit", doc_id=doc.id))


@bp.get("/documents/<int:doc_id>")
@login_required
def edit(doc_id):
    doc, role = get_document(doc_id)
    siblings = db.session.execute(
        select(Document.id, Document.title).where(Document.kb_id == doc.kb_id)
        .order_by(Document.title, Document.id)).all()
    can_edit = role != VIEWER
    targets = []
    if can_edit:
        targets = db.session.scalars(
            accessible_kbs(editable=True).where(KnowledgeBase.id != doc.kb_id)
            .order_by(KnowledgeBase.name)).all()
    response = render_template("document.html", doc=doc, kb=doc.kb, siblings=siblings,
                               can_edit=can_edit, targets=targets)
    # The back button must not bring up old text with an old version number.
    return response, {"Cache-Control": "no-store"}


@bp.patch("/documents/<int:doc_id>")
@login_required
def save(doc_id):
    doc, _ = get_document(doc_id, EDITOR)
    data = request.get_json()
    if not isinstance(data, dict) or type(data.get("version")) is not int:
        abort(400, "A version number is required.")
    values = {}
    try:
        if "title" in data:
            values["title"] = _clean_title(data["title"])
        if "content" in data:
            values["content"], values["content_text"] = clean_delta(data["content"])
    except ValueError as error:
        abort(400, str(error))
    if not values:
        abort(400, "There is nothing to save.")

    # One conditional UPDATE, so two simultaneous saves cannot both succeed.
    result = db.session.execute(
        update(Document)
        .where(Document.id == doc.id, Document.version == data["version"])
        .values(**values, version=Document.version + 1, updated_at=utcnow(),
                updated_by_id=current_user.id)
        .execution_options(synchronize_session=False))
    db.session.commit()
    db.session.refresh(doc, ["version", "title"])
    if result.rowcount == 0:
        return jsonify(error="This document was changed somewhere else.",
                       version=doc.version), 409
    return jsonify(version=data["version"] + 1, title=values.get("title", doc.title))


@bp.post("/documents/<int:doc_id>/copy")
@login_required
def copy(doc_id):
    doc, _ = get_document(doc_id, EDITOR)
    duplicate = Document(kb_id=doc.kb_id, title=f"Copy of {doc.title}"[:255],
                         content=doc.content, content_text=doc.content_text,
                         created_by_id=current_user.id, updated_by_id=current_user.id)
    db.session.add(duplicate)
    db.session.commit()
    return redirect(url_for(".edit", doc_id=duplicate.id))


@bp.post("/documents/<int:doc_id>/move")
@login_required
def move(doc_id):
    doc, _ = get_document(doc_id, EDITOR)
    target, _ = get_kb(request.form.get("kb_id", type=int) or abort(400), EDITOR)
    doc.kb_id = target.id
    db.session.commit()
    flash(f"Moved to “{target.name}”.", "success")
    return redirect(url_for(".edit", doc_id=doc.id))


@bp.post("/documents/<int:doc_id>/delete")
@login_required
def delete(doc_id):
    doc, _ = get_document(doc_id, EDITOR)
    kb_id, title = doc.kb_id, doc.title
    db.session.delete(doc)
    db.session.commit()
    flash(f"Deleted “{title}”.", "success")
    return redirect(url_for("knowledge_bases.detail", kb_id=kb_id))
