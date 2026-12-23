import pytest


def test_each_role_sees_only_the_patients_it_should(ctx):
    assert [p["mrn"] for p in ctx.get("anita", "/patients").json()] == ["MRN-1001"]
    assert sorted(p["mrn"] for p in ctx.get("rao", "/patients").json()) == ["MRN-1001", "MRN-1002"]
    assert [p["mrn"] for p in ctx.get("chen", "/patients").json()] == ["MRN-1003"]
    assert ctx.get("admin", "/patients").status_code == 403  # no clinical data for administrators


@pytest.mark.parametrize("suffix", ["", "/observations", "/medications"])
def test_a_patient_cannot_read_another_patients_record(ctx, suffix):
    other = ctx.ids["p_ravi"]
    assert ctx.get("anita", f"/patients/{other}{suffix}").status_code == 404
    assert ctx.get("anita", f"/fhir/Patient/{other}").status_code == 404
    assert ctx.get("anita", "/fhir/Observation", params={"patient": other}).status_code == 404


@pytest.mark.parametrize("suffix", ["", "/observations", "/medications", "/notes"])
def test_a_clinician_cannot_read_another_clinicians_patient(ctx, suffix):
    assert ctx.get("chen", f"/patients/{ctx.ids['p_anita']}{suffix}").status_code == 404
    assert ctx.get("rao", f"/patients/{ctx.ids['p_mei']}{suffix}").status_code == 404


@pytest.mark.parametrize("path", ["/patients/{p}", "/patients/{p}/observations", "/patients/{p}/notes", "/fhir/Patient/{p}", "/alerts"])
def test_administrators_are_denied_clinical_data(ctx, path):
    assert ctx.get("admin", path.format(p=ctx.ids["p_anita"])).status_code == 403


def test_patients_cannot_write_clinical_data(ctx):
    p = ctx.ids["p_anita"]
    assert ctx.post("anita", f"/patients/{p}/observations", {"code": "8867-4", "value": 70, "unit": "bpm"}).status_code == 403
    assert ctx.post("anita", f"/patients/{p}/medications", {"name": "Aspirin", "dose": "75 mg", "frequency": "daily"}).status_code == 403
    assert ctx.post("anita", f"/patients/{p}/notes", {"text": "self note"}).status_code == 403
    assert ctx.get("anita", f"/patients/{p}/notes").status_code == 403


@pytest.mark.parametrize("method,path", [("get", "/patients"), ("get", "/patients/1"), ("get", "/appointments"), ("get", "/alerts"),
                                         ("get", "/audit"), ("get", "/users"), ("get", "/me/access-log"), ("get", "/fhir/Patient/1"),
                                         ("post", "/appointments"), ("get", "/clinicians")])
def test_every_protected_endpoint_requires_authentication(ctx, method, path):
    r = getattr(ctx.client, method)(f"/api{path}")
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"


def test_nonexistent_and_forbidden_patients_are_indistinguishable(ctx):
    forbidden = ctx.get("anita", f"/patients/{ctx.ids['p_ravi']}")
    missing = ctx.get("anita", "/patients/9999")
    assert forbidden.status_code == missing.status_code == 404 and forbidden.json() == missing.json()


def test_denied_attempts_are_recorded_with_the_targeted_patient(ctx):
    ctx.get("anita", f"/patients/{ctx.ids['p_ravi']}")
    denied = [e for e in ctx.audit() if e["outcome"] == "denied"]
    assert denied and denied[0]["actor_name"] == "Anita Sen" and denied[0]["patient_id"] == ctx.ids["p_ravi"]
    ctx.post("anita", f"/patients/{ctx.ids['p_anita']}/notes", {"text": "x"})
    assert any(e["action"] == "ACCESS_DENIED" for e in ctx.audit())
