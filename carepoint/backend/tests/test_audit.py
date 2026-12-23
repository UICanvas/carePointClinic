from sqlalchemy import delete, update

from app import audit
from app.models import AuditEvent


def test_phi_reads_are_attributed_to_who_read_what(ctx):
    p = ctx.ids["p_anita"]
    for path in (f"/patients/{p}", f"/patients/{p}/observations", f"/patients/{p}/medications", f"/patients/{p}/notes", f"/fhir/Patient/{p}"):
        assert ctx.get("rao", path).status_code == 200
    seen = {e["action"] for e in ctx.audit(patient_id=p) if e["actor_name"] == "Dr Priya Rao"}
    assert {"READ_PATIENT", "READ_OBSERVATIONS", "READ_MEDICATIONS", "READ_NOTES", "READ_FHIR"} <= seen


def test_patients_can_see_who_accessed_their_record_including_denied_attempts(ctx):
    ctx.get("rao", f"/patients/{ctx.ids['p_anita']}")
    ctx.get("chen", f"/patients/{ctx.ids['p_anita']}")  # a clinician who is not on her care team
    ctx.get("ravi", f"/patients/{ctx.ids['p_mei']}")  # unrelated event about a different patient
    log = ctx.get("anita", "/me/access-log").json()
    assert {(e["actor_name"], e["outcome"]) for e in log} >= {("Dr Priya Rao", "allowed"), ("Dr Wei Chen", "denied")}
    assert all(e["patient_id"] == ctx.ids["p_anita"] for e in log)  # nothing about other patients leaks into it
    assert ctx.get("rao", "/me/access-log").status_code == 403


def test_only_administrators_read_the_audit_log_and_the_reading_is_itself_audited(ctx):
    assert ctx.get("rao", "/audit").status_code == 403 and ctx.get("anita", "/users").status_code == 403
    ctx.audit()
    assert any(e["action"] == "READ_AUDIT" and e["actor_name"] == "Saumyasree Banerjee" for e in ctx.audit())
    assert len(ctx.get("admin", "/audit", params={"limit": 2}).json()) == 2
    assert ctx.get("admin", "/audit", params={"limit": 0}).status_code == 422


def test_the_audit_chain_verifies_and_detects_edits_and_deletions(ctx):
    for _ in range(3):
        ctx.get("rao", f"/patients/{ctx.ids['p_anita']}")
    assert ctx.get("admin", "/audit/verify").json() == {"ok": True, "checked": ctx.get("admin", "/audit/verify").json()["checked"], "broken_at": None}

    with ctx.db() as db:  # an attacker with database access rewrites history
        victim = db.query(AuditEvent).filter(AuditEvent.action == "READ_PATIENT").first()
        db.execute(update(AuditEvent).where(AuditEvent.id == victim.id).values(actor_id=ctx.ids["chen"]))
        db.commit()
        broken = audit.verify_chain(db)
    assert broken["ok"] is False and broken["broken_at"] == victim.id

    with ctx.db() as db:
        db.execute(update(AuditEvent).where(AuditEvent.id == victim.id).values(actor_id=ctx.ids["rao"]))
        db.commit()
        assert audit.verify_chain(db)["ok"] is True  # restoring the original makes the chain valid again
        db.execute(delete(AuditEvent).where(AuditEvent.id == victim.id))
        db.commit()
        assert audit.verify_chain(db)["ok"] is False  # deleting an event breaks the chain too


def test_deactivated_users_lose_access_immediately(ctx):
    headers = ctx.login("mei")
    assert ctx.client.patch(f"/api/users/{ctx.ids['mei']}", json={"active": False}, headers=ctx.login("admin")).status_code == 200
    assert ctx.client.get("/api/auth/me", headers=headers).status_code == 401  # existing token stops working
    assert ctx.client.post("/api/auth/login", json={"email": "mei@carepoint.test", "password": "CarePoint-demo-1!"}).status_code == 401
    assert ctx.client.patch(f"/api/users/{ctx.ids['admin']}", json={"active": False}, headers=ctx.login("admin")).status_code == 409
    assert ctx.client.patch("/api/users/9999", json={"active": False}, headers=ctx.login("admin")).status_code == 404


def test_deleting_the_newest_events_is_detected_by_the_chain_head(ctx):
    ctx.get("rao", f"/patients/{ctx.ids['p_anita']}")
    assert ctx.get("admin", "/audit/verify").json()["ok"] is True
    with ctx.db() as db:
        newest = db.query(AuditEvent).order_by(AuditEvent.id.desc()).first()
        db.execute(delete(AuditEvent).where(AuditEvent.id == newest.id))
        db.commit()
        assert audit.verify_chain(db)["ok"] is False  # the chain itself is still consistent; the head hash disagrees


def test_concurrent_requests_do_not_fork_the_audit_chain(tmp_path):
    """Regression test: a real browser sends several requests at once. Each must be appended in order."""
    import threading

    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app
    from app.seed import DEMO_PASSWORD, seed_demo
    from tests.conftest import NOW, fresh_database_url

    app = create_app(Settings(env="dev", database_url=fresh_database_url(tmp_path), secret="s" * 40), now=lambda: NOW)
    with app.state.session_factory() as db:
        ids = seed_demo(db, NOW)
    login = TestClient(app).post("/api/auth/login", json={"email": "rao@carepoint.test", "password": DEMO_PASSWORD})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    statuses, errors = [], []

    def worker():
        try:
            client = TestClient(app)
            for _ in range(5):
                statuses.append(client.get(f"/api/patients/{ids['p_anita']}/observations", headers=headers).status_code)
        except Exception as exc:  # noqa: BLE001
            errors.append(repr(exc))

    threads = [threading.Thread(target=worker) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors and statuses == [200] * 40
    with app.state.session_factory() as db:
        result = audit.verify_chain(db)
        reads = db.query(AuditEvent).filter(AuditEvent.action == "READ_OBSERVATIONS").count()
    assert result["ok"] is True, result
    assert reads == 40  # no event was lost
