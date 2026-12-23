import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { PatientDetail } from "../pages/PatientDetail";
import { mockApi, OBS, PATIENT, reply } from "./mockApi";

const base = { "GET /patients/1": PATIENT, "GET /patients/1/observations": OBS, "GET /patients/1/medications": [], "GET /patients/1/notes": [] };

describe("PatientDetail", () => {
  it("records a result and reports how it was flagged", async () => {
    const calls = mockApi({
      ...base,
      "POST /patients/1/observations": reply(201, { id: 5, code: "8867-4", display: "Heart rate", value: 135, unit: "bpm", flag: "critical-high", critical: true, effective_at: "2026-12-14T08:00:00Z" }),
    });
    render(<PatientDetail id={1} />);
    const user = userEvent.setup();
    await screen.findByRole("heading", { name: "Anita Sen" });
    await user.type(await screen.findByLabelText("Value"), "135");
    await user.click(screen.getByRole("button", { name: "Record result" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Recorded Heart rate 135 bpm: critical high.");
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ code: "8867-4", value: 135, unit: "bpm" });
  });

  it("blocks a contraindicated prescription until a reason is given, then sends the override", async () => {
    let attempt = 0;
    const calls = mockApi({
      ...base,
      "POST /patients/1/medications": () => (++attempt === 1
        ? reply(409, { detail: { message: "Contraindicated.", warnings: [{ type: "allergy", severity: "contraindicated", message: "Documented allergy to Penicillin (Rash); Amoxicillin is contraindicated." }] } })
        : reply(201, { id: 7, name: "Amoxicillin", drug_class: "penicillin", dose: "500 mg", frequency: "tid", status: "active", started_at: "2026-12-14T08:00:00Z", warnings: [], override_reason: "reassessed" })),
    });
    render(<PatientDetail id={1} />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("tab", { name: "Medications" }));
    await user.type(await screen.findByLabelText("Drug"), "Amoxicillin");
    await user.type(screen.getByLabelText("Dose"), "500 mg");
    await user.type(screen.getByLabelText("Frequency"), "tid");
    await user.click(screen.getByRole("button", { name: "Prescribe" }));

    const panel = await screen.findByRole("alert");
    expect(panel).toHaveTextContent("Prescription blocked");
    expect(panel).toHaveTextContent("Documented allergy to Penicillin (Rash)");
    const anyway = screen.getByRole("button", { name: "Prescribe anyway" });
    expect(anyway).toBeDisabled(); // cannot override without a reason
    await user.type(screen.getByLabelText(/Override reason/), "reassessed");
    await user.click(anyway);
    await vi.waitFor(() => expect(screen.queryByText("Prescription blocked")).not.toBeInTheDocument());
    const posts = calls.filter((c) => c.method === "POST");
    expect(posts).toHaveLength(2);
    expect(posts[0]?.body).toEqual({ name: "Amoxicillin", dose: "500 mg", frequency: "tid" });
    expect(posts[1]?.body).toEqual({ name: "Amoxicillin", dose: "500 mg", frequency: "tid", override_reason: "reassessed" });
  });

  it("labels an AI summary as a draft until the clinician approves it", async () => {
    const note = { id: 3, author_name: "Dr Priya Rao", created_at: "2026-12-11T09:00:00Z", text: "Reports headaches.", draft_summary: "Headaches reported.", summary_status: "draft", ai_generated: true };
    const calls = mockApi({
      ...base, "GET /patients/1/notes": [note],
      "POST /patients/1/notes/3/summary/approve": { ...note, summary_status: "approved" },
    });
    render(<PatientDetail id={1} />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("tab", { name: "Notes" }));
    expect(await screen.findByText("AI-assisted draft")).toBeInTheDocument();
    expect(screen.getByText(/not part of the record until you approve it/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Approve summary" }));
    expect(calls.some((c) => c.method === "POST" && c.path === "/patients/1/notes/3/summary/approve")).toBe(true);
  });

  it("reports a record that cannot be opened", async () => {
    mockApi({ "GET /patients/9": reply(404, { detail: "Patient not found" }) });
    render(<PatientDetail id={9} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Patient not found");
  });
});
