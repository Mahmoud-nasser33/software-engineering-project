"""Integration tests for the account routes (Member A, bonus item 3).

Like test_integration_boards.py, these use no shortcuts: people register, log in,
reset passwords, edit their profile and run the admin page through app.test_client(),
then the database is checked after the requests.
"""
import io
import re

import pytest

from app import create_app
from models.user import User

PASSWORD = "secret123"


@pytest.fixture
def app(tmp_path):
    return create_app("testing", {"DATABASE": str(tmp_path / "test.db"),
                                  "AVATAR_FOLDER": str(tmp_path / "avatars")})


def register(client, name, email, password=PASSWORD, confirm=None):
    return client.post("/register", data={"name": name, "email": email, "password": password,
                                          "confirm": confirm or password})


def log_in(client, email, password=PASSWORD, next_url=None):
    url = "/login" + (f"?next={next_url}" if next_url else "")
    return client.post(url, data={"email": email, "password": password})


def user(app, email):
    with app.app_context():
        return User.findByEmail(email)


def test_register_log_out_and_log_in_again(app):
    client = app.test_client()
    assert b"do not match" in register(client, "Jana", "jana@example.com", confirm="other123").data
    assert b"valid email" in register(client, "Jana", "not-an-email").data
    reply = register(client, "Jana", "jana@example.com")
    assert reply.status_code == 302 and user(app, "jana@example.com").name == "Jana"
    assert client.get("/register").status_code == 302          # already logged in
    assert client.get("/login").status_code == 302

    client.post("/logout")
    assert client.get("/").status_code == 200 and client.get("/profile").status_code == 302
    assert b"already registered" in register(client, "Other", "JANA@example.com").data
    assert b"Invalid email or password" in log_in(client, "jana@example.com", "wrong-pass").data
    reply = log_in(client, "jana@example.com", next_url="/boards/")
    assert reply.headers["Location"] == "/boards/"
    client.post("/logout")
    assert log_in(client, "jana@example.com", next_url="//evil.example").headers["Location"] == "/"


def test_forgotten_password_from_link_to_new_login(app):
    client = app.test_client()
    register(client, "Jana", "jana@example.com")
    client.post("/logout")

    unknown = client.post("/reset", data={"email": "nobody@example.com"})
    assert unknown.status_code == 200 and b"/reset/" not in unknown.data
    page = client.post("/reset", data={"email": "jana@example.com"})
    link = re.search(rb'href="(/reset/[^"]+)"', page.data).group(1).decode()

    assert b"do not match" in client.post(link, data={"new_password": "newpass123", "confirm": "x"}).data
    assert b"at least 8" in client.post(link, data={"new_password": "short", "confirm": "short"}).data
    assert client.post(link, data={"new_password": "newpass123", "confirm": "newpass123"}).status_code == 302
    assert client.get(link).status_code == 400                   # one-time link
    assert log_in(client, "jana@example.com", "newpass123").status_code == 302


def test_profile_name_picture_and_password(app, tmp_path):
    client = app.test_client()
    register(client, "Jana", "jana@example.com")
    assert client.get("/profile").status_code == 200

    reply = client.post("/profile", data={"form": "details", "name": "Jana Ahmed",
                                          "avatar": (io.BytesIO(b"\x89PNG fake"), "me.png")},
                        content_type="multipart/form-data")
    assert reply.status_code == 302
    saved = user(app, "jana@example.com")
    assert saved.name == "Jana Ahmed" and saved.avatar == f"user_{saved.user_id}.png"
    assert (tmp_path / "avatars" / saved.avatar).exists()

    reply = client.post("/profile", data={"form": "details", "name": "Jana",
                                          "avatar": (io.BytesIO(b"GIF89a"), "me.gif")},
                        content_type="multipart/form-data")
    assert b"PNG or JPG" in reply.data and user(app, "jana@example.com").name == "Jana Ahmed"
    assert b"Name is required" in client.post("/profile", data={"form": "details", "name": " "}).data

    big = client.post("/profile", data={"form": "details", "name": "Jana",
                                        "avatar": (io.BytesIO(b"0" * (3 * 1024 * 1024)), "big.png")},
                      content_type="multipart/form-data")
    assert big.status_code == 302 and b"too large" in client.get("/profile").data

    wrong = client.post("/profile", data={"form": "password", "current_password": "nope1234",
                                          "new_password": "newpass123", "confirm": "newpass123"})
    assert b"Current password is wrong" in wrong.data
    mismatch = client.post("/profile", data={"form": "password", "new_password": "a", "confirm": "b"})
    assert b"do not match" in mismatch.data
    client.post("/profile", data={"form": "password", "current_password": PASSWORD,
                                  "new_password": "newpass123", "confirm": "newpass123"})
    client.post("/logout")
    assert log_in(client, "jana@example.com", "newpass123").status_code == 302


def test_admin_manages_accounts_end_to_end(app):
    admin, mona = app.test_client(), app.test_client()
    register(admin, "Boss", "boss@example.com")
    register(mona, "Mona", "mona@example.com")
    assert admin.get("/admin/users").status_code == 403         # nobody is Admin after install

    runner = app.test_cli_runner()
    assert "is now an Admin" in runner.invoke(args=["admin", "make-admin", "boss@example.com"]).output
    assert runner.invoke(args=["admin", "make-admin", "nobody@example.com"]).exit_code != 0
    admin.post("/logout")
    log_in(admin, "boss@example.com")

    page = admin.get("/admin/users?q=mona")
    assert b"mona@example.com" in page.data and b"boss@example.com" not in page.data
    mona_id = user(app, "mona@example.com").user_id

    admin.post(f"/admin/users/{mona_id}/active", data={"active": "0"})
    mona.post("/logout")
    assert b"Invalid email or password" in log_in(mona, "mona@example.com").data
    assert b"mona@example.com" in admin.get("/admin/users?status=deactivated").data
    admin.post(f"/admin/users/{mona_id}/active", data={"active": "1"})
    assert log_in(mona, "mona@example.com").status_code == 302

    admin.post(f"/admin/users/{mona_id}/role", data={"role": "admin"})
    assert user(app, "mona@example.com").system_role == "admin"
    admin.post(f"/admin/users/{mona_id}/role", data={"role": "superuser"})
    assert user(app, "mona@example.com").system_role == "admin"

    boss_id = user(app, "boss@example.com").user_id
    admin.post(f"/admin/users/{boss_id}/active", data={"active": "0"})
    assert user(app, "boss@example.com").is_active                # cannot deactivate yourself
    assert admin.post("/admin/users/999/active", data={"active": "0"}).status_code == 404


def test_dashboard_shows_boards_and_recent_mentions(app):
    owen, gina = app.test_client(), app.test_client()
    register(owen, "Owen", "owen@example.com")
    register(gina, "Gina", "gina@example.com")
    assert b"no boards yet" in gina.get("/").data.lower()
    board = int(owen.post("/boards/new", data={"name": "Launch", "description": "", "template_id": 1})
                .headers["Location"].rstrip("/").split("/")[-1])
    owen.post(f"/boards/{board}/invitations", data={"email": "gina@example.com", "role": "member"})
    assert b"Launch" in gina.get("/").data                       # pending invitation on the dashboard
