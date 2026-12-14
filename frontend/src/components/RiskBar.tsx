import { RISK_STYLES } from "../lib/risk";
import { formatMiles } from "../lib/format";

interface Props {
  milesByLevel: Record<string, number>;
  total: number;
}

/** Stacked bar of miles per risk level, with text for every non-empty level. */
export function RiskBar({ milesByLevel, total }: Props) {
  return (
    <div className="riskbar-wrap">
      <div className="riskbar" role="img" aria-label="Miles by risk level">
        {RISK_STYLES.map((style) => {
          const miles = milesByLevel[style.label] ?? 0;
          return miles > 0 ? (
            <span
              key={style.value}
              style={{ width: `${(miles / total) * 100}%`, background: style.color }}
              title={`${style.label}: ${formatMiles(miles)}`}
            />
          ) : null;
        })}
      </div>
      <ul className="riskbar-legend">
        {RISK_STYLES.map((style) => {
          const miles = milesByLevel[style.label] ?? 0;
          return miles > 0 ? (
            <li key={style.value}>
              <i style={{ background: style.color }} aria-hidden="true" />
              {style.label} {formatMiles(miles)}
            </li>
          ) : null;
        })}
      </ul>
    </div>
  );
}
