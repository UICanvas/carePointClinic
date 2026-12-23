import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError } from "../api";
import { formatTime, toIsoDate } from "../format";
import type { Clinician } from "../types";
import { ErrorNote } from "./ErrorNote";

export function BookAppointment({ onBooked }: { onBooked: () => void }) {
  const [clinicians, setClinicians] = useState<Clinician[]>([]);
  const [clinicianId, setClinicianId] = useState("");
  const [date, setDate] = useState("");
  const [slots, setSlots] = useState<string[] | null>(null);
  const [slot, setSlot] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const today = new Date();
  const max = new Date(today.getTime() + 60 * 24 * 3600 * 1000);

  useEffect(() => { api.clinicians().then(setClinicians).catch(() => setError("Could not load clinicians.")); }, []);
  useEffect(() => {
    setSlot(""); setSlots(null);
    if (!clinicianId || !date) return;
    let cancelled = false;
    api.slots(Number(clinicianId), date)
      .then((r) => { if (!cancelled) { setSlots(r.slots); setError(null); } })
      .catch((e) => { if (!cancelled) setError(e instanceof ApiError ? e.message : "Could not load times."); });
    return () => { cancelled = true; };
  }, [clinicianId, date]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null); setDone(null);
    try {
      await api.book({ clinician_id: Number(clinicianId), start: slot, reason: reason.trim() });
      setDone("Your appointment is booked.");
      setSlot(""); setReason(""); setSlots(null); setDate("");
      onBooked();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not book the appointment.");
      if (err instanceof ApiError && err.status === 409) setDate((d) => d); // slot list refreshes on the next change
    }
  };

  return (
    <form onSubmit={submit} className="stack" aria-labelledby="book-title">
      <h3 id="book-title">Book an appointment</h3>
      <label>Clinician
        <select value={clinicianId} onChange={(e) => setClinicianId(e.target.value)} required>
          <option value="">Choose a clinician</option>
          {clinicians.map((c) => <option key={c.id} value={c.id}>{c.full_name}</option>)}
        </select>
      </label>
      <label>Date
        <input type="date" value={date} min={toIsoDate(today)} max={toIsoDate(max)} onChange={(e) => setDate(e.target.value)} required />
      </label>
      {slots && slots.length === 0 && <p className="muted">No times are available that day.</p>}
      {slots && slots.length > 0 && (
        <div role="radiogroup" aria-label="Available times" className="slots">
          {slots.map((s) => (
            <button type="button" role="radio" aria-checked={slot === s} key={s} className={`slot${slot === s ? " selected" : ""}`} onClick={() => setSlot(s)}>
              {formatTime(s)}
            </button>
          ))}
        </div>
      )}
      <label>Reason for visit
        <input value={reason} maxLength={200} onChange={(e) => setReason(e.target.value)} required />
      </label>
      <ErrorNote message={error} />
      {done && <p role="status" className="success">{done}</p>}
      <button type="submit" className="btn" disabled={!slot || !reason.trim()}>Book appointment</button>
    </form>
  );
}
