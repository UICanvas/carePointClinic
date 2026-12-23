import os
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Base, make_engine
from app.main import create_app
from app.seed import DEMO_PASSWORD, seed_demo

NOW = datetime(2026, 12, 14, 8, 0)  # a Monday, 08:00 UTC
TEST_DB_URL = os.getenv("TEST_DATABASE_URL", "sqlite://")  # set to a postgresql+psycopg:// URL to run the suite on PostgreSQL


def fresh_database_url(tmp_path=None) -> str:
    """In-memory SQLite by default; for a real server, start every test from empty tables."""
    if TEST_DB_URL.startswith("sqlite"):
        return f"sqlite:///{tmp_path}/test.db" if tmp_path else TEST_DB_URL
    engine = make_engine(TEST_DB_URL)
    Base.metadata.drop_all(engine)
    engine.dispose()
    return TEST_DB_URL


class Ctx:
    def __init__(self):
        self.clock = {"now": NOW}
        self.settings = Settings(env="dev", database_url=fresh_database_url(), secret="test-secret-" + "x" * 40)
        self.app = create_app(self.settings, now=lambda: self.clock["now"])
        with self.app.state.session_factory() as db:
            self.ids = seed_demo(db, NOW)
        self.client = TestClient(self.app)
        self._headers: dict[str, dict] = {}

    def login(self, who: str) -> dict:
        if who not in self._headers:
            r = self.client.post("/api/auth/login", json={"email": f"{who}@carepoint.test", "password": DEMO_PASSWORD})
            assert r.status_code == 200, r.text
            self._headers[who] = {"Authorization": f"Bearer {r.json()['access_token']}"}
        return self._headers[who]

    def get(self, who: str, path: str, **kw):
        return self.client.get(f"/api{path}", headers=self.login(who), **kw)

    def post(self, who: str, path: str, json=None, **kw):
        return self.client.post(f"/api{path}", headers=self.login(who), json=json, **kw)

    def db(self):
        return self.app.state.session_factory()

    def audit(self, **filters) -> list[dict]:
        r = self.get("admin", "/audit", params={"limit": 500, **filters})
        assert r.status_code == 200
        return r.json()


@pytest.fixture
def ctx() -> Ctx:
    return Ctx()
