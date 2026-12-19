"""Tests for FR-25 task dependencies (bonus requirement).

Owner: Member C
"""
import pytest

from app import create_app
from db import get_db
from models.task import Task
from models.task_dependency import TaskDependency
from support import add_member, log_entries, login, make_board, make_stage, make_task, make_user
from support import teammate_stubs  # noqa: F401  (fixture)


@pytest.fixture
def board(db, teammate_stubs):  # noqa: F811
    owner = make_user("Mona Adel")
    board_id = make_board(owner)
    todo = make_stage(board_id, "To Do", 1)
    done = make_stage(board_id, "Done", 2)
    design = make_task(todo, owner, title="Design API", position=1)
    build = make_task(todo, owner, title="Build API", position=2)
    test = make_task(todo, owner, title="Test API", position=3)
    return {"id": board_id, "owner": owner, "todo": todo, "done": done,
            "design": design, "build": build, "test": test}


def waits(task_id, blocker_id):
    TaskDependency.add(Task.get(task_id), blocker_id)
    get_db().commit()


def move(client, task_id, stage_id):
    return client.post(f"/tasks/{task_id}/move", json={"stage_id": stage_id, "position": 0})


# ---------- rules (model) ----------

def test_cycle_is_refused_directly_and_through_a_chain(board):
    waits(board["build"], board["design"])                 # build waits for design
    with pytest.raises(ValueError, match="circle"):
        waits(board["design"], board["build"])             # design waits for build: 2-cycle
    waits(board["test"], board["build"])                   # test -> build -> design
    with pytest.raises(ValueError, match="circle"):
        waits(board["design"], board["test"])              # design -> test closes a 3-cycle


def test_cycle_search_on_a_long_chain_and_a_diamond():
    chain = [(n, n + 1) for n in range(1, 2000)]           # 1 waits for 2 ... 1999 waits for 2000
    assert TaskDependency.wouldMakeCycle(2000, 1, chain)   # no recursion limit on long chains
    assert not TaskDependency.wouldMakeCycle(1, 2000, chain)
    diamond = [(1, 2), (1, 3), (2, 4), (3, 4)]
    assert not TaskDependency.wouldMakeCycle(5, 1, diamond)
    assert TaskDependency.wouldMakeCycle(4, 1, diamond)


def test_self_duplicate_and_unknown_links_are_refused(board):
    with pytest.raises(ValueError, match="itself"):
        waits(board["build"], board["build"])
    waits(board["build"], board["design"])
    with pytest.raises(ValueError, match="already"):
        waits(board["build"], board["design"])
    with pytest.raises(ValueError, match="no longer exists"):
        waits(board["build"], 99999)


def test_dependency_on_another_board_is_refused(board):
    other_owner = make_user("Sara Nabil")
    other_stage = make_stage(make_board(other_owner, name="Other"), "To Do", 1)
    stranger_task = make_task(other_stage, other_owner, title="Other board task")
    with pytest.raises(ValueError, match="same board"):
        waits(board["build"], stranger_task)


def test_deleting_a_task_removes_its_links(board):
    waits(board["build"], board["design"])
    waits(board["test"], board["build"])
    Task.get(board["build"]).delete()
    get_db().commit()
    assert get_db().execute("SELECT COUNT(*) FROM task_dependencies").fetchone()[0] == 0


def test_panel_lists_blockers_dependents_and_candidates(board):
    waits(board["build"], board["design"])
    panel = TaskDependency.panelFor(Task.get(board["build"]))
    assert [b["title"] for b in panel["blockers"]] == ["Design API"]
    assert panel["blockers"][0]["finished"] is False
    assert [c["title"] for c in panel["candidates"]] == ["Test API"]     # not itself, not linked yet
    assert TaskDependency.panelFor(Task.get(board["design"]))["dependents"][0]["title"] == "Build API"


# ---------- move rule (FR-13 + FR-25) ----------

def test_task_cannot_be_completed_while_a_blocker_is_unfinished(client, board):
    waits(board["build"], board["design"])
    login(client, board["owner"])

    refused = move(client, board["build"], board["done"])
    assert refused.status_code == 409
    assert '"Design API"' in refused.json["message"]
    assert Task.get(board["build"]).stage_id == board["todo"]

    assert move(client, board["design"], board["done"]).status_code == 200     # finish the blocker
    assert move(client, board["build"], board["done"]).status_code == 200      # now allowed


def test_waiting_task_can_still_move_between_other_stages(client, board):
    doing = make_stage(board["id"], "Doing", 2)
    get_db().execute("UPDATE stages SET position = 3 WHERE stage_id = ?", (board["done"],))
    get_db().commit()
    waits(board["build"], board["design"])
    login(client, board["owner"])
    assert move(client, board["build"], doing).status_code == 200


# ---------- routes ----------

def test_member_adds_and_removes_a_link_and_both_are_logged(client, board):
    member = make_user("Ali Hassan")
    add_member(board["id"], member, "member")
    login(client, member)

    added = client.post(f"/tasks/{board['build']}/dependencies", data={"blocker_id": board["design"]})
    assert added.status_code == 302 and added.headers["Location"].endswith(f"/tasks/{board['build']}")
    page = client.get(f"/tasks/{board['build']}").get_data(as_text=True)
    assert "Waits for" in page and "Design API" in page

    removed = client.post(f"/tasks/{board['build']}/dependencies/{board['design']}/delete")
    assert removed.status_code == 302
    assert [e["action_type"] for e in log_entries(board["id"])] == ["dependency_added", "dependency_removed"]


def test_rule_violation_is_shown_not_crashed(client, board):
    waits(board["build"], board["design"])
    login(client, board["owner"])
    response = client.post(f"/tasks/{board['design']}/dependencies", json={"blocker_id": board["build"]})
    assert response.status_code == 400 and "circle" in response.json["message"]
    response = client.post(f"/tasks/{board['design']}/dependencies", json={"blocker_id": "abc"})
    assert response.status_code == 400


def test_viewers_and_strangers_cannot_change_links(client, board):
    viewer = make_user("Omar Fathy")
    add_member(board["id"], viewer, "viewer")
    login(client, viewer)
    assert client.post(f"/tasks/{board['build']}/dependencies",
                       json={"blocker_id": board["design"]}).status_code == 403
    login(client, make_user("Hany Samir"))
    assert client.post(f"/tasks/{board['build']}/dependencies",
                       json={"blocker_id": board["design"]}).status_code == 403
    assert get_db().execute("SELECT COUNT(*) FROM task_dependencies").fetchone()[0] == 0


def test_archived_board_is_read_only(client, board):
    get_db().execute("UPDATE boards SET is_archived = 1 WHERE board_id = ?", (board["id"],))
    get_db().commit()
    login(client, board["owner"])
    assert client.post(f"/tasks/{board['build']}/dependencies",
                       json={"blocker_id": board["design"]}).status_code == 409


# ---------- migration for databases made before FR-25 ----------

def test_existing_database_gets_the_new_table_on_start(tmp_path):
    path = str(tmp_path / "old.db")
    app = create_app("testing", {"DATABASE": path})
    with app.app_context():
        get_db().execute("DROP TABLE task_dependencies")       # simulate a database from Phase 5
        get_db().commit()
    app = create_app("testing", {"DATABASE": path})            # next start
    with app.app_context():
        assert get_db().execute(
            "SELECT name FROM sqlite_master WHERE name = 'task_dependencies'").fetchone() is not None


def test_stylesheet_keeps_the_waits_for_list_styles():
    """FR-25: the "Waits for" list and its Remove links are styled; a merge once dropped these rules."""
    import os
    css_path = os.path.join(os.path.dirname(__file__), os.pardir, "src", "static", "css", "style.css")
    with open(css_path, encoding="utf-8") as f:
        css = f.read()
    assert ".dependency-list" in css and ".link-button" in css
