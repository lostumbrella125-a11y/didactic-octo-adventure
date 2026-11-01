"""Password hashing (bcrypt) and JWT (HS256)."""

from __future__ import annotations

import hashlib
import secrets
from base64 import b64encode
from datetime import datetime, timedelta

import bcrypt
import jwt


def _prehash(password: str) -> bytes:
    # bcrypt only uses the first 72 bytes; passwords may be up to 128 chars (and multi-byte), so hash first.
    return b64encode(hashlib.sha256(password.encode("utf-8")).digest())


def hash_password(password: str, rounds: int) -> str:
    return bcrypt.hashpw(_prehash(password), bcrypt.gensalt(rounds=rounds)).decode("ascii")


def check_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(_prehash(password), hashed.encode("ascii"))
    except ValueError:
        return False


class PasswordChecker:
    """Checks passwords; for unknown emails it checks against a dummy hash of the same cost so login timing
    doesn't reveal whether the email exists."""

    def __init__(self, rounds: int) -> None:
        self.rounds = rounds
        self._dummy = hash_password(secrets.token_urlsafe(16), rounds)

    def hash(self, password: str) -> str:
        return hash_password(password, self.rounds)

    def verify(self, password: str, hashed: str | None) -> bool:
        if hashed is None:
            check_password(password, self._dummy)
            return False
        return check_password(password, hashed)


def make_token(user_id: str, secret: str, now: datetime, ttl_days: int) -> str:
    claims = {"sub": user_id, "iat": int(now.timestamp()), "exp": int((now + timedelta(days=ttl_days)).timestamp())}
    return jwt.encode(claims, secret, algorithm="HS256")


def read_token(token: str, secret: str, now: datetime) -> str | None:
    """-> user id, or None for any invalid/expired/tampered token."""
    try:
        claims = jwt.decode(token, secret, algorithms=["HS256"], options={"require": ["sub", "iat", "exp"],
                                                                         "verify_exp": False, "verify_iat": False,
                                                                         "verify_nbf": False})
    except jwt.PyJWTError:
        return None
    exp = claims.get("exp")
    sub = claims.get("sub")
    if not isinstance(exp, (int, float)) or exp <= now.timestamp():
        return None
    if not isinstance(sub, str) or not sub:
        return None
    return sub
