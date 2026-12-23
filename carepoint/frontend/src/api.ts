import type {
  Alert, Appointment, AuditEvent, Clinician, DrugWarning, IntegrityReport, Medication, Note, Observation, Patient, Slots, User,
} from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string, public warnings: DrugWarning[] = []) {
    super(message);
  }
}

// The token lives only in memory: it is never written to localStorage or sessionStorage, so a script
// injected into the page cannot read it back later. (Production would use an httpOnly cookie plus CSRF protection.)
let token: string | null = null;
let onUnauthorized: (() => void) | null = null;

export const setToken = (t: string | null) => { token = t; };
export const setUnauthorizedHandler = (fn: (() => void) | null) => { onUnauthorized = fn; };

function messageFrom(detail: unknown, fallback: string): { message: string; warnings: DrugWarning[] } {
  if (typeof detail === "string") return { message: detail, warnings: [] };
  if (Array.isArray(detail)) return { message: detail.map((d) => (d as { msg?: string }).msg ?? "Invalid value").join("; "), warnings: [] };
  if (detail && typeof detail === "object") {
    const d = detail as { message?: string; warnings?: DrugWarning[] };
    return { message: d.message ?? fallback, warnings: d.warnings ?? [] };
  }
  return { message: fallback, warnings: [] };
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers["Authorization"] = `Bearer ${token}`;
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Check your connection and try again.");
  }
  if (res.status === 401 && token) onUnauthorized?.(); // an expired session signs the user out
  if (!res.ok) {
    let detail: unknown;
    try { detail = (await res.json() as { detail?: unknown }).detail; } catch { /* non-JSON error body */ }
    const { message, warnings } = messageFrom(detail, res.statusText || "Request failed");
    throw new ApiError(res.status, message, warnings);
  }
  return (await res.json()) as T;
}

const get = <T,>(path: string) => request<T>("GET", path);
const post = <T,>(path: string, body?: unknown) => request<T>("POST", path, body ?? {});

export const api = {
  login: (email: string, password: string) => post<{ access_token: string; user: User }>("/auth/login", { email, password }),
  clinicians: () => get<Clinician[]>("/clinicians"),
  slots: (clinicianId: number, date: string) => get<Slots>(`/clinicians/${clinicianId}/slots?date=${encodeURIComponent(date)}`),
  book: (b: { clinician_id: number; start: string; reason: string; patient_id?: number }) => post<Appointment>("/appointments", b),
  appointments: () => get<Appointment[]>("/appointments"),
  cancelAppointment: (id: number) => post<Appointment>(`/appointments/${id}/cancel`),
  patients: () => get<Patient[]>("/patients"),
  patient: (id: number) => get<Patient>(`/patients/${id}`),
  observations: (id: number) => get<Observation[]>(`/patients/${id}/observations`),
  addObservation: (id: number, b: { code: string; value: number; unit: string }) => post<Observation>(`/patients/${id}/observations`, b),
  medications: (id: number) => get<Medication[]>(`/patients/${id}/medications`),
  prescribe: (id: number, b: { name: string; dose: string; frequency: string; override_reason?: string }) =>
    post<Medication>(`/patients/${id}/medications`, b),
  stopMedication: (id: number, medId: number) => post<Medication>(`/patients/${id}/medications/${medId}/stop`),
  notes: (id: number) => get<Note[]>(`/patients/${id}/notes`),
  addNote: (id: number, text: string) => post<Note>(`/patients/${id}/notes`, { text }),
  draftSummary: (id: number, noteId: number) => post<Note>(`/patients/${id}/notes/${noteId}/summary`),
  approveSummary: (id: number, noteId: number) => post<Note>(`/patients/${id}/notes/${noteId}/summary/approve`),
  alerts: () => get<Alert[]>("/alerts"),
  accessLog: () => get<AuditEvent[]>("/me/access-log"),
  audit: (limit = 100) => get<AuditEvent[]>(`/audit?limit=${limit}`),
  verifyAudit: () => get<IntegrityReport>("/audit/verify"),
  users: () => get<User[]>("/users"),
  setActive: (id: number, active: boolean) => request<User>("PATCH", `/users/${id}`, { active }),
};
