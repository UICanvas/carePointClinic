import { useState, type FormEvent } from "react";
import { api, ApiError } from "../api";
import { ErrorNote } from "../components/ErrorNote";
import { ObservationTable } from "../components/ObservationTable";
import { formatDate, formatDateTime } from "../format";
import { OBSERVATION_TYPES, type DrugWarning, type Patient } from "../types";
import { useLoad } from "../useLoad";

type Tab = "results" | "medications" | "notes";

export function PatientDetail({ id }: { id: number }) {
  const patient = useLoad(() => api.patient(id), [id]);
  const [tab, setTab] = useState<Tab>("results");
  if (patient.error) return <><a href="#/">← Back</a><ErrorNote message={patient.error} /></>;
  if (!patient.data) return <p role="status">Loading…</p>;
  const p: Patient = patient.data;
  return (
    <div className="stack">
      <a href="#/">← All patients</a>
      <section className="card">
        <h1>{p.full_name}</h1>
        <p className="muted">{p.mrn} · born {formatDate(p.date_of_birth)} · {p.sex}</p>
        <p><strong>Conditions:</strong> {p.conditions.join(", ") || "None recorded"}</p>
        <p className={p.allergies.length ? "allergy" : undefined}>
          <strong>Allergies:</strong>{" "}
          {p.allergies.length ? p.allergies.map((a) => `${a.substance}${a.reaction ? ` (${a.reaction})` : ""}`).join("; ") : "None recorded"}
        </p>
      </section>
      <div role="tablist" aria-label="Record sections" className="tabs">
        {(["results", "medications", "notes"] as Tab[]).map((t) => (
          <button key={t} role="tab" type="button" aria-selected={tab === t} className={tab === t ? "tab active" : "tab"} onClick={() => setTab(t)}>
            {t[0]?.toUpperCase()}{t.slice(1)}
          </button>
        ))}
      </div>
      <section className="card" role="tabpanel">
        {tab === "results" && <ResultsPanel id={id} />}
        {tab === "medications" && <MedicationsPanel id={id} />}
        {tab === "notes" && <NotesPanel id={id} />}
      </section>
    </div>
  );
}

function ResultsPanel({ id }: { id: number }) {
  const obs = useLoad(() => api.observations(id), [id]);
  const [code, setCode] = useState<string>(OBSERVATION_TYPES[0].code);
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const type = OBSERVATION_TYPES.find((t) => t.code === code) ?? OBSERVATION_TYPES[0];

  const submit = async (e: FormEvent) => {
    e.preventDefault(); setError(null); setSaved(null);
    try {
      const o = await api.addObservation(id, { code, value: Number(value), unit: type.unit });
      setSaved(`Recorded ${o.display} ${o.value} ${o.unit}: ${o.flag.replace("-", " ")}.`);
      setValue(""); obs.reload();
    } catch (err) { setError(err instanceof ApiError ? err.message : "Could not save the result."); }
  };
  return (
    <>
      <h2>Results</h2>
      <ErrorNote message={obs.error} />
      <ObservationTable observations={obs.data ?? []} />
      <form onSubmit={submit} className="inline-form" aria-label="Record a result">
        <label>Measurement
          <select value={code} onChange={(e) => setCode(e.target.value)}>
            {OBSERVATION_TYPES.map((t) => <option key={t.code} value={t.code}>{t.label} ({t.unit})</option>)}
          </select>
        </label>
        <label>Value <input type="number" step="any" value={value} onChange={(e) => setValue(e.target.value)} required /></label>
        <button type="submit" className="btn" disabled={value === ""}>Record result</button>
      </form>
      <ErrorNote message={error} />
      {saved && <p role="status" className="success">{saved}</p>}
    </>
  );
}

function WarningList({ warnings }: { warnings: DrugWarning[] }) {
  return (
    <ul className="warnings">
      {warnings.map((w, i) => (
        <li key={i} className={w.severity === "contraindicated" ? "warn-block" : "warn-caution"}>
          <strong>{w.severity === "contraindicated" ? "Contraindicated" : w.severity === "caution" ? "Caution" : "Note"}:</strong> {w.message}
        </li>
      ))}
    </ul>
  );
}

function MedicationsPanel({ id }: { id: number }) {
  const meds = useLoad(() => api.medications(id), [id]);
  const [form, setForm] = useState({ name: "", dose: "", frequency: "" });
  const [blocked, setBlocked] = useState<DrugWarning[] | null>(null);
  const [override, setOverride] = useState("");
  const [error, setError] = useState<string | null>(null);

  const send = async (overrideReason?: string) => {
    setError(null);
    try {
      await api.prescribe(id, { ...form, ...(overrideReason ? { override_reason: overrideReason } : {}) });
      setForm({ name: "", dose: "", frequency: "" }); setBlocked(null); setOverride(""); meds.reload();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.warnings.length) setBlocked(err.warnings);
      else setError(err instanceof ApiError ? err.message : "Could not prescribe.");
    }
  };
  const submit = (e: FormEvent) => { e.preventDefault(); setBlocked(null); void send(); };
  const stop = async (medId: number) => {
    try { await api.stopMedication(id, medId); meds.reload(); } catch (e) { setError(e instanceof ApiError ? e.message : "Could not stop."); }
  };

  return (
    <>
      <h2>Medications</h2>
      <ErrorNote message={meds.error ?? error} />
      <ul className="list">{(meds.data ?? []).map((m) => (
        <li key={m.id}><div><strong>{m.name}</strong> {m.dose} · {m.frequency} <span className="muted">({m.status})</span>
          {m.warnings.length > 0 && <WarningList warnings={m.warnings} />}
          {m.override_reason && <div className="muted">Override reason: {m.override_reason}</div>}</div>
          {m.status === "active" && <button type="button" className="btn secondary" onClick={() => stop(m.id)} aria-label={`Stop ${m.name}`}>Stop</button>}
        </li>
      ))}</ul>
      <form onSubmit={submit} className="inline-form" aria-label="Prescribe a medication">
        <label>Drug <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required /></label>
        <label>Dose <input value={form.dose} onChange={(e) => setForm({ ...form, dose: e.target.value })} required /></label>
        <label>Frequency <input value={form.frequency} onChange={(e) => setForm({ ...form, frequency: e.target.value })} required /></label>
        <button type="submit" className="btn">Prescribe</button>
      </form>
      {blocked && (
        <div className="block-panel" role="alert">
          <h3>Prescription blocked</h3>
          <WarningList warnings={blocked} />
          <label>Override reason (recorded in the audit log)
            <textarea value={override} onChange={(e) => setOverride(e.target.value)} rows={2} maxLength={300} />
          </label>
          <button type="button" className="btn danger" disabled={!override.trim()} onClick={() => send(override.trim())}>Prescribe anyway</button>
        </div>
      )}
    </>
  );
}

function NotesPanel({ id }: { id: number }) {
  const notes = useLoad(() => api.notes(id), [id]);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const run = async (fn: () => Promise<unknown>, fallback: string) => {
    setError(null);
    try { await fn(); notes.reload(); } catch (e) { setError(e instanceof ApiError ? e.message : fallback); }
  };
  const submit = (e: FormEvent) => { e.preventDefault(); void run(async () => { await api.addNote(id, text.trim()); setText(""); }, "Could not save the note."); };
  return (
    <>
      <h2>Notes</h2>
      <ErrorNote message={notes.error ?? error} />
      <form onSubmit={submit} className="stack" aria-label="Add a note">
        <label>New note <textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} maxLength={5000} required /></label>
        <button type="submit" className="btn" disabled={!text.trim()}>Save note</button>
      </form>
      <ul className="list">{(notes.data ?? []).map((n) => (
        <li key={n.id} className="note">
          <div>
            <div className="muted">{formatDateTime(n.created_at)} · {n.author_name}</div>
            <p>{n.text}</p>
            {n.draft_summary && (
              <div className="summary">
                <strong>{n.summary_status === "approved" ? "Approved summary" : "AI-assisted draft"}</strong>
                {n.summary_status !== "approved" && <span className="muted"> (not part of the record until you approve it)</span>}
                <p>{n.draft_summary}</p>
              </div>
            )}
            <div className="actions">
              <button type="button" className="btn secondary" onClick={() => run(() => api.draftSummary(id, n.id), "Could not draft a summary.")}>
                {n.draft_summary ? "Redraft summary" : "Draft summary"}
              </button>
              {n.summary_status === "draft" && (
                <button type="button" className="btn" onClick={() => run(() => api.approveSummary(id, n.id), "Could not approve.")}>Approve summary</button>
              )}
            </div>
          </div>
        </li>
      ))}</ul>
    </>
  );
}
