from __future__ import annotations

import os
from dataclasses import dataclass

DEV_SECRET = "dev-only-secret-change-me-0123456789abcdef"


@dataclass(frozen=True)
class Settings:
    env: str
    database_url: str
    secret: str
    token_minutes: int = 30
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    static_dir: str | None = None


def load_settings() -> Settings:
    env = os.getenv("CAREPOINT_ENV", "dev")
    secret = os.getenv("CAREPOINT_SECRET", "")
    if env == "prod" and (len(secret) < 32 or secret == DEV_SECRET):
        raise RuntimeError("CAREPOINT_SECRET must be set to a random value of at least 32 characters in prod")
    return Settings(
        env=env,
        database_url=os.getenv("DATABASE_URL", "sqlite:///./carepoint.db"),
        secret=secret or DEV_SECRET,
        static_dir=os.getenv("CAREPOINT_STATIC") or None,
    )
