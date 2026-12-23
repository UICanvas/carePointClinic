import { FLAG_LABEL, formatDate, formatDateTime, formatTime } from "../format";

describe("format", () => {
  it("formats timestamps in UTC and says so", () => {
    expect(formatDateTime("2026-12-15T10:00:00Z")).toBe("15 Dec 2026, 10:00 UTC");
    expect(formatTime("2026-12-15T10:30:00Z")).toBe("10:30");
  });
  it("formats plain dates without shifting the day", () => {
    expect(formatDate("1978-04-12")).toBe("12 April 1978");
  });
  it("labels every clinical flag with a word and a symbol, not colour alone", () => {
    for (const flag of ["normal", "low", "high", "critical-low", "critical-high"] as const) {
      expect(FLAG_LABEL[flag].text.length).toBeGreaterThan(2);
      expect(FLAG_LABEL[flag].symbol.length).toBeGreaterThan(0);
    }
    expect(FLAG_LABEL["critical-high"].text).toBe("Critical high");
  });
});
