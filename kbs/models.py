import hashlib
from datetime import datetime, timezone

from flask_login import UserMixin
from sqlalchemy import JSON, ForeignKey, Index, String, func
from sqlalchemy.dialects.mysql import DATETIME, LONGTEXT
from sqlalchemy.orm import Mapped, column_property, deferred, mapped_column, relationship
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

VIEWER, EDITOR, OWNER = "viewer", "editor", "owner"
MEMBER_ROLES = (VIEWER, EDITOR)
MYSQL_OPTS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def empty_content():
    return {"ops": [{"insert": "\n"}]}


class User(UserMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = MYSQL_OPTS

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_admin: Mapped[bool] = mapped_column(default=False)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME(fsp=6), default=utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def get_id(self):
        # Tied to the password, so changing it signs out every other session.
        fingerprint = hashlib.sha256(self.password_hash.encode()).hexdigest()[:16]
        return f"{self.id}:{fingerprint}"


class KnowledgeBase(db.Model):
    __tablename__ = "knowledge_bases"
    __table_args__ = MYSQL_OPTS

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(String(500), default="")
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DATETIME(fsp=6), default=utcnow)

    owner: Mapped[User] = relationship()
    members: Mapped[list["KBMember"]] = relationship(
        back_populates="kb", cascade="all, delete-orphan", passive_deletes=True
    )
    documents: Mapped[list["Document"]] = relationship(
        back_populates="kb", cascade="all, delete-orphan", passive_deletes=True
    )


class KBMember(db.Model):
    __tablename__ = "kb_members"
    __table_args__ = MYSQL_OPTS

    kb_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(10), default=VIEWER)

    kb: Mapped[KnowledgeBase] = relationship(back_populates="members")
    user: Mapped[User] = relationship()


class Document(db.Model):
    __tablename__ = "documents"
    __table_args__ = (Index("ix_documents_kb_updated", "kb_id", "updated_at"), MYSQL_OPTS)

    id: Mapped[int] = mapped_column(primary_key=True)
    # NOT NULL plus the foreign key: MySQL itself refuses a document that has
    # no knowledge base, and deletes documents together with theirs.
    kb_id: Mapped[int] = mapped_column(ForeignKey("knowledge_bases.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(255), default="Untitled document")
    # Quill Delta: structured data, never rendered as HTML by the server.
    content: Mapped[dict] = deferred(mapped_column(JSON, default=empty_content))
    content_text: Mapped[str] = deferred(mapped_column(LONGTEXT, default=""))
    # Goes up with every save so that stale saves can be detected.
    version: Mapped[int] = mapped_column(default=1)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DATETIME(fsp=6), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DATETIME(fsp=6), default=utcnow)

    kb: Mapped[KnowledgeBase] = relationship(back_populates="documents")
    created_by: Mapped[User | None] = relationship(foreign_keys=[created_by_id])
    updated_by: Mapped[User | None] = relationship(foreign_keys=[updated_by_id])


Document.snippet = column_property(func.left(Document.__table__.c.content_text, 240))
