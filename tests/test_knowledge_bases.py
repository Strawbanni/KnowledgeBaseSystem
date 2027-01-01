from kbs.models import Document, KBMember, KnowledgeBase


def test_create_edit_and_list(world):
    world.user("Ada")
    client = world.client("Ada")
    url = client.post("/kb", data={"name": " Team  手册 ", "description": "About us"}).location
    page = client.get(url).get_data(as_text=True)
    assert "Team 手册" in page and "About us" in page
    client.post(f"{url}/edit", data={"name": "Renamed", "description": ""})
    assert "Renamed" in client.get("/").get_data(as_text=True)
    client.post("/kb", data={"name": "   "})
    client.post("/kb", data={"name": "x" * 151})
    assert world.count(KnowledgeBase) == 1


def test_names_are_escaped(world):
    ada = world.user("Ada")
    kb = world.kb(ada, "<script>alert(1)</script>")
    world.doc(kb, "</script><script>alert(2)</script>", "</script><script>alert(3)</script>")
    client = world.client("Ada")
    for url in ("/", f"/kb/{kb}", "/search?q=alert"):
        assert b"<script>alert" not in client.get(url).data


def test_deleting_removes_documents_and_members(world):
    ada, bob = world.user("Ada"), world.user("Bob")
    kb, other = world.kb(ada, viewer=bob), world.kb(ada, "Other")
    world.doc(kb)
    kept = world.doc(other)
    world.client("Ada").post(f"/kb/{kb}/delete")
    assert world.get(KnowledgeBase, kb) is None
    assert world.count(KBMember) == 0
    assert world.count(Document) == 1 and world.get(Document, kept)


def test_outsiders_cannot_tell_it_exists(world):
    kb = world.kb(world.user("Ada"))
    doc = world.doc(kb)
    world.user("Eve", is_admin=True)  # administrators manage accounts, not content
    eve = world.client("Eve")
    for url in (f"/kb/{kb}", f"/documents/{doc}", "/kb/999999"):
        assert eve.get(url).status_code == 404
    for url in (f"/kb/{kb}/delete", f"/kb/{kb}/documents", f"/documents/{doc}/delete"):
        assert eve.post(url).status_code == 404
    assert f"/documents/{doc}".encode() not in eve.get("/search?q=Welcome").data
    assert b"Handbook" not in eve.get("/").data


def test_only_the_owner_manages_it(world):
    ada, ed = world.user("Ada"), world.user("Ed")
    vi = world.user("Vi")
    kb = world.kb(ada, editor=ed, viewer=vi)
    for name in ("Ed", "Vi"):
        client = world.client(name)
        assert client.get(f"/kb/{kb}").status_code == 200
        assert client.post(f"/kb/{kb}/edit", data={"name": "X"}).status_code == 403
        assert client.post(f"/kb/{kb}/delete").status_code == 403
        assert client.post(f"/kb/{kb}/members",
                           data={"email": "vi@example.com", "role": "editor"}).status_code == 403
        assert client.post(f"/kb/{kb}/members/{ed if name == 'Vi' else vi}/remove").status_code == 403


def test_sharing(world):
    ada, bob = world.user("Ada"), world.user("Bob")
    kb = world.kb(ada)
    owner, guest = world.client("Ada"), world.client("Bob")

    def share(email, role):
        return owner.post(f"/kb/{kb}/members", data={"email": email, "role": role})

    share("nobody@example.com", "viewer")
    share("ada@example.com", "viewer")
    assert share("bob@example.com", "owner").status_code == 400
    assert world.count(KBMember) == 0

    share("BOB@example.com", "viewer")
    assert guest.get(f"/kb/{kb}").status_code == 200
    assert guest.post(f"/kb/{kb}/documents").status_code == 403
    share("bob@example.com", "editor")
    assert guest.post(f"/kb/{kb}/documents").status_code == 302
    assert world.count(KBMember) == 1

    guest.post(f"/kb/{kb}/members/{bob}/remove")  # leaves
    assert guest.get(f"/kb/{kb}").status_code == 404


def test_search_covers_titles_text_and_literal_wildcards(world):
    kb = world.kb(world.user("Ada"))
    world.doc(kb, "Travel", "Book trains 预订火车")
    world.doc(kb, "Rates", "A 50% discount")
    client = world.client("Ada")
    assert b"Travel" in client.get("/search?q=travel").data
    assert b"Travel" in client.get("/search?q=火车").data
    page = client.get("/search?q=%25").data
    assert b"Rates" in page and b"Travel" not in page
