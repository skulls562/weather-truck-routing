import { describe, expect, it } from "vitest";
import { clampHour, pathParam, renderField } from "./heat";

describe("clampHour", () => {
  it("keeps the slider inside 0-48", () => {
    expect(clampHour(-4)).toBe(0);
    expect(clampHour(12.4)).toBe(12);
    expect(clampHour(70)).toBe(48);
    expect(clampHour(Number.NaN)).toBe(0);
  });
});

describe("pathParam", () => {
  const line: [number, number][] = Array.from({ length: 200 }, (_, i) => [40 + i / 100, -100 + i / 10]);

  it("serialises small paths as they are", () => {
    expect(pathParam([[1, 2], [3, 4]])).toBe("1,2;3,4");
  });

  it("thins long paths to the limit and keeps both ends", () => {
    const parts = pathParam(line, 60).split(";");
    expect(parts).toHaveLength(60);
    expect(parts[0]).toBe("40,-100");
    expect(parts[59]).toBe(`${line[199]?.[0]},${line[199]?.[1]}`);
  });
});

describe("renderField", () => {
  const grid = { cols: 20, rows: 10, cell: 10 };
  const centre = { x: 100, y: 50 };

  it("leaves cells far from every sample transparent", () => {
    const out = renderField([centre], [0.5], grid, 10);
    expect(out[3]).toBe(0); // top-left cell
  });

  it("paints near a sample with an opaque colour", () => {
    const out = renderField([centre], [0.5], grid, 10);
    const o = (5 * grid.cols + 10) * 4; // cell next to the sample
    expect(out[o + 3]).toBeGreaterThan(150);
  });

  it("colours high intensity differently from low intensity", () => {
    const low = renderField([centre], [0.05], grid, 10);
    const high = renderField([centre], [0.95], grid, 10);
    const o = (5 * grid.cols + 10) * 4;
    expect([low[o], low[o + 1], low[o + 2]]).not.toEqual([high[o], high[o + 1], high[o + 2]]);
  });

  it("blends two samples between their values", () => {
    const out = renderField([{ x: 40, y: 50 }, { x: 160, y: 50 }], [0, 1], grid, 40);
    const left = (5 * grid.cols + 4) * 4;
    const right = (5 * grid.cols + 15) * 4;
    expect(out[left + 2]).not.toBe(out[right + 2]);
  });
});
