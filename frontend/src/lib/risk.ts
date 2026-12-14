import type { RiskValue } from "../types";

export interface RiskStyle {
  value: RiskValue;
  label: string;
  color: string;
  rgb: [number, number, number];
}

/** Colour-blind-safe sequence; the label is always shown next to the colour. */
export const RISK_STYLES: readonly RiskStyle[] = [
  { value: 0, label: "Low", color: "#4ec9b0", rgb: [78, 201, 176] },
  { value: 1, label: "Moderate", color: "#f2d04a", rgb: [242, 208, 74] },
  { value: 2, label: "High", color: "#f28c28", rgb: [242, 140, 40] },
  { value: 3, label: "Severe", color: "#e5484d", rgb: [229, 72, 77] },
  { value: 4, label: "No Travel", color: "#b574f7", rgb: [181, 116, 247] },
];

const FALLBACK = RISK_STYLES[0] as RiskStyle;

export function riskStyle(level: number): RiskStyle {
  return RISK_STYLES[Math.min(4, Math.max(0, Math.round(level)))] ?? FALLBACK;
}

/** Colour for a continuous 0-4 risk position, blending the neighbouring levels. */
export function blendRisk(position: number): [number, number, number] {
  const clamped = Math.min(4, Math.max(0, position));
  const lower = Math.floor(clamped);
  const t = clamped - lower;
  const a = riskStyle(lower).rgb;
  const b = riskStyle(Math.min(4, lower + 1)).rgb;
  return [
    Math.round(a[0] + (b[0] - a[0]) * t),
    Math.round(a[1] + (b[1] - a[1]) * t),
    Math.round(a[2] + (b[2] - a[2]) * t),
  ];
}
