import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError

from kbs.extensions import db
from kbs.models import Document


def delta(value):
    return {"ops": [{"insert": value + "\n"}]}


@pytest.fixture
def setup(world):
    ada, ed, vi = world.user("Ada"), world.user("Ed"), world.user("Vi")
    kb = world.kb(ada, editor=ed, viewer=vi)
    return kb, world.doc(kb)


@pytest.mark.parametrize("kb_id", ["NULL", "999999", None])
def test_mysql_refuses_a_document_without_a_knowledge_base(world, kb_id):
    columns = "title, content, content_text, version, created_at, updated_at"
    values = "'Orphan', '{}', '', 1, NOW(), NOW()"
    if kb_id:
        columns, values = f"{columns}, kb_id", f"{values}, {kb_id}"
    with world.app.app_context(), pytest.raises((IntegrityError, OperationalError)):
        db.session.execute(text(f"INSERT INTO documents ({columns}) VALUES ({values})"))
    assert world.count(Document) == 0


def test_mysql_refuses_to_detach_a_document(world, setup):
    with world.app.app_context(), pytest.raises((IntegrityError, OperationalError)):
        db.session.execute(text("UPDATE documents SET kb_id = NULL"))


def test_create_needs_an_existing_knowledge_base(world, setup):
    kb, _ = setup
    client = world.client("Ada")
    assert client.post("/kb/999999/documents").status_code == 404
    assert client.post("/documents").status_code == 404
    url = client.post(f"/kb/{kb}/documents").location
    assert b"Untitled document" in client.get(url).data


def test_save_and_reload(world, setup):
    _, doc = setup
    client = world.client("Ed")
    content = {"ops": [{"insert": "标题 🎉"}, {"insert": "\n", "attributes": {"header": 1}},
                       {"insert": {"image": "data:image/png;base64,AA=="}}, {"insert": "  two\n"}]}
    response = client.patch(f"/documents/{doc}", json={"version": 1, "title": " Plan ", "content": content})
    assert response.json == {"version": 2, "title": "Plan"}
    with world.app.app_context():
        saved = db.session.get(Document, doc)
        assert saved.content == content
        assert saved.content_text == "标题 🎉\n   two"
        assert saved.updated_by.name == "Ed"


def test_stale_save_is_refused(world, setup):
    _, doc = setup
    first, second = world.client("Ada"), world.client("Ed")
    assert first.patch(f"/documents/{doc}", json={"version": 1, "content": delta("one")}).status_code == 200
    response = second.patch(f"/documents/{doc}", json={"version": 1, "content": delta("two")})
    assert response.status_code == 409 and response.json["version"] == 2
    with world.app.app_context():
        assert db.session.get(Document, doc).content_text == "one"


@pytest.mark.parametrize("body", [
    {}, [], {"version": 1}, {"version": "1", "title": "x"}, {"version": 1, "title": 5},
    {"version": 1, "content": "text"}, {"version": 1, "content": {"ops": [{"delete": 1}]}},
    {"version": 1, "content": {"ops": [{"insert": "a", "attributes": "b"}]}}])
def test_bad_saves_are_rejected(world, setup, body):
    _, doc = setup
    assert world.client("Ada").patch(f"/documents/{doc}", json=body).status_code == 400
    assert world.get(Document, doc).version == 1


def test_viewers_can_only_read(world, setup):
    kb, doc = setup
    client = world.client("Vi")
    page = client.get(f"/documents/{doc}").data
    assert b'data-can-edit="no"' in page
    assert client.patch(f"/documents/{doc}", json={"version": 1, "title": "X"}).status_code == 403
    for action in ("copy", "move", "delete"):
        assert client.post(f"/documents/{doc}/{action}", data={"kb_id": kb}).status_code == 403


def test_signed_out_save_gets_json(world, setup):
    response = world.client().patch(f"/documents/{setup[1]}", json={"version": 1, "title": "X"})
    assert response.status_code == 401 and "Sign in" in response.json["error"]


def test_copy_move_delete(world, setup):
    kb, doc = setup
    client = world.client("Ed")
    client.patch(f"/documents/{doc}", json={"version": 1, "content": delta("body")})
    copy_id = int(client.post(f"/documents/{doc}/copy").location.rsplit("/", 1)[1])
    with world.app.app_context():
        duplicate = db.session.get(Document, copy_id)
        assert (duplicate.title, duplicate.content, duplicate.kb_id) == ("Copy of Welcome", delta("body"), kb)

    private = world.kb(world.user("Zoe"), "Private")
    assert client.post(f"/documents/{doc}/move", data={"kb_id": private}).status_code == 404
    assert client.post(f"/documents/{doc}/move").status_code == 400
    client.post("/kb", data={"name": "Mine"})
    mine = int(client.post("/kb", data={"name": "Mine 2"}).location.rsplit("/", 1)[1])
    client.post(f"/documents/{doc}/move", data={"kb_id": mine})
    assert world.get(Document, doc).kb_id == mine

    client.post(f"/documents/{doc}/delete")
    assert world.get(Document, doc) is None


def test_document_text_cannot_break_out_of_the_page(world, setup):
    _, doc = setup
    client = world.client("Ada")
    client.patch(f"/documents/{doc}", json={"version": 1, "content": delta("</script><script>alert(1)")})
    response = client.get(f"/documents/{doc}")
    assert b"<script>alert" not in response.data
    assert "unsafe-inline" not in response.headers["Content-Security-Policy"].split("style-src")[0]
