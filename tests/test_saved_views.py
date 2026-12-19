"""Bonus FR-24: saved views (model rules and routes). Owner: Member D."""
import pytest

from db import get_db
from models.saved_view import SavedView
from support import add_member, login, make_board, make_stage, make_user
from support import teammate_stubs  # noqa: F401  (fixture)


@pytest.fixture
def board(db, teammate_stubs):  # noqa: F811
    owner = make_user("Sara Ahmed")
    viewer = make_user("Aya Salem")
    board_id = make_board(owner)
    add_member(board_id, viewer, "viewer")
    make_stage(board_id, "To Do", 1)
    return {"id": board_id, "owner": owner, "viewer": viewer}


def total():
    return get_db().execute("SELECT COUNT(*) FROM saved_views").fetchone()[0]


def test_create_view_rejects_empty_and_duplicate_names(board):
    SavedView.create(board["owner"], board["id"], "Urgent", "priority=High")
    with pytest.raises(ValueError):
        SavedView.create(board["owner"], board["id"], "  ", "")
    with pytest.raises(ValueError):
        SavedView.create(board["owner"], board["id"], "urgent", "priority=Low")
    assert total() == 1


def test_one_user_never_sees_another_users_views(board):
    view_id = SavedView.create(board["owner"], board["id"], "Mine", "q=bug")
    assert SavedView.forUser(board["viewer"], board["id"]) == []
    assert SavedView.find(view_id, board["viewer"], board["id"]) is None
    assert SavedView.rename(view_id, board["viewer"], board["id"], "Stolen") is False
    assert SavedView.delete(view_id, board["viewer"], board["id"]) is False
    assert SavedView.find(view_id, board["owner"], board["id"])["name"] == "Mine"


def test_route_saves_and_applies_a_view_in_one_click(client, board):
    login(client, board["owner"])
    base = f"/boards/{board['id']}/views"
    client.post(base, data={"name": "Urgent", "query_string": "priority=High&sort=due"})
    view = get_db().execute("SELECT * FROM saved_views").fetchone()
    assert view["query_string"] == "priority=High&sort=due"

    response = client.get(f"{base}/{view['view_id']}/apply")
    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/boards/{board['id']}?priority=High&sort=due")


def test_route_rejects_a_duplicate_name(client, board):
    login(client, board["owner"])
    base = f"/boards/{board['id']}/views"
    client.post(base, data={"name": "Urgent", "query_string": "q=a"})
    client.post(base, data={"name": "URGENT", "query_string": "q=b"})
    assert total() == 1


def test_route_rename_and_delete_own_view(client, board):
    login(client, board["owner"])
    base = f"/boards/{board['id']}/views"
    client.post(base, data={"name": "Old", "query_string": "q=a"})
    view_id = get_db().execute("SELECT view_id FROM saved_views").fetchone()[0]
    client.post(f"{base}/{view_id}/rename", data={"name": "New"})
    assert get_db().execute("SELECT name FROM saved_views").fetchone()[0] == "New"
    client.post(f"{base}/{view_id}/delete")
    assert total() == 0


def test_other_user_cannot_apply_rename_or_delete_my_view(client, board):
    view_id = SavedView.create(board["owner"], board["id"], "Private", "q=secret")
    get_db().commit()
    login(client, board["viewer"])
    base = f"/boards/{board['id']}/views/{view_id}"
    assert client.get(f"{base}/apply").status_code == 404
    assert client.post(f"{base}/rename", data={"name": "X"}).status_code == 404
    assert client.post(f"{base}/delete").status_code == 404
    assert total() == 1


def test_viewer_can_keep_their_own_views(client, board):
    login(client, board["viewer"])
    client.post(f"/boards/{board['id']}/views", data={"name": "Mine", "query_string": "q=x"})
    assert SavedView.forUser(board["viewer"], board["id"])[0]["name"] == "Mine"
