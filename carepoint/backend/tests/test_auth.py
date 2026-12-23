import jwt
import pytest

from app.config import DEV_SECRET, load_settings
from app.security import create_token, decode_token, hash_password, verify_password
from app.seed import DEMO_PASSWORD
from tests.conftest import NOW


def login(ctx, email, password):
    return ctx.client.post("/api/auth/login", json={"email": email, "password": password})


def test_login_returns_a_working_token_and_the_user(ctx):
    r = login(ctx, "anita@carepoint.test", DEMO_PASSWORD)
    assert r.status_code == 200 and r.json()["user"]["role"] == "patient" and "password" not in r.text
    me = ctx.client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.status_code == 200 and me.json()["email"] == "anita@carepoint.test"


def test_wrong_password_and_unknown_email_look_identical(ctx):
    a = login(ctx, "anita@carepoint.test", "wrong")
    b = login(ctx, "nobody@carepoint.test", "wrong")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_repeated_failures_lock_the_account_even_for_the_right_password(ctx):
    for _ in range(5):
        assert login(ctx, "anita@carepoint.test", "nope").status_code == 401
    assert login(ctx, "anita@carepoint.test", DEMO_PASSWORD).status_code == 429
    assert any(e["action"] == "LOGIN_BLOCKED" for e in ctx.audit())
    assert login(ctx, "ravi@carepoint.test", DEMO_PASSWORD).status_code == 200  # other accounts unaffected


def test_validation_errors_never_echo_the_submitted_password(ctx):
    r = ctx.client.post("/api/auth/login", json={"email": "x", "password": "SuperSecret123"})
    assert r.status_code == 422 and "SuperSecret123" not in r.text and "input" not in r.text


def test_missing_garbage_and_forged_tokens_are_rejected(ctx):
    uid = ctx.ids["anita"]
    secret = ctx.settings.secret
    cases = {
        "none": None,
        "garbage": "not-a-token",
        "wrong secret": create_token(uid, "another-secret-" + "y" * 40, 30, NOW),
        "expired": create_token(uid, secret, 30, NOW.replace(year=2020)),
        "unsigned alg=none": jwt.encode({"sub": str(uid), "iss": "carepoint", "iat": 1, "exp": 9999999999}, None, algorithm="none"),
        "wrong issuer": jwt.encode({"sub": str(uid), "iss": "evil", "iat": 1, "exp": 9999999999}, secret, algorithm="HS256"),
    }
    for name, token in cases.items():
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        assert ctx.client.get("/api/auth/me", headers=headers).status_code == 401, name


def test_a_role_claim_inside_the_token_is_ignored(ctx):
    forged = jwt.encode({"sub": str(ctx.ids["anita"]), "iss": "carepoint", "role": "admin",
                         "iat": int(NOW.timestamp()) - 10, "exp": int(NOW.timestamp()) + 600}, ctx.settings.secret, algorithm="HS256")
    r = ctx.client.get("/api/audit", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 403  # still a patient: the role comes from the database


def test_expiry_follows_the_application_clock(ctx):
    headers = ctx.login("anita")
    assert ctx.client.get("/api/auth/me", headers=headers).status_code == 200
    ctx.clock["now"] = NOW.replace(hour=9)  # 30-minute token, 1 hour later
    assert ctx.client.get("/api/auth/me", headers=headers).status_code == 401


def test_password_hashing_is_salted_and_tamper_evident():
    h1, h2 = hash_password("Correct-horse-1"), hash_password("Correct-horse-1")
    assert h1 != h2 and verify_password("Correct-horse-1", h1) and not verify_password("wrong", h1)
    assert not verify_password("Correct-horse-1", h1[:-4] + "AAAA")
    assert not verify_password("x", "plaintext") and not verify_password("x", "md5$1$2$3$a$b")


def test_prod_refuses_to_start_without_a_strong_secret(monkeypatch):
    monkeypatch.setenv("CAREPOINT_ENV", "prod")
    monkeypatch.delenv("CAREPOINT_SECRET", raising=False)
    with pytest.raises(RuntimeError):
        load_settings()
    monkeypatch.setenv("CAREPOINT_SECRET", DEV_SECRET)
    with pytest.raises(RuntimeError):
        load_settings()
    monkeypatch.setenv("CAREPOINT_SECRET", "a" * 48)
    assert load_settings().env == "prod"


def test_decode_rejects_a_token_issued_in_the_future():
    assert decode_token(create_token(1, "s" * 40, 30, NOW.replace(year=2030)), "s" * 40, NOW) is None


def test_security_headers_and_no_cache_on_api_responses(ctx):
    r = ctx.client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store" and "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_unhandled_errors_return_a_generic_500_without_internals(ctx):
    @ctx.app.get("/api/boom")
    def boom():
        raise RuntimeError("patient John Doe SSN 123-45-6789")

    from fastapi.testclient import TestClient

    r = TestClient(ctx.app, raise_server_exceptions=False).get("/api/boom")
    assert r.status_code == 500 and r.json() == {"detail": "Internal server error"} and "SSN" not in r.text
