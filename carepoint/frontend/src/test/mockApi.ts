import { vi } from "vitest";

export interface Call { method: string; path: string; body: unknown; auth: string | null }
export class Reply { constructor(public status: number, public body: unknown) {} }
export const reply = (status: number, body: unknown) => new Reply(status, body);

type Route = unknown | ((call: Call) => unknown);

/** Replaces fetch with an in-memory API. Routes are keyed "METHOD /path" (query string ignored as a fallback). */
export function mockApi(routes: Record<string, Route>) {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const path = String(url).replace(/^\/api/, "");
    const headers = (init?.headers ?? {}) as Record<string, string>;
    const call: Call = { method, path, body: init?.body ? JSON.parse(String(init.body)) : undefined, auth: headers["Authorization"] ?? null };
    calls.push(call);
    const route = routes[`${method} ${path}`] ?? routes[`${method} ${path.split("?")[0]}`];
    if (route === undefined) return new Response(JSON.stringify({ detail: `no mock for ${method} ${path}` }), { status: 404 });
    const out = typeof route === "function" ? (route as (c: Call) => unknown)(call) : route;
    const r = out instanceof Reply ? out : new Reply(200, out);
    return new Response(JSON.stringify(r.body), { status: r.status, headers: { "Content-Type": "application/json" } });
  }));
  return calls;
}

export const USERS = {
  patient: { id: 4, email: "anita@carepoint.test", role: "patient", full_name: "Anita Sen", active: true },
  clinician: { id: 2, email: "rao@carepoint.test", role: "clinician", full_name: "Dr Priya Rao", active: true },
  admin: { id: 1, email: "admin@carepoint.test", role: "admin", full_name: "Saumyasree Banerjee", active: true },
} as const;

export const login = (who: keyof typeof USERS) => ({ "POST /auth/login": { access_token: `token-${who}`, token_type: "bearer", user: USERS[who] } });

export const PATIENT = {
  id: 1, mrn: "MRN-1001", full_name: "Anita Sen", date_of_birth: "1978-04-12", sex: "female",
  allergies: [{ substance: "Penicillin", reaction: "Rash" }], conditions: ["Hypertension"], primary_clinician_id: 2, primary_clinician_name: "Dr Priya Rao",
};
export const OBS = [
  { id: 1, code: "59408-5", display: "Oxygen saturation", value: 88, unit: "%", flag: "critical-low", critical: true, effective_at: "2026-12-13T09:00:00Z" },
  { id: 2, code: "8867-4", display: "Heart rate", value: 78, unit: "bpm", flag: "normal", critical: false, effective_at: "2026-12-11T09:00:00Z" },
];
