"""Tests for board management and templates: FR-04 and FR-05 (Member B)."""
import pytest

from db import get_db, transaction
from models.board import Board
from models.board_membership import BoardMembership
from models.board_template import BoardTemplate
from models.stage import Stage
from support import add_member, log_entries, login, make_board, make_stage, make_task, make_user

BASIC, SCRUM, BUG, BLANK = 1, 2, 3, 4          # template ids from seed.sql


def stage_names(board_id):
    return [s.name for s in Stage.forBoard(board_id)]


def board_row(board_id):
    return get_db().execute("SELECT * FROM boards WHERE board_id = ?", (board_id,)).fetchone()


# ---------- FR-05: templates (model) ----------

def test_four_templates_exist_in_picker_order(db):
    assert [t.name for t in BoardTemplate.all()] == ["Basic", "Scrum Sprint", "Bug Tracking", "Blank"]


@pytest.mark.parametrize("template_id, expected", [
    (BASIC, ["To Do", "In Progress", "Done"]),
    (SCRUM, ["Backlog", "Sprint To Do", "In Progress", "Review", "Done"]),
    (BUG, ["Reported", "Confirmed", "Fixing", "Testing", "Closed"]),
    (BLANK, []),
])
def test_create_board_applies_the_template_stages(db, template_id, expected):
    owner = make_user()
    board = Board.create("Sprint 1", "", template_id, owner)
    assert stage_names(board.board_id) == expected


# ---------- FR-04: create (model) ----------

def test_creator_becomes_the_board_owner(db):
    owner = make_user()
    board = Board.create("Graduation Project", "Final year work", BASIC, owner)
    membership = BoardMembership.find(board.board_id, owner)
    assert membership.isOwner() and membership.canEdit()
    assert board.description == "Final year work" and board.template_id == BASIC


def test_create_board_trims_the_name_and_empty_description_becomes_none(db):
    board = Board.create("  Roadmap  ", "   ", BLANK, make_user())
    assert board.name == "Roadmap"
    assert board.description is None


@pytest.mark.parametrize("bad_name", ["", "   ", "x" * 61])
def test_create_board_rejects_empty_or_too_long_name(db, bad_name):
    with pytest.raises(ValueError):
        Board.create(bad_name, "", BASIC, make_user())
    assert get_db().execute("SELECT COUNT(*) FROM boards").fetchone()[0] == 0


def test_a_name_of_exactly_60_characters_is_accepted(db):
    assert Board.create("x" * 60, "", BASIC, make_user()).name == "x" * 60


@pytest.mark.parametrize("template_id", [None, 99])
def test_create_board_needs_a_real_template(db, template_id):
    with pytest.raises(ValueError, match="template"):
        Board.create("Roadmap", "", template_id, make_user())


def test_a_failed_create_inside_a_transaction_saves_nothing(db):
    owner = make_user()
    with pytest.raises(ValueError):
        with transaction():
            Board.create("Good name", "", BASIC, owner)
            Board.create("", "", BASIC, owner)          # fails: the first board is rolled back too
    assert get_db().execute("SELECT COUNT(*) FROM boards").fetchone()[0] == 0


# ---------- FR-04: edit, archive, restore, delete (model) ----------

def test_update_changes_name_and_description(db):
    board = Board.get(make_board(make_user()))
    board.update("New name", "New description")
    fresh = Board.get(board.board_id)
    assert (fresh.name, fresh.description) == ("New name", "New description")


def test_update_rejects_a_bad_name_and_keeps_the_old_one(db):
    board = Board.get(make_board(make_user(), name="Old"))
    with pytest.raises(ValueError):
        board.update("", "x")
    assert Board.get(board.board_id).name == "Old"


def test_archive_makes_the_board_read_only_and_restore_undoes_it(db):
    board = Board.get(make_board(make_user()))
    board.archive()
    assert Board.get(board.board_id).is_archived == 1
    with pytest.raises(ValueError, match="archived"):
        board.update("Other", "")
    board.restore()
    assert Board.get(board.board_id).is_archived == 0
    board.update("Other", "")                           # works again


def test_delete_removes_the_board_with_stages_tasks_members_and_history(db):
    owner = make_user()
    board_id = make_board(owner)
    stage = make_stage(board_id, "To Do", 1)
    make_task(stage, owner)
    get_db().execute(
        "INSERT INTO activity_log (board_id, user_id, action_type, details) VALUES (?, ?, 'x', 'y')",
        (board_id, owner),
    )
    get_db().commit()

    with transaction():
        Board.get(board_id).delete()

    for table in ("boards", "stages", "tasks", "board_memberships", "activity_log"):
        assert get_db().execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0, table


def test_completion_stage_is_the_rightmost_one(db):
    board_id = make_board(make_user())
    make_stage(board_id, "To Do", 1)
    make_stage(board_id, "Done", 3)
    make_stage(board_id, "Review", 2)
    assert Board.get(board_id).completionStage().name == "Done"


def test_completion_stage_of_a_blank_board_is_none(db):
    assert Board.create("Blank", "", BLANK, make_user()).completionStage() is None


def test_for_user_lists_only_my_boards_with_role_and_task_count(db):
    me, other = make_user("Mona Adel"), make_user("Ali Hassan")
    mine = make_board(me, name="Mine")
    shared = make_board(other, name="Shared")
    add_member(shared, me, "viewer")
    make_board(other, name="Not mine")
    stage = make_stage(mine, "To Do", 1)
    make_task(stage, me)

    boards = {b.name: b for b in Board.forUser(me)}
    assert set(boards) == {"Mine", "Shared"}
    assert (boards["Mine"].role, boards["Mine"].task_count) == ("owner", 1)
    assert boards["Shared"].role == "viewer"


# ---------- BoardMembership (the permission checks everybody calls) ----------

@pytest.mark.parametrize("role, can_edit, is_owner", [
    ("owner", True, True), ("member", True, False), ("viewer", False, False),
])
def test_roles_decide_what_a_user_can_do(db, role, can_edit, is_owner):
    owner, user = make_user("Mona Adel"), make_user("Ali Hassan")
    board_id = make_board(owner)
    if role != "owner":
        add_member(board_id, user, role)
    membership = BoardMembership.find(board_id, owner if role == "owner" else user)
    assert (membership.canEdit(), membership.isOwner()) == (can_edit, is_owner)


def test_find_returns_none_for_a_stranger(db):
    board_id = make_board(make_user("Mona Adel"))
    assert BoardMembership.find(board_id, make_user("Ali Hassan")) is None


def test_a_board_can_only_have_one_owner(db):
    import sqlite3
    owner, other = make_user("Mona Adel"), make_user("Ali Hassan")
    board_id = make_board(owner)
    with pytest.raises(sqlite3.IntegrityError):
        BoardMembership.add(board_id, other, "owner")


# ---------- routes: create a board (SD-2) ----------

def test_guest_is_sent_to_login(client):
    response = client.get("/boards/new")
    assert response.status_code == 302 and "/login" in response.headers["Location"]


def test_new_board_form_shows_all_four_templates(client, db):
    user = make_user()
    login(client, user)
    page = client.get("/boards/new").get_data(as_text=True)
    for name in ("Basic", "Scrum Sprint", "Bug Tracking", "Blank"):
        assert name in page


def test_user_creates_a_board_and_it_is_logged(client, db):
    user = make_user()
    login(client, user)
    response = client.post("/boards/new", data={"name": "Sprint 1", "description": "d", "template_id": SCRUM})

    assert response.status_code == 302
    board = get_db().execute("SELECT * FROM boards").fetchone()
    assert response.headers["Location"].endswith(f"/boards/{board['board_id']}")
    assert stage_names(board["board_id"]) == ["Backlog", "Sprint To Do", "In Progress", "Review", "Done"]
    assert BoardMembership.find(board["board_id"], user).isOwner()
    entries = log_entries(board["board_id"])
    assert [e["action_type"] for e in entries] == ["board_created"]
    assert "Scrum Sprint" in entries[0]["details"]


def test_blank_board_opens_and_asks_for_a_first_stage(client, db):
    login(client, make_user())
    response = client.post("/boards/new", data={"name": "Empty", "template_id": BLANK}, follow_redirects=True)
    page = response.get_data(as_text=True)
    assert "no stages yet" in page.lower()


@pytest.mark.parametrize("bad_name", ["", "   ", "x" * 61])
def test_bad_name_shows_the_form_again_with_an_error_and_saves_nothing(client, db, bad_name):
    login(client, make_user())
    response = client.post("/boards/new", data={"name": bad_name, "template_id": BASIC})
    assert response.status_code == 400
    assert "Board name" in response.get_data(as_text=True)
    assert get_db().execute("SELECT COUNT(*) FROM boards").fetchone()[0] == 0


def test_board_list_shows_my_boards_only(client, db):
    me, other = make_user("Mona Adel"), make_user("Ali Hassan")
    make_board(me, name="Visible board")
    make_board(other, name="Secret board")
    login(client, me)
    page = client.get("/boards/").get_data(as_text=True)
    assert "Visible board" in page and "Secret board" not in page


# ---------- routes: manage a board (Owner only) ----------

@pytest.fixture
def team(db):
    owner, member, viewer = make_user("Mona Adel"), make_user("Ali Hassan"), make_user("Sara Nabil")
    board_id = make_board(owner, name="Team board")
    add_member(board_id, member, "member")
    add_member(board_id, viewer, "viewer")
    return {"board": board_id, "owner": owner, "member": member, "viewer": viewer}


def test_owner_edits_the_board_and_it_is_logged(client, team):
    login(client, team["owner"])
    response = client.post(f"/boards/{team['board']}/edit", data={"name": "Renamed", "description": "New"})
    assert response.status_code == 302
    row = board_row(team["board"])
    assert (row["name"], row["description"]) == ("Renamed", "New")
    kinds = [e["action_type"] for e in log_entries(team["board"])]
    assert kinds == ["board_renamed", "board_description_changed"]


def test_edit_with_an_empty_name_is_refused(client, team):
    login(client, team["owner"])
    client.post(f"/boards/{team['board']}/edit", data={"name": " ", "description": ""})
    assert board_row(team["board"])["name"] == "Team board"
    assert log_entries(team["board"]) == []


@pytest.mark.parametrize("who", ["member", "viewer"])
@pytest.mark.parametrize("action", ["edit", "archive", "restore", "delete"])
def test_only_the_owner_can_edit_archive_or_delete(client, team, who, action):
    login(client, team[who])
    response = client.post(f"/boards/{team['board']}/{action}",
                           data={"name": "Hacked", "confirm_name": "Team board"})
    assert response.status_code == 403
    row = board_row(team["board"])
    assert row is not None and row["name"] == "Team board" and row["is_archived"] == 0


def test_a_stranger_cannot_touch_the_board(client, team):
    login(client, make_user("Outsider", "out@example.com"))
    assert client.post(f"/boards/{team['board']}/archive").status_code == 403


def test_owner_archives_and_restores_the_board(client, team):
    login(client, team["owner"])
    client.post(f"/boards/{team['board']}/archive")
    assert board_row(team["board"])["is_archived"] == 1
    client.post(f"/boards/{team['board']}/restore")
    assert board_row(team["board"])["is_archived"] == 0
    assert [e["action_type"] for e in log_entries(team["board"])] == ["board_archived", "board_restored"]


def test_archived_board_cannot_be_renamed(client, team):
    login(client, team["owner"])
    client.post(f"/boards/{team['board']}/archive")
    client.post(f"/boards/{team['board']}/edit", data={"name": "Renamed", "description": ""})
    assert board_row(team["board"])["name"] == "Team board"


def test_delete_needs_the_board_name_typed_correctly(client, team):
    login(client, team["owner"])
    client.post(f"/boards/{team['board']}/delete", data={"confirm_name": "wrong"})
    assert board_row(team["board"]) is not None             # UC-06 6a: no change

    response = client.post(f"/boards/{team['board']}/delete", data={"confirm_name": "Team board"})
    assert response.status_code == 302
    assert board_row(team["board"]) is None


def test_settings_page_shows_the_general_card_to_the_owner(client, team):
    login(client, team["owner"])
    page = client.get(f"/boards/{team['board']}/settings").get_data(as_text=True)
    assert "General" in page and "Archive board" in page and "Delete board" in page
