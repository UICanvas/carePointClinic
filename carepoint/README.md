# CarePoint

[![CI](https://github.com/YOUR_USERNAME/carepoint/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_USERNAME/carepoint/actions)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![TypeScript](https://img.shields.io/badge/TypeScript-strict-3178c6)
![License](https://img.shields.io/badge/license-MIT-green)

A full-stack **patient portal and clinician workspace**: FastAPI + SQLAlchemy + PostgreSQL on the back end, React + TypeScript on the front end. Patients book appointments and see their results; clinicians review critical alerts, record results, prescribe with safety checks and draft AI-assisted note summaries; administrators review a tamper-evident audit trail.

> **All data is synthetic, and this is a demonstration, not a compliant product.** Passing these tests does not make an application HIPAA- or GDPR-compliant. See [What this is not](#what-this-is-not).

| Patient | Clinician: blocked prescription |
|---|---|
| ![Patient dashboard](docs/patient.png) | ![Blocked prescription](docs/blocked-prescription.png) |

| Clinician: AI summary awaiting approval | Admin: audit integrity |
|---|---|
| ![Clinician notes](docs/clinician-notes.png) | ![Admin audit](docs/admin-audit.png) |

## Why this is more than CRUD

Healthcare software is defined by what it must **refuse** to do. These are the design decisions the project is built around:

| Risk | Control | Where it is tested |
|---|---|---|
| A user reads another patient's record | Three roles with different rules: patients see only themselves, clinicians only their own patients, administrators **no** clinical data (minimum necessary). Unauthorised and non-existent records return the same `404`, so existence isn't revealed | `test_access.py` |
| Nobody can tell who viewed a record | Every read and write of patient data is audited with actor, action, patient and outcome, including **denied** attempts. Patients can see their own access log | `test_audit.py`, E2E |
| Audit log is edited or deleted | Each event's hash covers the previous one (a hash chain) plus a chain-head record, so edits, deletions and tail truncation are all detected. Admins can verify integrity in the UI | `test_audit.py` |
| Critical result is missed | Observations are validated (unit and plausibility), flagged normal / low / high / critical, and critical results surface on the clinician's home screen | `test_clinical.py`, frontend tests |
| Unsafe prescription | Documented allergies (including class-level, e.g. "NSAIDs") **block** a prescription until a reason is recorded; duplicate therapy and interactions warn | `test_clinical.py`, E2E |
| Double-booked slot | Application checks **and** a database partial unique index, so concurrent requests can't both win | `test_appointments.py` |
| Patient data sent to an AI model | Direct identifiers (name, MRN, dates, phone, email, SSN pattern) are redacted before text reaches any summarizer; the result is a **draft** that isn't part of the record until the clinician approves it | `test_notes.py`, E2E |
| Stolen or forged token | Role is read from the database on every request, never from the token; `alg=none`, wrong issuer, tampered and expired tokens are rejected; deactivation takes effect immediately | `test_auth.py` |
| Password guessing | scrypt hashing with per-user salt, per-account lockout, uniform timing for unknown users | `test_auth.py` |
| Information leaks in errors | Validation errors never echo submitted values (e.g. passwords); unhandled errors return a generic 500 | `test_auth.py` |
| Token theft from the browser | The session token is held in memory only, never in `localStorage` or `sessionStorage` | frontend tests, E2E |

## Architecture

```
React + TypeScript (Vite)  ──/api──►  FastAPI  ──►  PostgreSQL (SQLite for local dev and tests)
  role-based screens                    │
  in-memory token                       ├─ auth + RBAC + per-patient authorization
                                        ├─ audit (hash-chained, lock-serialised)
                                        ├─ services: scheduling, clinical rules, FHIR mapping, PHI redaction
                                        └─ summarizer: rule-based by default, Azure OpenAI optional
```

## Features by role

- **Patient:** upcoming appointments, booking (clinician, date, available times), cancellation (not within 2 hours), results with flags, medications, and a log of everyone who accessed their record.
- **Clinician:** critical results for the last 7 days across their patients, patient list and schedule, per-patient results entry, prescribing with allergy and interaction checks, notes with AI-drafted summaries, FHIR export.
- **Administrator:** user activation, the audit log, and an integrity check.
- **Interoperability:** read-only HL7 **FHIR R4** `Patient` and `Observation` endpoints with LOINC codes and interpretation codes.

## Run it

```bash
# Backend (Python 3.10+)
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m scripts.seed                              # synthetic demo data (SQLite file)
uvicorn app.main:create_app --factory --port 8000   # API docs at http://127.0.0.1:8000/api/docs

# Frontend (Node 22)
cd frontend && npm ci && npm run dev                # http://localhost:5173, proxies /api to :8000
```

Demo logins (development only; password `CarePoint-demo-1!`): `admin@`, `rao@` (clinician), `chen@` (clinician), `anita@`, `ravi@`, `mei@` (patients), all `@carepoint.test`.

One container stack: `docker compose up --build`, then `docker compose run --rm backend python -m scripts.seed`.

## Tests

```bash
cd backend  && pytest -q                      # 108 tests, SQLite
cd backend  && TEST_DATABASE_URL=postgresql+psycopg://USER:PASS@HOST/DB pytest -q    # the same 108 on PostgreSQL
cd frontend && npm run typecheck && npm test  # strict TypeScript; 23 tests
python e2e/smoke.py http://127.0.0.1:8000     # a real browser walks all four roles (needs Playwright)
```

### What the end-to-end test caught

The unit and API tests all passed, yet the first browser run reported the audit chain as **broken**. A browser fires several requests at once, and two concurrent requests could read the same "latest hash" before either committed, forking the chain. Sequential tests could never trigger it. The fix: every audit write first takes a lock on a single chain-head row (a no-op `UPDATE`, which locks on both SQLite and PostgreSQL), then reads the head and appends. A regression test sends 40 concurrent requests and checks nothing is lost and the chain verifies; with the lock removed that test fails, with it restored it passes.

## What is and isn't verified

**Run here:** backend lint (ruff); 108 backend tests on SQLite **and** on PostgreSQL 16; strict `tsc`; 23 frontend tests; a production build; one scripted browser run (headless Chromium) through the patient, clinician, patient-access-log and administrator flows against the real API and built frontend, with the audit chain verified afterwards.

**Written but not run in the build environment:** the Dockerfiles, `docker-compose.yml`, the nginx config, the GitHub Actions workflow, and the Azure OpenAI summarizer against a live service (its request shape is unit-tested with a fake client). Treat these as reviewed drafts to smoke-test before relying on them. There is no ESLint setup yet.

## What this is not

- **Not compliant.** HIPAA, GDPR and similar regimes need organisational controls, agreements, risk assessments, retention policy and breach processes that code cannot provide.
- **Clinical logic is illustrative.** Reference ranges, critical thresholds, the 14-drug formulary and the one interaction rule are teaching data. Real systems use governed sources and clinical-safety review. Cross-reactivity (e.g. penicillin and cephalosporins) isn't modelled.
- **Redaction is a safeguard, not a guarantee.** Pattern-based redaction misses free-text names it doesn't know. A real deployment also needs a processing agreement and a model endpoint that doesn't retain prompts.
- **Authentication is basic.** No multi-factor authentication, no refresh tokens, symmetric JWT signing, in-process login throttling, and users re-sign-in on page refresh because the token isn't persisted.
- **The audit chain proves consistency, not provenance.** Someone with full database write access could rewrite the chain and head together. Defend that with periodically exported head hashes in write-once storage.
- Other gaps: no Alembic migrations (tables are created at start-up), no field-level encryption at rest, no consent management or break-glass access, accessibility only checked by construction (labels, roles, text status) and not audited with a tool.

## Roadmap

- [ ] Alembic migrations; field-level encryption for sensitive columns
- [ ] Multi-factor authentication, refresh tokens and an httpOnly cookie session
- [ ] Anchor the audit chain head to external write-once storage
- [ ] Consent records and break-glass access with mandatory justification
- [ ] FHIR write operations and SMART-on-FHIR launch
- [ ] ESLint, an automated accessibility check (axe) in the browser test, and Playwright in the frontend test suite
- [ ] Evaluate the AI summaries (omissions and invented facts) on a labelled set before any real use

## Project structure

```
backend/app/        main, config, db, models, security, audit, deps, schemas, seed
backend/app/routers auth, clinical, appointments, admin, fhir
backend/app/services scheduling, clinical, fhir, redaction, summarizer
backend/tests/      108 tests
frontend/src/       api, auth, pages, components, tests (23)
e2e/smoke.py        browser test across all roles
docker/, .github/   container and CI definitions
docs/               screenshots from the real run
```

## Author

**Saumyasree Banerjee**: Applied AI Engineer / Application Architect, GenAI and AI developer tooling in financial services.

[LinkedIn](https://www.linkedin.com/in/YOUR_PROFILE) · [GitHub](https://github.com/YOUR_USERNAME)

## License

MIT
