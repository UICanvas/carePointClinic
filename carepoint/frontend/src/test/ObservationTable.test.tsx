import { render, screen } from "@testing-library/react";
import { ObservationTable } from "../components/ObservationTable";
import type { Observation } from "../types";
import { OBS } from "./mockApi";

describe("ObservationTable", () => {
  it("shows critical results with text and a highlighted row", () => {
    render(<ObservationTable observations={OBS as Observation[]} />);
    const critical = screen.getByText("Oxygen saturation").closest("tr");
    expect(critical).toHaveClass("row-critical");
    expect(critical).toHaveTextContent("88 %");
    expect(critical).toHaveTextContent("Critical low");
    expect(screen.getByText("Heart rate").closest("tr")).not.toHaveClass("row-critical");
    expect(screen.getByText("Normal")).toBeInTheDocument();
  });
  it("has an empty state", () => {
    render(<ObservationTable observations={[]} />);
    expect(screen.getByText("No results recorded yet.")).toBeInTheDocument();
  });
});
