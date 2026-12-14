import { formatDuration, formatEta, formatMiles } from "../lib/format";
import { riskStyle } from "../lib/risk";
import type { PlanResponse, Route } from "../types";
import { RiskBar } from "./RiskBar";

interface Props {
  plan: PlanResponse;
  selectedId: string;
  onSelect: (routeId: string) => void;
}

function RouteCard({
  route,
  recommended,
  selected,
  rank,
  onSelect,
}: {
  route: Route;
  recommended: boolean;
  selected: boolean;
  rank: number;
  onSelect: () => void;
}) {
  const worst = riskStyle(route.summary.max_risk.value);
  return (
    <li>
      <button
        type="button"
        className={`route-card${selected ? " selected" : ""}${route.viable ? "" : " blocked"}`}
        aria-pressed={selected}
        onClick={onSelect}
      >
        <div className="route-head">
          <strong>{route.label}</strong>
          <span className="rank">#{rank}</span>
          {recommended && <span className="badge good">Recommended</span>}
          {!route.viable && <span className="badge bad">Not travelable</span>}
        </div>
        <dl className="route-stats">
          <div>
            <dt>Distance</dt>
            <dd>{formatMiles(route.distance_mi)}</dd>
          </div>
          <div>
            <dt>Drive time</dt>
            <dd>{formatDuration(route.duration_min)}</dd>
          </div>
          <div>
            <dt>Arrival</dt>
            <dd>{formatEta(route.arrival)}</dd>
          </div>
          <div>
            <dt>Worst point</dt>
            <dd style={{ color: worst.color }}>{worst.label}</dd>
          </div>
        </dl>
        <RiskBar milesByLevel={route.summary.miles_by_level} total={route.distance_mi} />
        <p className="avg">Average risk {route.summary.avg_risk.toFixed(2)} / 4</p>
        {route.notes.map((note) => (
          <p key={note} className="note">
            {note}
          </p>
        ))}
      </button>
    </li>
  );
}

export function ResultsPanel({ plan, selectedId, onSelect }: Props) {
  const rec = plan.recommendation;
  const rankOf = new Map(rec.ranking.map((r) => [r.route_id, r.rank]));
  const ordered = [...plan.routes].sort((a, b) => (rankOf.get(a.id) ?? 9) - (rankOf.get(b.id) ?? 9));
  const winner = plan.routes.find((r) => r.id === rec.route_id);
  return (
    <section className="results" aria-label="Route results">
      <div className={`verdict ${winner ? "ok" : "none"}`} role="status">
        <h2>{winner ? `Take ${winner.label}` : "No safe route available"}</h2>
        <ul>
          {rec.reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      </div>
      {plan.warnings.map((warning) => (
        <p key={warning} className="warning">
          {warning}
        </p>
      ))}
      <ul className="route-list">
        {ordered.map((route) => (
          <RouteCard
            key={route.id}
            route={route}
            recommended={route.id === rec.route_id}
            selected={route.id === selectedId}
            rank={rankOf.get(route.id) ?? 0}
            onSelect={() => {
              onSelect(route.id);
            }}
          />
        ))}
      </ul>
    </section>
  );
}
