# NFR-02: Security

**Requirement:** only authorised users can reach protected pages and actions, and sensitive data is stored safely.

| Check | Test file | What it proves |
|---|---|---|
| Admin routes refuse guests and normal users | `tests/test_admin_users.py`, `tests/test_decorators.py` | A guest is sent to login, a normal user gets 403, and no account is changed |
| Deactivated admin loses access at once | `tests/test_decorators.py` | `@admin_required` checks the account on every request |
| Owner-only board routes (edit, archive, restore, delete, invite) | `tests/test_nfr02_security.py` | A guest, a Viewer and a Team Member get a login redirect or 403, and the board, its members and its invitations are unchanged |
| Reset tokens work once and expire | `tests/test_reset_routes.py`, `tests/test_reset_token_model.py` | A used or expired link is rejected |
| Passwords are stored as hashes only | `tests/test_nfr02_security.py` | The plain password never appears in the `users` table, and the value is a scrypt or pbkdf2 hash |
| Session cookie is HttpOnly | `tests/test_nfr02_security.py` | The `Set-Cookie` header of the session carries `HttpOnly` |

**Result:** passed. All the tests above pass in CI.

**How to reproduce:** `python -m pytest tests/test_nfr02_security.py tests/test_admin_users.py tests/test_decorators.py tests/test_reset_routes.py -q`