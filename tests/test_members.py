"""Tests for FR-07 team member management (Member B)."""
import pytest

from db import get_db
from models.activity_log import ActivityLog
from models.board_membership import BoardMembership
from support import add_member, login, make_board, make_stage, make_task, make_user


def assignee_of(task_id):
    return get_db().execute("SELECT assignee_id FROM tasks WHERE task_id = ?", (task_id,)).fetchone()[0]


def assign(task_id, user_id):
    get_db().execute("UPDATE tasks SET assignee_id = ? WHERE task_id = ?", (user_id, task_id))
    get_db().commit()


def role_of(board_id, user_id):
    m = BoardMembership.find(board_id, user_id)
    return m.role if m else None


@pytest.fixture
def team(db):
    """Owner Olga, member Mona, viewer Vic, on one board with two tasks for Mona."""
    owner, mona, vic = make_user("Olga Owner"), make_user("Mona Member"), make_user("Vic Viewer")
    board = make_board(owner)
    add_member(board, mona, "member")
    add_member(board, vic, "viewer")
    stage = make_stage(board, "To Do", 1)
    t1, t2 = make_task(stage, owner, "One", 1), make_task(stage, owner, "Two", 2)
    assign(t1, mona)
    assign(t2, mona)
    return {"owner": owner, "mona": mona, "vic": vic, "board": board, "stage": stage, "tasks": (t1, t2)}


# ---------- model ----------

def test_members_lists_the_owner_first_then_by_name(db, team):
    names = [m.name for m in BoardMembership.members(team["board"])]
    assert names == ["Olga Owner", "Mona Member", "Vic Viewer"]
    first = BoardMembership.members(team["board"])[0]
    assert first.email == "olga@example.com" and first.role == "owner"


def test_members_of_an_unknown_board_is_empty(db):
    assert BoardMembership.members(999) == []


def test_leaving_unassigns_the_members_tasks(db, team):
    unassigned = BoardMembership.find(team["board"], team["mona"]).leave()
    db.commit()
    assert unassigned == 2
    assert role_of(team["board"], team["mona"]) is None
    assert [assignee_of(t) for t in team["tasks"]] == [None, None]


def test_leaving_keeps_tasks_assigned_on_other_boards(db, team):
    other = make_board(team["owner"], "Other board")
    add_member(other, team["mona"], "member")
    other_task = make_task(make_stage(other, "To Do", 1), team["owner"], "Elsewhere")
    assign(other_task, team["mona"])
    BoardMembership.find(team["board"], team["mona"]).leave()
    db.commit()
    assert assignee_of(other_task) == team["mona"]


def test_the_owner_cannot_leave_without_transferring(db, team):
    with pytest.raises(ValueError, match="Transfer ownership"):
        BoardMembership.find(team["board"], team["owner"]).leave()
    assert role_of(team["board"], team["owner"]) == "owner"


def test_the_owner_can_leave_after_transferring(db, team):
    BoardMembership.find(team["board"], team["owner"]).transferOwnership(team["mona"])
    BoardMembership.find(team["board"], team["owner"]).leave()
    db.commit()
    assert role_of(team["board"], team["owner"]) is None
    assert role_of(team["board"], team["mona"]) == "owner"


def test_remove_unassigns_and_deletes_the_membership(db, team):
    assert BoardMembership.find(team["board"], team["mona"]).remove() == 2
    db.commit()
    assert role_of(team["board"], team["mona"]) is None
    assert assignee_of(team["tasks"][0]) is None


def test_the_owner_cannot_be_removed(db, team):
    with pytest.raises(ValueError, match="cannot be removed"):
        BoardMembership.find(team["board"], team["owner"]).remove()


def test_change_role_to_viewer_unassigns_tasks(db, team):
    assert BoardMembership.find(team["board"], team["mona"]).changeRole("viewer") == 2
    db.commit()
    assert role_of(team["board"], team["mona"]) == "viewer"
    assert assignee_of(team["tasks"][1]) is None


def test_change_role_to_member_keeps_tasks(db, team):
    assert BoardMembership.find(team["board"], team["vic"]).changeRole("member") == 0
    assert role_of(team["board"], team["vic"]) == "member"
    assert BoardMembership.find(team["board"], team["mona"]).changeRole("member") == 0
    assert assignee_of(team["tasks"][0]) == team["mona"]


@pytest.mark.parametrize("role", ["owner", "admin", "", None])
def test_change_role_accepts_only_member_or_viewer(db, team, role):
    with pytest.raises(ValueError):
        BoardMembership.find(team["board"], team["mona"]).changeRole(role)
    assert role_of(team["board"], team["mona"]) == "member"


def test_the_owner_role_cannot_be_changed_directly(db, team):
    with pytest.raises(ValueError, match="Transfer ownership"):
        BoardMembership.find(team["board"], team["owner"]).changeRole("member")


def test_transfer_swaps_the_roles_and_keeps_one_owner(db, team):
    new = BoardMembership.find(team["board"], team["owner"]).transferOwnership(team["vic"])
    db.commit()
    assert new.role == "owner"
    assert role_of(team["board"], team["owner"]) == "member"
    owners = db.execute("SELECT COUNT(*) FROM board_memberships WHERE board_id = ? AND role = 'owner'",
                        (team["board"],)).fetchone()[0]
    assert owners == 1


def test_transfer_to_a_stranger_or_to_yourself_fails(db, team):
    stranger = make_user("Sam Stranger")
    owner = BoardMembership.find(team["board"], team["owner"])
    with pytest.raises(ValueError, match="must be a member"):
        owner.transferOwnership(stranger)
    with pytest.raises(ValueError, match="already the Board Owner"):
        owner.transferOwnership(team["owner"])
    assert role_of(team["board"], team["owner"]) == "owner"


def test_only_the_owner_can_transfer(db, team):
    with pytest.raises(ValueError, match="Only the Board Owner"):
        BoardMembership.find(team["board"], team["mona"]).transferOwnership(team["vic"])


# ---------- routes ----------

def post(client, user, path, **data):
    login(client, user)
    return client.post(path, data=data, follow_redirects=True)


def test_members_page_is_visible_to_every_member_but_only_the_owner_gets_controls(client, team):
    login(client, team["owner"])
    owner_page = client.get(f"/boards/{team['board']}/members").data
    assert b"Invite someone" in owner_page and b"Remove" in owner_page and b"Transfer ownership" in owner_page
    for who in (team["mona"], team["vic"]):
        login(client, who)
        page = client.get(f"/boards/{team['board']}/members").data
        assert b"Olga Owner" in page and b"Invite someone" not in page and b"Remove" not in page


def test_a_stranger_cannot_open_the_members_page(client, team):
    login(client, make_user("Sam Stranger"))
    assert client.get(f"/boards/{team['board']}/members").status_code == 403


def test_owner_changes_a_role_through_the_app(client, team):
    reply = post(client, team["owner"], f"/boards/{team['board']}/members/{team['mona']}/role", role="viewer")
    assert b"Role saved" in reply.data and b"2 task(s) were unassigned" in reply.data
    assert role_of(team["board"], team["mona"]) == "viewer"
    assert get_db().execute("SELECT action_type FROM activity_log").fetchone()[0] == "member_role_changed"


@pytest.mark.parametrize("who", ["mona", "vic"])
def test_a_member_cannot_manage_other_members(client, team, who):
    base = f"/boards/{team['board']}"
    login(client, team[who])
    assert client.post(f"{base}/members/{team['vic']}/role", data={"role": "member"}).status_code == 403
    assert client.post(f"{base}/members/{team['owner']}/remove").status_code == 403
    assert client.post(f"{base}/transfer", data={"new_owner_id": team[who]}).status_code == 403
    assert role_of(team["board"], team["owner"]) == "owner"
    assert role_of(team["board"], team["vic"]) == "viewer"


def test_owner_removes_a_member_and_their_tasks_become_unassigned(client, team):
    reply = post(client, team["owner"], f"/boards/{team['board']}/members/{team['mona']}/remove")
    assert b"Mona Member was removed" in reply.data
    assert role_of(team["board"], team["mona"]) is None
    assert assignee_of(team["tasks"][0]) is None
    assert get_db().execute("SELECT action_type FROM activity_log").fetchone()[0] == "member_removed"


def test_removing_someone_who_is_not_on_the_board_is_a_404(client, team):
    stranger = make_user("Sam Stranger")
    login(client, team["owner"])
    assert client.post(f"/boards/{team['board']}/members/{stranger}/remove").status_code == 404
    assert client.post(f"/boards/{team['board']}/members/9999/role", data={"role": "viewer"}).status_code == 404


def test_the_owner_cannot_remove_themselves_through_the_route(client, team):
    reply = post(client, team["owner"], f"/boards/{team['board']}/members/{team['owner']}/remove")
    assert b"cannot be removed" in reply.data
    assert role_of(team["board"], team["owner"]) == "owner"


def test_member_leaves_through_the_app(client, team):
    login(client, team["mona"])
    reply = client.post(f"/boards/{team['board']}/leave", follow_redirects=True)
    assert b"You left" in reply.data
    assert role_of(team["board"], team["mona"]) is None
    assert assignee_of(team["tasks"][0]) is None
    assert client.get(f"/boards/{team['board']}").status_code == 403


def test_owner_cannot_leave_through_the_app_before_transferring(client, team):
    reply = post(client, team["owner"], f"/boards/{team['board']}/leave")
    assert b"Transfer ownership" in reply.data
    assert role_of(team["board"], team["owner"]) == "owner"


def test_transfer_ownership_through_the_app(client, team):
    reply = post(client, team["owner"], f"/boards/{team['board']}/transfer", new_owner_id=str(team["mona"]))
    assert b"Ownership transferred" in reply.data
    assert role_of(team["board"], team["mona"]) == "owner"
    assert role_of(team["board"], team["owner"]) == "member"
    # the former owner has lost the owner-only pages
    login(client, team["owner"])
    assert client.get(f"/boards/{team['board']}/settings").status_code == 403


@pytest.mark.parametrize("value", ["", "abc", "9999", None])
def test_transfer_with_missing_or_bad_input_changes_nothing(client, team, value):
    data = {} if value is None else {"new_owner_id": value}
    login(client, team["owner"])
    reply = client.post(f"/boards/{team['board']}/transfer", data=data, follow_redirects=True)
    assert reply.status_code == 200
    assert role_of(team["board"], team["owner"]) == "owner"


def test_role_change_with_missing_role_changes_nothing(client, team):
    reply = post(client, team["owner"], f"/boards/{team['board']}/members/{team['mona']}/role")
    assert b"Choose Team Member or Viewer" in reply.data
    assert role_of(team["board"], team["mona"]) == "member"


def test_an_archived_board_keeps_its_members_but_still_lets_people_leave(client, team):
    get_db().execute("UPDATE boards SET is_archived = 1 WHERE board_id = ?", (team["board"],))
    get_db().commit()
    reply = post(client, team["owner"], f"/boards/{team['board']}/members/{team['vic']}/remove")
    assert b"archived" in reply.data and role_of(team["board"], team["vic"]) == "viewer"
    login(client, team["vic"])
    client.post(f"/boards/{team['board']}/leave")
    assert role_of(team["board"], team["vic"]) is None


def test_a_failure_halfway_through_removing_a_member_rolls_everything_back(client, team, monkeypatch):
    """FR-07 + NFR-04: unassigning, deleting the membership and the log entry are one unit."""
    client.application.config["PROPAGATE_EXCEPTIONS"] = False

    def broken_log(*_args, **_kwargs):
        raise RuntimeError("log write failed")

    monkeypatch.setattr(ActivityLog, "record", classmethod(lambda cls, *a, **k: broken_log()))
    login(client, team["owner"])
    reply = client.post(f"/boards/{team['board']}/members/{team['mona']}/remove")
    assert reply.status_code == 500
    assert role_of(team["board"], team["mona"]) == "member"
    assert assignee_of(team["tasks"][0]) == team["mona"]
