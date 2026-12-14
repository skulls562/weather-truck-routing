import { describe, expect, it } from "vitest";
import { formatDuration, formatMiles, formatRate } from "./format";

describe("formatDuration", () => {
  it("shows minutes only under an hour", () => {
    expect(formatDuration(42.4)).toBe("42 min");
  });

  it("pads minutes after hours", () => {
    expect(formatDuration(65)).toBe("1 h 05 min");
    expect(formatDuration(1066.5)).toBe("17 h 47 min");
  });
});

describe("formatters", () => {
  it("formats miles with at most one decimal", () => {
    expect(formatMiles(1004.43)).toMatch(/^1[,.\s]?004\.4 mi$|^1[,.\s]?004,4 mi$/);
  });

  it("formats rates with two decimals", () => {
    expect(formatRate(0.2)).toBe("0.20");
  });
});
