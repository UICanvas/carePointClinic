import { useState } from "react";
import { api, ApiError } from "../api";
import { formatDateTime } from "../format";
import type { Appointment, Role } from "../types";
import { ErrorNote } from "./ErrorNote";

export function AppointmentList({ appointments, role, onChanged }: { appointments: Appointment[]; role: Role; onChanged: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const cancel = async (a: Appointment) => {
    setError(null);
    try { await api.cancelAppointment(a.id); onChanged(); }
    catch (e) { setError(e instanceof ApiError ? e.message : "Could not cancel."); }
  };
  if (appointments.length === 0) return <p className="muted">No upcoming appointments.</p>;
  return (
    <>
      <ErrorNote message={error} />
      <ul className="list">
        {appointments.map((a) => (
          <li key={a.id}>
            <div>
              <strong>{formatDateTime(a.start)}</strong>
              <div className="muted">{role === "patient" ? a.clinician_name : a.patient_name} · {a.reason}</div>
            </div>
            <button type="button" className="btn secondary" onClick={() => cancel(a)} aria-label={`Cancel appointment on ${formatDateTime(a.start)}`}>Cancel</button>
          </li>
        ))}
      </ul>
    </>
  );
}
