from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time
from datetime import datetime, timedelta, timezone

import jwt

ISSUER = "carepoint"
_N, _R, _P = 2**14, 8, 1  # scrypt cost parameters


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    return f"scrypt${_N}${_R}${_P}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        digest = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt_b64), n=int(n), r=int(r), p=int(p))
        return hmac.compare_digest(digest, base64.b64decode(digest_b64))
    except (ValueError, TypeError):
        return False


DUMMY_HASH = hash_password("not-a-real-password")  # verified against when the email is unknown (uniform timing)


def create_token(user_id: int, secret: str, minutes: int, now: datetime | None = None) -> str:
    issued = (now or datetime.now(timezone.utc)).replace(tzinfo=timezone.utc)
    payload = {"sub": str(user_id), "iss": ISSUER, "iat": issued, "exp": issued + timedelta(minutes=minutes)}
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_token(token: str, secret: str, now: datetime) -> int | None:
    """Returns the user id, or None for any invalid, expired or tampered token.
    Expiry is judged against the application clock (the same one that issued the token)."""
    try:
        claims = jwt.decode(token, secret, algorithms=["HS256"], issuer=ISSUER,
                            options={"require": ["exp", "iat", "sub", "iss"], "verify_exp": False, "verify_iat": False,
                                     "verify_nbf": False})
        ts = now.replace(tzinfo=timezone.utc).timestamp()
        if claims["exp"] <= ts or claims["iat"] > ts + 60:
            return None
        return int(claims["sub"])
    except (jwt.PyJWTError, ValueError, KeyError, TypeError):
        return None


class LoginThrottle:
    """Per-account lockout after repeated failures (in-process; use Redis for several instances)."""

    def __init__(self, max_failures: int, lockout_minutes: int, clock=time.monotonic):
        self.max, self.window, self.clock = max_failures, lockout_minutes * 60, clock
        self.failures: dict[str, list[float]] = {}

    def _recent(self, key: str) -> list[float]:
        cutoff = self.clock() - self.window
        self.failures[key] = [t for t in self.failures.get(key, []) if t > cutoff]
        return self.failures[key]

    def locked(self, key: str) -> bool:
        return len(self._recent(key)) >= self.max

    def fail(self, key: str) -> None:
        self._recent(key).append(self.clock())

    def reset(self, key: str) -> None:
        self.failures.pop(key, None)
