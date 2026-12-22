"""Tests for FR-06 invitations (Member B)."""
from datetime import datetime, timedelta, timezone

import pytest

from db import get_db, transaction
from models.board_membership import BoardMembership
from models.invitation import Invitation
from support import add_member, login, make_board, make_user


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def set_expiry(invitation_id, when):
    get_db().execute("UPDATE invitations SET expires_at = ? WHERE invitation_id = ?",
                     (when.strftime("%Y-%m-%d %H:%M:%S"), invitation_id))
    get_db().commit()


def row(invitation_id):
    return get_db().execute("SELECT * FROM invitations WHERE invitation_id = ?", (invitation_id,)).fetchone()


@pytest.fixture
def setup(db):
    owner = make_user("Owen Owner")
    guest = make_user("Gina Guest")
    board = make_board(owner)
    return {"owner": owner, "guest": guest, "board": board}


# ---------- model: create ----------

def test_invitation_is_pending_and_lasts_seven_days(db, setup):
    inv = Invitation.create(setup["board"], setup["owner"], "gina@example.com", "member")
    db.commit()
    assert inv.status == "pending" and inv.role == "member" and inv.invitee_id == setup["guest"]
    sent = datetime.strptime(inv.sent_at, "%Y-%m-%d %H:%M:%S")
    expires = datetime.strptime(inv.expires_at, "%Y-%m-%d %H:%M:%S")
    assert expires - sent == timedelta(days=7)
    assert not inv.isExpired()


def test_email_match_ignores_case_and_spaces(db, setup):
    inv = Invitation.create(setup["board"], setup["owner"], "  GINA@Example.com ", "viewer")
    assert inv.invitee_id == setup["guest"]


def test_unknown_email_is_refused(db, setup):
    with pytest.raises(ValueError, match="No user"):
        Invitation.create(setup["board"], setup["owner"], "nobody@example.com", "member")
    assert db.execute("SELECT COUNT(*) FROM invitations").fetchone()[0] == 0


def test_inviting_a_current_member_fails(db, setup):
    add_member(setup["board"], setup["guest"], "viewer")
    with pytest.raises(ValueError, match="already on this board"):
        Invitation.create(setup["board"], setup["owner"], "gina@example.com", "member")


def test_inviting_the_owner_fails(db, setup):
    with pytest.raises(ValueError, match="already on this board"):
        Invitation.create(setup["board"], setup["owner"], "owen@example.com", "member")


@pytest.mark.parametrize("role", ["owner", "admin", "", None])
def test_only_member_and_viewer_can_be_invited(db, setup, role):
    with pytest.raises(ValueError):
        Invitation.create(setup["board"], setup["owner"], "gina@example.com", role)


@pytest.mark.parametrize("email", ["", "   ", None])
def test_empty_email_is_refused(db, setup, email):
    with pytest.raises(ValueError):
        Invitation.create(setup["board"], setup["owner"], email, "member")


def test_second_open_invitation_for_the_same_person_is_refused(db, setup):
    Invitation.create(setup["board"], setup["owner"], "gina@example.com", "member")
    db.commit()
    with pytest.raises(ValueError, match="pending invitation"):
        Invitation.create(setup["board"], setup["owner"], "gina@example.com", "viewer")


# ---------- model: answer ----------

def test_accept_adds_the_member_with_the_invited_role(db, setup):
    inv = Invitation.create(setup["board"], setup["owner"], "gina@example.com", "viewer")
    inv.accept()
    db.commit()
    assert BoardMembership.find(setup["board"], setup["guest"]).role == "viewer"
    assert row(inv.invitation_id)["status"] == "accepted"


def test_decline_adds_nobody(db, setup):
    inv = Invitation.create(setup["board"], setup["owner"], "gina@example.com", "member")
    inv.decline()
    db.commit()
    assert BoardMembership.find(setup["board"], setup["guest"]) is None
    assert row(inv.invitation_id)["status"] == "declined"


def test_an_expired_invitation_cannot_be_accepted(db, setup):
    inv = Invitation.create(setup["board"], setup["owner"], "gina@example.com", "member")
    set_expiry(inv.invitation_id, utcnow() - timedelta(seconds=1))
    inv = Invitation.get(inv.invitation_id)
    assert inv.isExpired()
    with pytest.raises(ValueError, match="expired"):
        inv.accept()
    assert BoardMembership.find(setup["board"], setup["guest"]) is None


def test_an_expired_invitation_cannot_be_declined_or_listed(db, setup):
    inv = Invitation.create(setup["board"], setup["owner"], "gina@example.com", "member")
    set_expiry(inv.invitation_id, utcnow() - timedelta(days=1))
    with pytest.raises(ValueError, match="expired"):
        Invitation.get(inv.invitation_id).decline()
    assert Invitation.pendingFor(setup["guest"]) == []


def test_an_answered_invitation_cannot_be_answered_again(db, setup):
    inv = Invitation.create(setup["board"], setup["owner"], "gina@example.com", "member")
    inv.decline()
    db.commit()
    with pytest.raises(ValueError, match="already declined"):
        Invitation.get(inv.invitation_id).accept()


def test_after_expiry_the_owner_can_invite_again(db, setup):
    old = Invitation.create(setup["board"], setup["owner"], "gina@example.com", "member")
    set_expiry(old.invitation_id, utcnow() - timedelta(days=1))
    new = Invitation.create(setup["board"], setup["owner"], "gina@example.com", "viewer")
    db.commit()
    assert new.status == "pending"
    assert row(old.invitation_id)["status"] == "expired"


def test_cancel_withdraws_an_open_invitation(db, setup):
    inv = Invitation.create(setup["board"], setup["owner"], "gina@example.com", "member")
    inv.cancel()
    db.commit()
    assert Invitation.pendingFor(setup["guest"]) == []
    with pytest.raises(ValueError):
        inv.cancel()


# ---------- model: pendingFor (used by A's dashboard) ----------

def test_pending_for_lists_only_this_users_open_invitations(db, setup):
    other_board = make_board(setup["owner"], "Second")
    Invitation.create(setup["board"], setup["owner"], "gina@example.com", "member")
    Invitation.create(other_board, setup["owner"], "gina@example.com", "viewer")
    third = make_user("Tom Third")
    Invitation.create(setup["board"], setup["owner"], "tom@example.com", "member")
    db.commit()
    mine = Invitation.pendingFor(setup["guest"])
    assert {i.board_name for i in mine} == {"Graduation Project", "Second"}
    assert all(i.inviter_name == "Owen Owner" for i in mine)
    assert len(Invitation.pendingFor(third)) == 1


# ---------- routes ----------

def test_owner_invites_and_invitee_accepts_through_the_app(client, setup):
    board = setup["board"]
    login(client, setup["owner"])
    reply = client.post(f"/boards/{board}/invitations",
                        data={"email": "gina@example.com", "role": "member"}, follow_redirects=True)
    assert b"Invitation sent" in reply.data

    login(client, setup["guest"])
    page = client.get("/boards/invitations")
    assert b"Graduation Project" in page.data and b"Accept" in page.data
    inv_id = Invitation.pendingFor(setup["guest"])[0].invitation_id
    reply = client.post(f"/boards/invitations/{inv_id}/accept", follow_redirects=True)
    assert reply.status_code == 200 and b"You joined the board" in reply.data
    assert BoardMembership.find(board, setup["guest"]).role == "member"
    actions = [r[0] for r in get_db().execute("SELECT action_type FROM activity_log ORDER BY log_id")]
    assert actions == ["member_invited", "member_joined"]


def test_route_refuses_an_expired_invitation(client, setup):
    inv = Invitation.create(setup["board"], setup["owner"], "gina@example.com", "member")
    set_expiry(inv.invitation_id, utcnow() - timedelta(minutes=1))
    login(client, setup["guest"])
    reply = client.post(f"/boards/invitations/{inv.invitation_id}/accept", follow_redirects=True)
    assert b"expired" in reply.data
    assert BoardMembership.find(setup["board"], setup["guest"]) is None


def test_route_shows_an_error_for_unknown_email_and_for_a_current_member(client, setup):
    add_member(setup["board"], setup["guest"], "member")
    login(client, setup["owner"])
    url = f"/boards/{setup['board']}/invitations"
    assert b"No user with this email" in client.post(
        url, data={"email": "ghost@example.com", "role": "member"}, follow_redirects=True).data
    assert b"already on this board" in client.post(
        url, data={"email": "gina@example.com", "role": "member"}, follow_redirects=True).data
    assert get_db().execute("SELECT COUNT(*) FROM invitations").fetchone()[0] == 0


def test_only_the_invitee_can_answer_an_invitation(client, setup):
    inv = Invitation.create(setup["board"], setup["owner"], "gina@example.com", "member")
    get_db().commit()
    stranger = make_user("Sam Stranger")
    for who in (stranger, setup["owner"]):
        login(client, who)
        assert client.post(f"/boards/invitations/{inv.invitation_id}/accept").status_code == 403
        assert client.post(f"/boards/invitations/{inv.invitation_id}/decline").status_code == 403
    assert row(inv.invitation_id)["status"] == "pending"


@pytest.mark.parametrize("role", ["member", "viewer"])
def test_only_the_owner_can_invite(client, setup, role):
    add_member(setup["board"], setup["guest"], role)
    make_user("Tom Third")
    login(client, setup["guest"])
    reply = client.post(f"/boards/{setup['board']}/invitations", data={"email": "tom@example.com", "role": "member"})
    assert reply.status_code == 403
    assert get_db().execute("SELECT COUNT(*) FROM invitations").fetchone()[0] == 0


def test_guest_is_sent_to_login(client, setup):
    reply = client.post(f"/boards/{setup['board']}/invitations", data={"email": "gina@example.com", "role": "member"})
    assert reply.status_code == 302 and "/login" in reply.headers["Location"]
    assert client.get("/boards/invitations").status_code == 302


def test_archived_board_takes_no_new_invitations(client, setup):
    get_db().execute("UPDATE boards SET is_archived = 1 WHERE board_id = ?", (setup["board"],))
    get_db().commit()
    login(client, setup["owner"])
    reply = client.post(f"/boards/{setup['board']}/invitations",
                        data={"email": "gina@example.com", "role": "member"}, follow_redirects=True)
    assert b"archived" in reply.data
    assert get_db().execute("SELECT COUNT(*) FROM invitations").fetchone()[0] == 0


def test_header_shows_the_number_of_pending_invitations(client, setup):
    Invitation.create(setup["board"], setup["owner"], "gina@example.com", "member")
    get_db().commit()
    login(client, setup["guest"])
    assert b'data-count="invitations">1</span>' in client.get("/boards/").data


def test_owner_can_cancel_an_invitation(client, setup):
    inv = Invitation.create(setup["board"], setup["owner"], "gina@example.com", "member")
    get_db().commit()
    login(client, setup["owner"])
    client.post(f"/boards/{setup['board']}/invitations/{inv.invitation_id}/cancel")
    assert row(inv.invitation_id)["status"] == "cancelled"


def test_transaction_helper_is_used_so_a_failed_accept_saves_nothing(db, setup):
    inv = Invitation.create(setup["board"], setup["owner"], "gina@example.com", "member")
    db.commit()
    with pytest.raises(RuntimeError):
        with transaction():
            Invitation.get(inv.invitation_id).accept()
            raise RuntimeError("crash after the member was added")
    assert BoardMembership.find(setup["board"], setup["guest"]) is None
    assert row(inv.invitation_id)["status"] == "pending"
