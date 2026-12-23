import pytest

from app.services.clinical import check_prescription, flag_observation


@pytest.mark.parametrize("code,value,flag", [
    ("8867-4", 39, "critical-low"), ("8867-4", 40, "low"), ("8867-4", 59, "low"), ("8867-4", 60, "normal"),
    ("8867-4", 100, "normal"), ("8867-4", 101, "high"), ("8867-4", 130, "high"), ("8867-4", 131, "critical-high"),
    ("59408-5", 100, "normal"), ("59408-5", 95, "normal"), ("59408-5", 94, "low"), ("59408-5", 90, "low"), ("59408-5", 89, "critical-low"),
    ("8480-6", 139, "normal"), ("8480-6", 140, "high"), ("8480-6", 181, "critical-high"), ("8480-6", 69, "critical-low"),
    ("8462-4", 89, "normal"), ("8462-4", 90, "high"),
    ("8310-5", 36.1, "normal"), ("8310-5", 37.9, "high"), ("8310-5", 39.6, "critical-high"), ("8310-5", 34.9, "critical-low"),
    ("2339-0", 53, "critical-low"), ("2339-0", 69, "low"), ("2339-0", 141, "high"), ("2339-0", 401, "critical-high"),
])
def test_observation_flag_boundaries(code, value, flag):
    assert flag_observation(code, value) == flag


def obs(ctx, who, patient, **body):
    return ctx.post(who, f"/patients/{ctx.ids[patient]}/observations", body)


def test_entering_a_critical_result_flags_it_and_raises_an_alert(ctx):
    r = obs(ctx, "rao", "p_anita", code="8867-4", value=135, unit="bpm")
    assert r.status_code == 201 and r.json()["flag"] == "critical-high" and r.json()["critical"] is True
    alerts = ctx.get("rao", "/alerts").json()
    assert {a["patient_name"] for a in alerts} == {"Anita Sen", "Ravi Iyer"}  # Ravi's seeded SpO2 of 88 is also critical
    assert ctx.get("chen", "/alerts").json() == []  # Chen's patient has none; alerts are scoped to your own patients


def test_old_critical_results_age_out_of_alerts(ctx):
    obs(ctx, "rao", "p_anita", code="8867-4", value=135, unit="bpm", effective_at="2026-12-01T08:00:00Z")
    assert "Anita Sen" not in {a["patient_name"] for a in ctx.get("rao", "/alerts").json()}


@pytest.mark.parametrize("body,fragment", [
    ({"code": "8867-4", "value": 70, "unit": "mmHg"}, "must be recorded in bpm"),
    ({"code": "8867-4", "value": 7000, "unit": "bpm"}, "not a plausible"),
    ({"code": "0000-0", "value": 1, "unit": "x"}, "Unsupported"),
    ({"code": "8867-4", "value": 70, "unit": "bpm", "effective_at": "2027-01-01T00:00:00Z"}, "future"),
])
def test_invalid_observations_are_rejected_with_a_clear_message(ctx, body, fragment):
    r = obs(ctx, "rao", "p_anita", **body)
    assert r.status_code == 422 and fragment in r.json()["detail"]


def test_patients_see_their_results_with_flags(ctx):
    rows = ctx.get("ravi", f"/patients/{ctx.ids['p_ravi']}/observations").json()
    spo2 = next(o for o in rows if o["code"] == "59408-5")
    assert spo2["flag"] == "critical-low" and spo2["critical"] and spo2["effective_at"].endswith("Z")
    assert len(ctx.get("ravi", f"/patients/{ctx.ids['p_ravi']}/observations", params={"code": "2339-0"}).json()) == 1


def rx(ctx, who, patient, **body):
    return ctx.post(who, f"/patients/{ctx.ids[patient]}/medications", body)


def test_prescribing_against_a_documented_allergy_is_blocked_until_overridden(ctx):
    r = rx(ctx, "rao", "p_anita", name="Amoxicillin", dose="500 mg", frequency="three times daily")
    assert r.status_code == 409
    detail = r.json()["detail"]
    assert detail["warnings"][0]["severity"] == "contraindicated" and "Penicillin" in detail["warnings"][0]["message"]
    assert not any(m["name"] == "Amoxicillin" for m in ctx.get("rao", f"/patients/{ctx.ids['p_anita']}/medications").json())
    ok = rx(ctx, "rao", "p_anita", name="Amoxicillin", dose="500 mg", frequency="tid", override_reason="Allergy re-assessed; supervised first dose")
    assert ok.status_code == 201 and ok.json()["override_reason"].startswith("Allergy re-assessed")
    log = ctx.audit()
    assert any(e["action"] == "PRESCRIBE" and e["outcome"] == "denied" for e in log)
    assert any(e["action"] == "PRESCRIBE" and "(override)" in e["detail"] for e in log)


def test_class_level_allergies_are_matched(ctx):
    r = rx(ctx, "rao", "p_ravi", name="Ibuprofen", dose="400 mg", frequency="as needed")  # Ravi: NSAIDs allergy
    assert r.status_code == 409 and r.json()["detail"]["warnings"][0]["type"] == "allergy"


def test_duplicate_therapy_and_interactions_warn_but_do_not_block(ctx):
    dup = rx(ctx, "rao", "p_anita", name="Enalapril", dose="5 mg", frequency="daily")  # Anita already takes lisinopril (ACE inhibitor)
    assert dup.status_code == 201 and dup.json()["warnings"][0]["type"] == "duplicate"
    assert rx(ctx, "chen", "p_mei", name="Warfarin", dose="5 mg", frequency="daily").status_code == 201
    inter = rx(ctx, "chen", "p_mei", name="Ibuprofen", dose="200 mg", frequency="as needed")
    assert inter.status_code == 201 and any(w["type"] == "interaction" for w in inter.json()["warnings"])
    unknown = rx(ctx, "chen", "p_mei", name="Moonwort", dose="1 g", frequency="daily")
    assert unknown.json()["warnings"][0]["type"] == "unknown-drug"


def test_pure_prescription_checks():
    assert check_prescription("Paracetamol", [], []) == []
    w = check_prescription("Penicillin V", [{"substance": "penicillin", "reaction": "Hives"}], [])
    assert w[0].type == "allergy"
    assert not check_prescription("Metformin", [{"substance": "Penicillin"}], [("Lisinopril", "ace inhibitor")])


def test_stopping_a_medication_and_the_cross_patient_guard(ctx):
    meds = ctx.get("rao", f"/patients/{ctx.ids['p_anita']}/medications").json()
    mid = meds[0]["id"]
    assert ctx.post("rao", f"/patients/{ctx.ids['p_ravi']}/medications/{mid}/stop").status_code == 404  # med belongs to Anita
    assert ctx.post("rao", f"/patients/{ctx.ids['p_anita']}/medications/{mid}/stop").json()["status"] == "stopped"


def test_fhir_resources_carry_loinc_codes_and_interpretations(ctx):
    r = ctx.get("rao", f"/fhir/Patient/{ctx.ids['p_anita']}")
    assert r.headers["content-type"].startswith("application/fhir+json")
    p = r.json()
    assert p["resourceType"] == "Patient" and p["birthDate"] == "1978-04-12" and p["name"][0]["family"] == "Sen"
    bundle = ctx.get("ravi", "/fhir/Observation", params={"patient": ctx.ids["p_ravi"]}).json()
    assert bundle["resourceType"] == "Bundle" and bundle["total"] == 3
    spo2 = next(e["resource"] for e in bundle["entry"] if e["resource"]["code"]["coding"][0]["code"] == "59408-5")
    assert spo2["code"]["coding"][0]["system"] == "http://loinc.org"
    assert spo2["interpretation"][0]["coding"][0]["code"] == "LL" and spo2["valueQuantity"]["value"] == 88
