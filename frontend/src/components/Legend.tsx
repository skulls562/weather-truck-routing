import { RISK_STYLES } from "../lib/risk";

export function Legend() {
  return (
    <aside className="legend" aria-label="Risk legend">
      <h3>Risk</h3>
      <ul>
        {RISK_STYLES.map((s) => (
          <li key={s.value}>
            <i
              className={s.value === 4 ? "dashed" : undefined}
              style={{ background: s.value === 4 ? "transparent" : s.color, borderColor: s.color }}
              aria-hidden="true"
            />
            {s.label}
          </li>
        ))}
      </ul>
    </aside>
  );
}
