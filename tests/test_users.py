import pytest

from conftest import PASSWORD
from kbs.models import User


def register(client, **changes):
    data = {"name": "Ada", "email": "ada@example.com", "password": PASSWORD, **changes}
    return client.post("/register", data=data)


def test_register_signs_in_without_admin_rights(world):
    client = world.client()
    assert register(client, is_admin="on").status_code == 302
    assert client.get("/").status_code == 200
    assert client.get("/admin/users").status_code == 403


@pytest.mark.parametrize("bad", [{"password": "short"}, {"email": "nope"}, {"name": "  "}])
def test_register_rejects_bad_input(world, bad):
    register(world.client(), **bad)
    assert world.count(User) == 0


def test_email_is_unique_regardless_of_case(world):
    world.user("Ada")
    response = register(world.client(), email="ADA@example.com")
    assert b"already in use" in response.data
    assert world.count(User) == 1


def test_registration_can_be_switched_off(world, monkeypatch):
    monkeypatch.setitem(world.app.config, "ALLOW_REGISTRATION", False)
    assert register(world.client()).status_code == 404


def test_wrong_password_and_signed_out_access(world):
    world.user("Ada")
    client = world.client()
    response = client.post("/login", data={"email": "ada@example.com", "password": "wrong"})
    assert b"Wrong email or password" in response.data
    assert "/login" in client.get("/").location


@pytest.mark.parametrize("target,expected", [
    ("/account", "/account"), ("//evil.test", "/"), ("/\\evil.test", "/"),
    ("https://evil.test", "/"), ("/\t/evil.test", "/")])
def test_login_only_redirects_within_the_site(world, target, expected):
    world.user("Ada")
    response = world.client().post("/login", query_string={"next": target},
                                   data={"email": "ada@example.com", "password": PASSWORD})
    assert response.location == expected


def test_changing_password_signs_out_other_sessions(world):
    world.user("Ada")
    here, elsewhere = world.client("Ada"), world.client("Ada")
    here.post("/account/password", data={"current_password": "wrong", "new_password": "new-password"})
    assert elsewhere.get("/").status_code == 200
    here.post("/account/password", data={"current_password": PASSWORD, "new_password": "new-password"})
    assert here.get("/").status_code == 200
    assert elsewhere.get("/").status_code == 302
    world.client("Ada", "new-password")


def test_profile_update(world):
    ada = world.user("Ada")
    world.user("Bob")
    client = world.client("Ada")
    client.post("/account/profile", data={"name": "Ada L", "email": "bob@example.com"})
    assert world.get(User, ada).name == "Ada"
    client.post("/account/profile", data={"name": "Ada L", "email": "ada.l@example.com"})
    assert world.get(User, ada).email == "ada.l@example.com"


def test_admin_manages_users(world):
    root, bob = world.user("Root", is_admin=True), world.user("Bob")
    admin, bobs = world.client("Root"), world.client("Bob")
    assert b"bob@example.com" in admin.get("/admin/users").data

    admin.post("/admin/users", data={"name": "Cy", "email": "cy@example.com", "password": PASSWORD})
    world.client("Cy")

    admin.post(f"/admin/users/{bob}/password", data={"password": "another-one"})
    assert bobs.get("/").status_code == 302
    bobs = world.client("Bob", "another-one")

    admin.post(f"/admin/users/{bob}", data={"name": "Bob", "email": "bob@example.com"})
    assert bobs.get("/").status_code == 302
    response = world.client().post("/login", data={"email": "bob@example.com", "password": "another-one"})
    assert b"deactivated" in response.data

    admin.post(f"/admin/users/{root}", data={"name": "Root", "email": "root@example.com"})
    me = world.get(User, root)
    assert me.is_admin and me.is_active


def test_ordinary_users_cannot_manage_users(world):
    bob = world.user("Bob")
    client = world.client("Bob")
    form = {"name": "Bob", "email": "bob@example.com", "password": PASSWORD, "is_admin": "on",
            "is_active": "on"}
    for url in ("/admin/users", f"/admin/users/{bob}", f"/admin/users/{bob}/password"):
        assert client.post(url, data=form).status_code == 403
    assert not world.get(User, bob).is_admin


def test_create_admin_command(world):
    args = ["create-admin", "--name", "Root", "--email", "root@example.com", "--password"]
    runner = world.app.test_cli_runner()
    assert runner.invoke(args=[*args, "short"]).exit_code == 1
    assert runner.invoke(args=[*args, PASSWORD]).exit_code == 0
    assert world.client("Root").get("/admin/users").status_code == 200


def test_csrf_is_enforced(world, monkeypatch):
    world.user("Ada")
    client = world.client("Ada")
    monkeypatch.setitem(world.app.config, "WTF_CSRF_ENABLED", True)
    assert client.post("/kb", data={"name": "X"}).status_code == 400
