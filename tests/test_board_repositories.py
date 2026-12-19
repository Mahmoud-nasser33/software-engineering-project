"""Tests for the board repositories (Bonus 1C). Owner: Member B.

BoardRepository, MembershipRepository, TemplateRepository, InvitationRepository
and ActivityLogRepository: rows come back as models, and every query keeps the
order and filters the models relied on before the refactor.
"""
from models.activity_log import ActivityLog
from models.board import Board
from models.board_membership import BoardMembership
from models.board_template import BoardTemplate
from models.invitation import Invitation
from repositories.activity_log_repository import ActivityLogRepository
from repositories.board_repository import BoardRepository
from repositories.invitation_repository import InvitationRepository
from repositories.membership_repository import MembershipRepository
from repositories.template_repository import TemplateRepository
from support import add_member, make_board, make_stage, make_task, make_user


def test_boards_for_user_active_first_with_role_and_task_count(db):
    owner = make_user()
    old = make_board(owner, "Zeta", archived=True)
    new = make_board(owner, "alpha")
    make_task(make_stage(new, "To Do", 1), owner)
    boards = BoardRepository.for_user(owner)
    assert [type(b) for b in boards] == [Board, Board]
    assert [b.board_id for b in boards] == [new, old]
    assert (boards[0].role, boards[0].task_count) == ("owner", 1)
    assert BoardRepository.for_user(make_user("Sam Lee")) == []


def test_membership_find_members_set_role_and_remove(db):
    owner = make_user("Zoe Owner")
    member = make_user("Adam Member")
    board = make_board(owner)
    add_member(board, member, "member")
    found = MembershipRepository.find_member(board, member)
    assert isinstance(found, BoardMembership) and found.role == "member"
    assert [m.user_id for m in MembershipRepository.members(board)] == [owner, member]  # Owner first
    MembershipRepository.set_role(board, member, "viewer")
    assert MembershipRepository.find_member(board, member).role == "viewer"
    MembershipRepository.remove(board, member)
    assert MembershipRepository.find_member(board, member) is None


def test_templates_in_picker_order(db):
    templates = TemplateRepository.all()
    assert all(isinstance(t, BoardTemplate) for t in templates)
    assert [t.template_id for t in templates] == sorted(t.template_id for t in templates)
    assert len(templates) == 4


def test_invitations_pending_expire_and_has_pending(db):
    owner = make_user("Olga Owner")
    guest = make_user("Gina Guest")
    board = make_board(owner, "Shared")
    invitation_id = InvitationRepository.insert(
        board_id=board, inviter_id=owner, invitee_id=guest, role="member",
        sent_at="2026-01-01 10:00:00", expires_at="2026-01-08 10:00:00",
    )
    assert InvitationRepository.has_pending(board, guest) is True
    pending = InvitationRepository.pending_for_user(guest, "2026-01-02 00:00:00")
    assert [type(i) for i in pending] == [Invitation]
    assert (pending[0].board_name, pending[0].inviter_name) == ("Shared", "Olga Owner")
    assert InvitationRepository.pending_for_board(board, "2026-01-02 00:00:00")[0].invitee_name == "Gina Guest"
    # after the 7 days the invitation is hidden, and expire_old marks it
    assert InvitationRepository.pending_for_user(guest, "2026-01-09 00:00:00") == []
    InvitationRepository.expire_old(board, guest, "2026-01-09 00:00:00")
    assert InvitationRepository.get(invitation_id).status == "expired"
    assert InvitationRepository.has_pending(board, guest) is False


def test_activity_log_filters_count_and_newest_first(db):
    owner = make_user("Omar Owner")
    other = make_user("Bea Other")
    board = make_board(owner)
    ActivityLog.record(board, owner, "task_created", "first")
    ActivityLog.record(board, other, "task_moved", "second")
    ActivityLog.record(board, owner, "task_moved", "third")
    entries = ActivityLogRepository.for_board(board, None, None, 50)
    assert [e.details for e in entries] == ["third", "second", "first"]
    assert isinstance(entries[0], ActivityLog) and entries[0].user_name == "Omar Owner"
    assert [e.details for e in ActivityLogRepository.for_board(board, owner, "task_moved", 50)] == ["third"]
    assert ActivityLogRepository.for_board(board, None, None, 1)[0].details == "third"
    assert ActivityLogRepository.count_for_board(board, None, "task_moved") == 2
    assert ActivityLogRepository.count_for_board(board, other, None) == 1
    assert ActivityLogRepository.action_types(board) == ["task_created", "task_moved"]
    assert ActivityLogRepository.people(board) == [
        {"user_id": other, "name": "Bea Other"}, {"user_id": owner, "name": "Omar Owner"}
    ]
