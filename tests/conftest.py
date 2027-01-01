"""Tests run on a real MySQL server, in a database of their own.

Each pytest process creates kb_test_<pid> and drops it afterwards, so several
can run at the same time and none touches the application's own database.
Connection details come from .env or the environment.
"""
import os

import pytest
from sqlalchemy import create_engine, text
from werkzeug.security import generate_password_hash

os.environ.setdefault("SECRET_KEY", "test")

from kbs import create_app
from kbs.extensions import db
from kbs.models import Document, KBMember, KnowledgeBase, User

DB_NAME = f"kb_test_{os.getpid()}"
PASSWORD = "correct-horse"
PASSWORD_HASH = generate_password_hash(PASSWORD)  # slow by design, so done once


@pytest.fixture(scope="session")
def app():
    from dotenv import load_dotenv
    load_dotenv()
    os.environ["DB_NAME"] = DB_NAME
    app = create_app({"TESTING": True, "WTF_CSRF_ENABLED": False, "ALLOW_REGISTRATION": True})
    result = app.test_cli_runner().invoke(args=["init-db"])
    assert result.exit_code == 0, result.output
    yield app
    with app.app_context():
        url = db.engine.url
        db.engine.dispose()
    server = create_engine(url.set(database=""))
    with server.begin() as conn:
        conn.execute(text(f"DROP DATABASE `{DB_NAME}`"))
    server.dispose()


@pytest.fixture(autouse=True)
def clean_tables(app):
    yield
    with app.app_context():
        for table in reversed(db.metadata.sorted_tables):
            db.session.execute(table.delete())
        db.session.commit()


class World:
    """Shortcuts for putting data in place and signing in."""

    def __init__(self, app):
        self.app = app

    def user(self, name, **fields):
        with self.app.app_context():
            user = User(name=name, email=f"{name.lower()}@example.com", **fields)
            user.password_hash = PASSWORD_HASH
            db.session.add(user)
            db.session.commit()
            return user.id

    def kb(self, owner, name="Handbook", **members):
        """members: viewer=<user id>, editor=<user id>"""
        with self.app.app_context():
            kb = KnowledgeBase(name=name, owner_id=owner)
            kb.members = [KBMember(user_id=uid, role=role) for role, uid in members.items()]
            db.session.add(kb)
            db.session.commit()
            return kb.id

    def doc(self, kb_id, title="Welcome", text=""):
        with self.app.app_context():
            doc = Document(kb_id=kb_id, title=title, content_text=text,
                           content={"ops": [{"insert": text + "\n"}]})
            db.session.add(doc)
            db.session.commit()
            return doc.id

    def client(self, name=None, password=PASSWORD):
        client = self.app.test_client()
        if name:
            response = client.post("/login", data={"email": f"{name.lower()}@example.com",
                                                   "password": password})
            assert response.status_code == 302, "sign-in failed"
        return client

    def get(self, model, key):
        with self.app.app_context():
            return db.session.get(model, key)

    def count(self, model):
        with self.app.app_context():
            return db.session.query(model).count()


@pytest.fixture
def world(app):
    return World(app)
