import { blendRisk } from "./risk";

export const FORECAST_HOURS = 48;
export const MAX_PATH_POINTS = 60;

export function clampHour(hour: number): number {
  if (!Number.isFinite(hour)) return 0;
  return Math.min(FORECAST_HOURS, Math.max(0, Math.round(hour)));
}

/** `lat,lon;lat,lon` query value, evenly thinned to at most `max` points (ends kept). */
export function pathParam(points: readonly [number, number][], max = MAX_PATH_POINTS): string {
  if (points.length <= max) return points.map(([la, lo]) => `${la},${lo}`).join(";");
  const picked: [number, number][] = [];
  for (let i = 0; i < max; i++) {
    const p = points[Math.round((i * (points.length - 1)) / (max - 1))];
    if (p) picked.push(p);
  }
  return picked.map(([la, lo]) => `${la},${lo}`).join(";");
}

export interface ScreenPoint {
  x: number;
  y: number;
}

export interface Grid {
  cols: number;
  rows: number;
  cell: number;
}

const COVERAGE_FULL = 0.55;
const COVERAGE_MIN = 0.02;
const MAX_ALPHA = 200;
const KERNEL_CUTOFF_SIGMAS = 3;

/**
 * Kernel-weighted interpolation of point intensities onto a pixel grid.
 * Returns RGBA bytes; cells far from every sample stay transparent, so the
 * heat map shows only the corridor around the route.
 */
export function renderField(
  points: readonly ScreenPoint[],
  values: readonly number[],
  grid: Grid,
  sigmaPx: number,
): Uint8ClampedArray<ArrayBuffer> {
  const out = new Uint8ClampedArray(grid.cols * grid.rows * 4);
  const twoSigma2 = 2 * sigmaPx * sigmaPx;
  const cutoff2 = (KERNEL_CUTOFF_SIGMAS * sigmaPx) ** 2;
  for (let row = 0; row < grid.rows; row++) {
    const cy = (row + 0.5) * grid.cell;
    for (let col = 0; col < grid.cols; col++) {
      const cx = (col + 0.5) * grid.cell;
      let weightSum = 0;
      let valueSum = 0;
      for (let i = 0; i < points.length; i++) {
        const p = points[i];
        const v = values[i];
        if (!p || v === undefined) continue;
        const d2 = (p.x - cx) ** 2 + (p.y - cy) ** 2;
        if (d2 > cutoff2) continue;
        const w = Math.exp(-d2 / twoSigma2);
        weightSum += w;
        valueSum += w * v;
      }
      if (weightSum < COVERAGE_MIN) continue;
      const [r, g, b] = blendRisk((valueSum / weightSum) * 4);
      const o = (row * grid.cols + col) * 4;
      out[o] = r;
      out[o + 1] = g;
      out[o + 2] = b;
      out[o + 3] = Math.round(MAX_ALPHA * Math.min(1, weightSum / COVERAGE_FULL));
    }
  }
  return out;
}
