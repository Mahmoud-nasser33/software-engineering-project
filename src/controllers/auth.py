"""auth blueprint: FR-01 register / log in / log out, FR-02 password reset, FR-03 profile.

Owner: Member A
"""
from flask import Blueprint

auth_bp = Blueprint("auth", __name__)

# TODO (A): /register, /login, /logout             -> FR-01
# TODO (A): /reset, /reset/<token>                 -> FR-02
# TODO (A): /profile                               -> FR-03
