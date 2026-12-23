import { api } from "../api";
import { AppointmentList } from "../components/AppointmentList";
import { ErrorNote } from "../components/ErrorNote";
import { FLAG_LABEL, formatDateTime } from "../format";
import { useLoad } from "../useLoad";

export function ClinicianDashboard() {
  const alerts = useLoad(() => api.alerts(), []);
  const patients = useLoad(() => api.patients(), []);
  const appts = useLoad(() => api.appointments(), []);
  return (
    <div className="grid">
      <h1 className="full">Clinician workspace</h1>
      <section className="card full" aria-labelledby="alerts-title">
        <h2 id="alerts-title">Critical results (last 7 days)</h2>
        <ErrorNote message={alerts.error} />
        {(alerts.data ?? []).length === 0 ? <p className="muted">No critical results.</p> : (
          <ul className="list">{(alerts.data ?? []).map((a) => (
            <li key={a.observation.id} className="alert-row">
              <div><a href={`#/patients/${a.patient_id}`}><strong>{a.patient_name}</strong></a>
                <div>{a.observation.display}: {a.observation.value} {a.observation.unit}{" "}
                  <span className={`badge flag-${a.observation.flag}`}><span aria-hidden="true">{FLAG_LABEL[a.observation.flag].symbol}</span> {FLAG_LABEL[a.observation.flag].text}</span></div>
                <div className="muted">{formatDateTime(a.observation.effective_at)}</div></div>
            </li>
          ))}</ul>
        )}
      </section>
      <section className="card"><h2>My patients</h2>
        <ErrorNote message={patients.error} />
        <ul className="list">{(patients.data ?? []).map((p) => (
          <li key={p.id}><div><a href={`#/patients/${p.id}`}><strong>{p.full_name}</strong></a>
            <div className="muted">{p.mrn} · {p.conditions.join(", ") || "No conditions recorded"}</div></div></li>
        ))}</ul>
      </section>
      <section className="card"><h2>Upcoming schedule</h2>
        <ErrorNote message={appts.error} />
        <AppointmentList appointments={appts.data ?? []} role="clinician" onChanged={appts.reload} />
      </section>
    </div>
  );
}
