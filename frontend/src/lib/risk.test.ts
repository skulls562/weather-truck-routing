import { describe, expect, it } from "vitest";
import { blendRisk, riskStyle, RISK_STYLES } from "./risk";

describe("riskStyle", () => {
  it("maps each level to its label", () => {
    expect(RISK_STYLES.map((s) => s.label)).toEqual(["Low", "Moderate", "High", "Severe", "No Travel"]);
  });

  it("clamps out-of-range values", () => {
    expect(riskStyle(-3).label).toBe("Low");
    expect(riskStyle(99).label).toBe("No Travel");
  });
});

describe("blendRisk", () => {
  it("returns the exact colour at integer positions", () => {
    expect(blendRisk(0)).toEqual(riskStyle(0).rgb);
    expect(blendRisk(4)).toEqual(riskStyle(4).rgb);
  });

  it("interpolates halfway between two levels", () => {
    const [lo, hi] = [riskStyle(1).rgb, riskStyle(2).rgb];
    const mid = blendRisk(1.5);
    expect(mid[0]).toBe(Math.round((lo[0] + hi[0]) / 2));
    expect(mid[2]).toBe(Math.round((lo[2] + hi[2]) / 2));
  });
});
