import { api } from "../api";
import { AppointmentList } from "../components/AppointmentList";
import { BookAppointment } from "../components/BookAppointment";
import { ErrorNote } from "../components/ErrorNote";
import { ObservationTable } from "../components/ObservationTable";
import { formatDateTime } from "../format";
import { useLoad } from "../useLoad";

export function PatientDashboard() {
  const me = useLoad(async () => (await api.patients())[0] ?? null, []);
  const patientId = me.data?.id;
  const appts = useLoad(() => api.appointments(), []);
  const obs = useLoad(async () => (patientId ? api.observations(patientId) : []), [patientId]);
  const meds = useLoad(async () => (patientId ? api.medications(patientId) : []), [patientId]);
  const log = useLoad(() => api.accessLog(), []);

  return (
    <div className="grid">
      <h1 className="full">My health</h1>
      <ErrorNote message={me.error ?? obs.error ?? meds.error} />
      <section className="card"><h2>Upcoming appointments</h2>
        <ErrorNote message={appts.error} />
        <AppointmentList appointments={appts.data ?? []} role="patient" onChanged={appts.reload} />
      </section>
      <section className="card"><BookAppointment onBooked={appts.reload} /></section>
      <section className="card full"><h2>My results</h2><ObservationTable observations={obs.data ?? []} /></section>
      <section className="card"><h2>My medications</h2>
        {(meds.data ?? []).length === 0 ? <p className="muted">No medications recorded.</p> : (
          <ul className="list">{(meds.data ?? []).map((m) => (
            <li key={m.id}><div><strong>{m.name}</strong> {m.dose}<div className="muted">{m.frequency} · {m.status}</div></div></li>
          ))}</ul>
        )}
      </section>
      <section className="card"><h2>Who has accessed my record</h2>
        <p className="muted small">Every view of your record is logged, including attempts that were refused.</p>
        <ErrorNote message={log.error} />
        <ul className="list compact">{(log.data ?? []).slice(0, 15).map((e) => (
          <li key={e.id}><div><strong>{e.actor_name ?? "Unknown"}</strong> ({e.actor_role}) · {e.action.replaceAll("_", " ").toLowerCase()}
            <div className="muted">{formatDateTime(e.ts)}{e.outcome !== "allowed" && <> · <span className="denied">{e.outcome}</span></>}</div></div></li>
        ))}</ul>
      </section>
    </div>
  );
}
