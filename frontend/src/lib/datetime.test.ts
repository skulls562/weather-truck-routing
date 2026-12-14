import { describe, expect, it } from "vitest";
import { localInputToIso, nextFullHour, toLocalInputValue } from "./datetime";

describe("datetime helpers", () => {
  it("rounds up to the next full hour", () => {
    const next = nextFullHour(new Date(2026, 11, 14, 8, 20, 30));
    expect([next.getHours(), next.getMinutes(), next.getSeconds()]).toEqual([9, 0, 0]);
  });

  it("rolls over midnight", () => {
    const next = nextFullHour(new Date(2026, 11, 14, 23, 59));
    expect([next.getDate(), next.getHours()]).toEqual([15, 0]);
  });

  it("round-trips a local value through ISO", () => {
    const local = toLocalInputValue(new Date(2026, 11, 14, 8, 5));
    expect(local).toBe("2026-12-14T08:05");
    const iso = localInputToIso(local);
    expect(iso).not.toBeNull();
    expect(new Date(iso ?? "").getHours()).toBe(8);
  });

  it("rejects invalid input", () => {
    expect(localInputToIso("")).toBeNull();
    expect(localInputToIso("nonsense")).toBeNull();
  });
});
