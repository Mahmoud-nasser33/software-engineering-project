"""Invitation model (invitations table). FR-06.

Owner: Member B

The Board Owner invites an existing user by email as a Team Member or a Viewer.
The invitee accepts or declines inside the app. An invitation expires 7 days
after it was sent (Config.INVITATION_DAYS).

Methods that change data do not commit: the controller wraps them in
db.transaction(), so a request either saves everything or nothing (NFR-04).
Rule violations raise ValueError with a message that can be shown to the user.

The database stores times with CURRENT_TIMESTAMP, which is UTC, so every time
comparison here uses UTC too.
"""
from datetime import datetime, timedelta, timezone

from db import get_db
from models.base import Model
from models.board_membership import BoardMembership
from models.user import User

INVITABLE_ROLES = ("member", "viewer")
DEFAULT_DAYS = 7
_FORMAT = "%Y-%m-%d %H:%M:%S"


def _utcnow():
    """Current UTC time without a time zone, the same kind of value the database stores."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _now():
    return _utcnow().strftime(_FORMAT)


class Invitation(Model):
    TABLE = "invitations"
    ID = "invitation_id"

    # ---------- queries ----------

    @classmethod
    def pendingFor(cls, user_id):
        """Returns: list of the invitations this user can still answer, newest first.

        Used by the invitations page, the nav badge and A's dashboard (FR-20).
        Expired invitations are left out. Every item also has board_name and
        inviter_name.

        NOTE FOR MEMBER A (dashboard, FR-20): call Invitation.pendingFor(session["user_id"]);
        the invitations page is url_for("boards.my_invitations"). Fields per item:
        invitation_id, board_id, board_name, inviter_name, role, sent_at, expires_at.
        """
        rows = get_db().execute(
            "SELECT i.*, b.name AS board_name, u.name AS inviter_name "
            "FROM invitations i "
            "JOIN boards b ON b.board_id = i.board_id "
            "JOIN users u ON u.user_id = i.inviter_id "
            "WHERE i.invitee_id = ? AND i.status = 'pending' AND i.expires_at > ? "
            "ORDER BY i.sent_at DESC, i.invitation_id DESC",
            (user_id, _now()),
        ).fetchall()
        return [cls.from_row(r) for r in rows]

    @classmethod
    def pendingForBoard(cls, board_id):
        """Returns: list of the open invitations of a board (Members page, Owner view)."""
        rows = get_db().execute(
            "SELECT i.*, u.name AS invitee_name, u.email AS invitee_email "
            "FROM invitations i JOIN users u ON u.user_id = i.invitee_id "
            "WHERE i.board_id = ? AND i.status = 'pending' AND i.expires_at > ? "
            "ORDER BY i.sent_at DESC, i.invitation_id DESC",
            (board_id, _now()),
        ).fetchall()
        return [cls.from_row(r) for r in rows]

    # ---------- FR-06: send ----------

    @classmethod
    def create(cls, board_id, inviter_id, email, role, days=DEFAULT_DAYS):
        """Returns: the new pending Invitation.

        Raises ValueError when the role is not member/viewer, the email is not
        a registered account, the person is already on the board, or an open
        invitation for them already exists.
        """
        if role not in INVITABLE_ROLES:
            raise ValueError("Choose Team Member or Viewer.")
        email = (email or "").strip()
        if not email:
            raise ValueError("Enter the email address of the person you want to invite.")
        invitee = User.findByEmail(email)
        if invitee is None or not getattr(invitee, "is_active", 1):
            raise ValueError("No user with this email address was found.")
        if BoardMembership.find(board_id, invitee.user_id) is not None:
            raise ValueError(f"{invitee.name} is already on this board.")

        conn = get_db()
        # an old unanswered invitation must not block a new one (unique index)
        conn.execute(
            "UPDATE invitations SET status = 'expired' "
            "WHERE board_id = ? AND invitee_id = ? AND status = 'pending' AND expires_at <= ?",
            (board_id, invitee.user_id, _now()),
        )
        if conn.execute(
            "SELECT 1 FROM invitations WHERE board_id = ? AND invitee_id = ? AND status = 'pending'",
            (board_id, invitee.user_id),
        ).fetchone():
            raise ValueError(f"{invitee.name} already has a pending invitation to this board.")

        sent = _utcnow()
        invitation_id = conn.execute(
            "INSERT INTO invitations (board_id, inviter_id, invitee_id, role, sent_at, expires_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (board_id, inviter_id, invitee.user_id, role,
             sent.strftime(_FORMAT), (sent + timedelta(days=days)).strftime(_FORMAT)),
        ).lastrowid
        return cls.get(invitation_id)

    # ---------- FR-06: answer ----------

    def isExpired(self, now=None):
        """Returns: bool: the 7 days are over (or the status already says expired)."""
        if self.status == "expired":
            return True
        now = now or _utcnow()
        return datetime.strptime(str(self.expires_at)[:19], _FORMAT) <= now

    def accept(self):
        """Returns: None: the invitee joins the board and the status becomes 'accepted'.

        Raises ValueError when the invitation is no longer pending, has expired
        or the user is already on the board. Nothing is changed in that case.
        """
        self._check_open()
        if BoardMembership.find(self.board_id, self.invitee_id) is not None:
            raise ValueError("You are already on this board.")
        BoardMembership.add(self.board_id, self.invitee_id, self.role)
        self._set_status("accepted")

    def decline(self):
        """Returns: None: the status becomes 'declined' and nobody joins."""
        self._check_open()
        self._set_status("declined")

    def cancel(self):
        """Returns: None: the Owner withdraws an open invitation."""
        if self.status != "pending":
            raise ValueError("This invitation is no longer open.")
        self._set_status("cancelled")

    # ---------- helpers ----------

    def _check_open(self):
        if self.status != "pending":
            raise ValueError(f"This invitation was already {self.status}.")
        if self.isExpired():
            # the row stays 'pending': pendingFor() and create() already treat it as expired
            raise ValueError("This invitation has expired. Ask the Board Owner to send a new one.")

    def _set_status(self, status):
        get_db().execute(
            "UPDATE invitations SET status = ? WHERE invitation_id = ?", (status, self.invitation_id)
        )
        self.status = status
