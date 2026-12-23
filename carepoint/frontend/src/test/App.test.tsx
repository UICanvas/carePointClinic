import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { AuthProvider } from "../auth";
import { login, mockApi, OBS, PATIENT, reply, USERS } from "./mockApi";

const renderApp = () => render(<AuthProvider><App /></AuthProvider>);

async function signIn(email = "x@carepoint.test") {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Email"), email);
  await user.type(screen.getByLabelText("Password"), "pw");
  await user.click(screen.getByRole("button", { name: "Sign in" }));
  return user;
}

const patientRoutes = {
  ...login("patient"),
  "GET /patients": [PATIENT], "GET /appointments": [], "GET /clinicians": [{ id: 2, full_name: "Dr Priya Rao" }],
  "GET /patients/1/observations": OBS, "GET /patients/1/medications": [],
  "GET /me/access-log": [{ id: 9, ts: "2026-12-13T10:00:00Z", actor_name: "Dr Priya Rao", actor_role: "clinician", action: "READ_PATIENT", patient_id: 1, outcome: "allowed", detail: "" },
                         { id: 10, ts: "2026-12-13T11:00:00Z", actor_name: "Dr Wei Chen", actor_role: "clinician", action: "READ_PATIENT", patient_id: 1, outcome: "denied", detail: "" }],
};

describe("App", () => {
  it("starts on the sign-in form", () => {
    mockApi({});
    renderApp();
    expect(screen.getByRole("heading", { name: "Sign in to CarePoint" })).toBeInTheDocument();
  });

  it("shows the server's message for a failed sign-in and stays signed out", async () => {
    mockApi({ "POST /auth/login": reply(401, { detail: "Incorrect email or password." }) });
    renderApp();
    await signIn();
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect email or password.");
    expect(screen.getByRole("heading", { name: "Sign in to CarePoint" })).toBeInTheDocument();
  });

  it("gives a patient their own view, with flagged results and the access log", async () => {
    mockApi(patientRoutes);
    renderApp();
    await signIn();
    expect(await screen.findByRole("heading", { name: "My health" })).toBeInTheDocument();
    expect(await screen.findByText("Critical low")).toBeInTheDocument();
    const log = await screen.findByText("Who has accessed my record");
    const section = log.closest("section") as HTMLElement;
    expect(await within(section).findByText("Dr Wei Chen")).toBeInTheDocument();
    expect(within(section).getByText("denied")).toBeInTheDocument(); // refused attempts are visible to the patient
    expect(screen.queryByText("Clinician workspace")).not.toBeInTheDocument();
  });

  it("keeps the session token out of browser storage and sends it as a bearer token", async () => {
    const calls = mockApi(patientRoutes);
    renderApp();
    await signIn();
    await screen.findByRole("heading", { name: "My health" });
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
    expect(calls.find((c) => c.path === "/patients")?.auth).toBe("Bearer token-patient");
  });

  it("signs out, clears the token and returns to the form", async () => {
    const calls = mockApi(patientRoutes);
    renderApp();
    const user = await signIn();
    await screen.findByRole("heading", { name: "My health" });
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { name: "Sign in to CarePoint" })).toBeInTheDocument();
    calls.length = 0;
    await user.type(screen.getByLabelText("Email"), "a@b.c");
    expect(calls).toHaveLength(0);
  });

  it("signs the user out when the server says the session has expired", async () => {
    mockApi({ ...patientRoutes, "GET /patients": reply(401, { detail: "Not authenticated" }) });
    renderApp();
    await signIn();
    expect(await screen.findByRole("heading", { name: "Sign in to CarePoint" })).toBeInTheDocument();
  });

  it("gives a clinician the workspace with critical alerts and a link to each patient", async () => {
    mockApi({
      ...login("clinician"), "GET /patients": [PATIENT], "GET /appointments": [],
      "GET /alerts": [{ patient_id: 1, patient_name: "Anita Sen", observation: OBS[0] }],
    });
    renderApp();
    await signIn();
    expect(await screen.findByRole("heading", { name: "Clinician workspace" })).toBeInTheDocument();
    const alerts = (await screen.findByRole("heading", { name: /Critical results/ })).closest("section") as HTMLElement;
    expect(within(alerts).getByText(/Oxygen saturation: 88/)).toBeInTheDocument();
    expect(within(alerts).getByText("Critical low")).toBeInTheDocument();
    expect(within(alerts).getByRole("link", { name: "Anita Sen" })).toHaveAttribute("href", "#/patients/1");
  });

  it("shows allergies prominently on the clinician's patient record", async () => {
    window.location.hash = "#/patients/1";
    mockApi({ ...login("clinician"), "GET /patients/1": PATIENT, "GET /patients/1/observations": OBS });
    renderApp();
    await signIn();
    expect(await screen.findByRole("heading", { name: "Anita Sen" })).toBeInTheDocument();
    expect(screen.getByText(/Penicillin \(Rash\)/).closest("p")).toHaveClass("allergy");
    expect(await screen.findByText("Critical low")).toBeInTheDocument();
  });

  it("gives an administrator the audit log and integrity check, but no clinical data", async () => {
    const calls = mockApi({
      ...login("admin"), "GET /users": Object.values(USERS), "GET /audit/verify": { ok: true, checked: 42, broken_at: null },
      "GET /audit?limit=100": [{ id: 1, ts: "2026-12-13T10:00:00Z", actor_name: "Dr Priya Rao", actor_role: "clinician", action: "READ_PATIENT", patient_id: 1, outcome: "allowed", detail: "" }],
    });
    renderApp();
    const user = await signIn();
    expect(await screen.findByRole("heading", { name: "Administration" })).toBeInTheDocument();
    expect(await screen.findByText("READ_PATIENT")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Verify audit integrity" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Chain intact: 42 events verified.");
    expect(calls.some((c) => c.path.startsWith("/patients"))).toBe(false);
  });

  it("reports an unreachable server instead of failing silently", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("network down"); }));
    renderApp();
    await signIn();
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Cannot reach the server"));
  });
});
