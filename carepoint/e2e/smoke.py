"""End-to-end smoke test: drives the real UI in a headless browser against a running CarePoint (API + built frontend).

    python e2e/smoke.py http://127.0.0.1:8000          (needs: pip install playwright && playwright install chromium)

Assumes the database was seeded with `python -m scripts.seed`. Writes screenshots to docs/."""
import re
import sys
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
PASSWORD = "CarePoint-demo-1!"
SHOTS = Path(__file__).resolve().parents[1] / "docs"


def sign_in(page, who):
    page.goto(BASE)
    page.get_by_label("Email").fill(f"{who}@carepoint.test")
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in").click()


def sign_out(page):
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("heading", name="Sign in to CarePoint")).to_be_visible()


def next_weekday():
    d = date.today() + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.isoformat()


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1180, "height": 900})
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))

    # --- patient: sees own data, books an appointment, can see who accessed the record ---
    sign_in(page, "mei")
    expect(page.get_by_role("heading", name="My health")).to_be_visible()
    assert page.evaluate("localStorage.length + sessionStorage.length") == 0, "token must not be in browser storage"
    page.get_by_label("Clinician").select_option(label="Dr Wei Chen")
    page.get_by_label("Date").fill(next_weekday())
    page.get_by_role("radio").first.click()
    page.get_by_label("Reason for visit").fill("Migraine review")
    page.get_by_role("button", name="Book appointment").click()
    expect(page.get_by_text("Your appointment is booked.")).to_be_visible()
    expect(page.get_by_text("Migraine review")).to_be_visible()
    page.screenshot(path=str(SHOTS / "patient.png"), full_page=True)
    sign_out(page)

    # --- clinician: critical alert, allergy-blocked prescription with override, AI summary needing approval ---
    sign_in(page, "rao")
    expect(page.get_by_role("heading", name="Clinician workspace")).to_be_visible()
    alerts = page.locator("section", has=page.get_by_role("heading", name=re.compile("Critical results")))
    expect(alerts.get_by_text("Ravi Iyer")).to_be_visible()
    expect(alerts.get_by_text("Critical low")).to_be_visible()
    page.get_by_role("link", name="Ravi Iyer").first.click()
    expect(page.get_by_role("heading", name="Ravi Iyer")).to_be_visible()
    expect(page.get_by_text("NSAIDs (Bronchospasm)")).to_be_visible()
    page.get_by_role("tab", name="Medications").click()
    page.get_by_label("Drug").fill("Ibuprofen")
    page.get_by_label("Dose").fill("400 mg")
    page.get_by_label("Frequency").fill("as needed")
    page.get_by_role("button", name="Prescribe", exact=True).click()
    blocked = page.get_by_role("alert").filter(has_text="Prescription blocked")
    expect(blocked).to_be_visible()
    expect(blocked.get_by_text("contraindicated")).to_be_visible()
    expect(blocked.get_by_role("button", name="Prescribe anyway")).to_be_disabled()
    page.screenshot(path=str(SHOTS / "blocked-prescription.png"), full_page=True)
    blocked.get_by_label(re.compile("Override reason")).fill("Asthma review done; benefit outweighs risk; first dose supervised")
    blocked.get_by_role("button", name="Prescribe anyway").click()
    expect(page.get_by_text("Override reason: Asthma review done")).to_be_visible()

    page.goto(BASE + "/#/")
    page.get_by_role("link", name="Anita Sen").first.click()
    page.get_by_role("tab", name="Notes").click()
    page.get_by_role("button", name="Draft summary").click()
    expect(page.get_by_text("AI-assisted draft")).to_be_visible()
    expect(page.get_by_text("not part of the record until you approve it")).to_be_visible()
    draft_text = page.locator(".summary p").inner_text()
    for identifier in ("Anita", "MRN-1001", "1978-04-12", "555-0101", "anita.sen@example.com"):
        assert identifier not in draft_text, f"identifier leaked into the summary: {identifier}"
    page.get_by_role("button", name="Approve summary").click()
    expect(page.get_by_text("Approved summary")).to_be_visible()
    page.screenshot(path=str(SHOTS / "clinician-notes.png"), full_page=True)
    sign_out(page)

    # --- patient: sees the clinician's access in their own access log ---
    sign_in(page, "anita")
    log = page.locator("section", has=page.get_by_role("heading", name="Who has accessed my record"))
    expect(log.get_by_text("Dr Priya Rao").first).to_be_visible()
    sign_out(page)

    # --- admin: audit trail, integrity check, no clinical data ---
    sign_in(page, "admin")
    expect(page.get_by_role("heading", name="Administration")).to_be_visible()
    expect(page.get_by_text("APPROVE_SUMMARY").first).to_be_visible()
    expect(page.get_by_text("PRESCRIBE").first).to_be_visible()
    page.get_by_role("button", name="Verify audit integrity").click()
    expect(page.get_by_text(re.compile(r"Chain intact: \d+ events verified"))).to_be_visible()
    page.screenshot(path=str(SHOTS / "admin-audit.png"), full_page=True)
    sign_out(page)

    # The only console error allowed is the browser logging the deliberate 409 from the blocked prescription.
    conflicts = [e for e in errors if "409" in e]
    unexpected = [e for e in errors if "409" not in e]
    assert not unexpected, f"unexpected browser console errors: {unexpected}"
    assert len(conflicts) == 1, f"expected exactly one 409 (the blocked prescription), saw {len(conflicts)}"
    browser.close()
print("E2E OK: patient, clinician, patient access log and admin flows all passed in a real browser")
