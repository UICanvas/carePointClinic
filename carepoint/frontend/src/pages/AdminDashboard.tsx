import { useState } from "react";
import { api, ApiError } from "../api";
import { ErrorNote } from "../components/ErrorNote";
import { formatDateTime } from "../format";
import type { IntegrityReport } from "../types";
import { useLoad } from "../useLoad";

export function AdminDashboard() {
  const audit = useLoad(() => api.audit(100), []);
  const users = useLoad(() => api.users(), []);
  const [report, setReport] = useState<IntegrityReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  const verify = async () => {
    setError(null);
    try { setReport(await api.verifyAudit()); } catch (e) { setError(e instanceof ApiError ? e.message : "Verification failed."); }
  };
  const toggle = async (id: number, active: boolean) => {
    setError(null);
    try { await api.setActive(id, active); users.reload(); } catch (e) { setError(e instanceof ApiError ? e.message : "Update failed."); }
  };

  return (
    <div className="grid">
      <h1 className="full">Administration</h1>
      <ErrorNote message={error ?? audit.error ?? users.error} />
      <section className="card full"><h2>Users</h2>
        <div className="table-wrap"><table>
          <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th><span className="sr-only">Action</span></th></tr></thead>
          <tbody>{(users.data ?? []).map((u) => (
            <tr key={u.id}><td>{u.full_name}</td><td>{u.email}</td><td>{u.role}</td><td>{u.active ? "Active" : "Deactivated"}</td>
              <td><button type="button" className="btn secondary" onClick={() => toggle(u.id, !u.active)}
                aria-label={`${u.active ? "Deactivate" : "Reactivate"} ${u.full_name}`}>{u.active ? "Deactivate" : "Reactivate"}</button></td></tr>
          ))}</tbody></table></div>
      </section>
      <section className="card full"><h2>Audit log</h2>
        <p className="muted small">Each entry is chained to the previous one by a hash, so edits or deletions are detectable.</p>
        <button type="button" className="btn" onClick={verify}>Verify audit integrity</button>
        {report && (report.ok
          ? <p role="status" className="success">Chain intact: {report.checked} events verified.</p>
          : <p role="alert" className="error">Chain broken at event {report.broken_at}.</p>)}
        <div className="table-wrap"><table>
          <thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>Patient</th><th>Outcome</th><th>Detail</th></tr></thead>
          <tbody>{(audit.data ?? []).map((e) => (
            <tr key={e.id}><td>{formatDateTime(e.ts)}</td><td>{e.actor_name ?? "—"} <span className="muted">({e.actor_role})</span></td>
              <td>{e.action}</td><td>{e.patient_id ?? "—"}</td>
              <td className={e.outcome === "allowed" ? undefined : "denied"}>{e.outcome}</td><td>{e.detail}</td></tr>
          ))}</tbody></table></div>
      </section>
    </div>
  );
}
