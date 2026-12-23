import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BookAppointment } from "../components/BookAppointment";
import { toIsoDate } from "../format";
import { mockApi, reply } from "./mockApi";

// Dates are relative to today: the form's date input rejects anything before today, so fixed dates would rot.
const day = (offset: number) => toIsoDate(new Date(Date.now() + offset * 24 * 3600 * 1000));
const DAY = day(3), EMPTY_DAY = day(4);
const routes = {
  "GET /clinicians": [{ id: 3, full_name: "Dr Wei Chen" }, { id: 2, full_name: "Dr Priya Rao" }],
  [`GET /clinicians/3/slots?date=${DAY}`]: { date: DAY, slots: [`${DAY}T09:00:00Z`, `${DAY}T09:30:00Z`] },
};

async function pickClinicianAndDate() {
  const user = userEvent.setup();
  await user.selectOptions(await screen.findByLabelText("Clinician"), "3");
  fireEvent.change(screen.getByLabelText("Date"), { target: { value: DAY } });
  return user;
}

describe("BookAppointment", () => {
  it("offers the available times and cannot be submitted before one is chosen", async () => {
    mockApi(routes);
    render(<BookAppointment onBooked={() => {}} />);
    const user = await pickClinicianAndDate();
    const submit = screen.getByRole("button", { name: "Book appointment" });
    expect(submit).toBeDisabled();
    expect(await screen.findByRole("radio", { name: "09:30" })).toHaveAttribute("aria-checked", "false");
    await user.click(screen.getByRole("radio", { name: "09:30" }));
    expect(screen.getByRole("radio", { name: "09:30" })).toHaveAttribute("aria-checked", "true");
    await user.type(screen.getByLabelText("Reason for visit"), "Check-up");
    expect(submit).toBeEnabled();
  });

  it("books with the exact payload and tells the user", async () => {
    const onBooked = vi.fn();
    const calls = mockApi({ ...routes, "POST /appointments": reply(201, { id: 1 }) });
    render(<BookAppointment onBooked={onBooked} />);
    const user = await pickClinicianAndDate();
    await user.click(await screen.findByRole("radio", { name: "09:00" }));
    await user.type(screen.getByLabelText("Reason for visit"), "  Check-up  ");
    await user.click(screen.getByRole("button", { name: "Book appointment" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Your appointment is booked.");
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ clinician_id: 3, start: `${DAY}T09:00:00Z`, reason: "Check-up" });
    expect(onBooked).toHaveBeenCalledTimes(1);
  });

  it("shows the server's message when the slot has just been taken", async () => {
    mockApi({ ...routes, "POST /appointments": reply(409, { detail: "That time is no longer available." }) });
    render(<BookAppointment onBooked={() => {}} />);
    const user = await pickClinicianAndDate();
    await user.click(await screen.findByRole("radio", { name: "09:00" }));
    await user.type(screen.getByLabelText("Reason for visit"), "Check-up");
    await user.click(screen.getByRole("button", { name: "Book appointment" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That time is no longer available.");
  });

  it("says so when a day has no times", async () => {
    mockApi({ ...routes, [`GET /clinicians/3/slots?date=${EMPTY_DAY}`]: { date: EMPTY_DAY, slots: [] } });
    render(<BookAppointment onBooked={() => {}} />);
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Clinician"), "3");
    fireEvent.change(screen.getByLabelText("Date"), { target: { value: EMPTY_DAY } });
    expect(await screen.findByText("No times are available that day.")).toBeInTheDocument();
  });
});
