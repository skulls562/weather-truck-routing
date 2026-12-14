import { formatEta, formatMiles, formatRate } from "../lib/format";
import { riskStyle } from "../lib/risk";
import type { Checkpoint } from "../types";

interface Props {
  checkpoints: Checkpoint[];
  activeIndex: number | null;
  onPick: (index: number) => void;
}

export function CheckpointTable({ checkpoints, activeIndex, onPick }: Props) {
  return (
    <section className="checkpoints" aria-label="Checkpoints of the selected route">
      <h3>Checkpoints ({checkpoints.length})</h3>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Mile</th>
              <th scope="col">ETA</th>
              <th scope="col">Wind mph</th>
              <th scope="col">Rain in/h</th>
              <th scope="col">Snow in/h</th>
              <th scope="col">Risk</th>
            </tr>
          </thead>
          <tbody>
            {checkpoints.map((cp) => {
              const style = riskStyle(cp.risk.value);
              return (
                <tr
                  key={cp.index}
                  className={cp.index === activeIndex ? "active" : undefined}
                  onClick={() => {
                    onPick(cp.index);
                  }}
                >
                  <td>{formatMiles(cp.distance_mi)}</td>
                  <td>{formatEta(cp.eta)}</td>
                  <td>{cp.wind_mph.toFixed(1)}</td>
                  <td>{formatRate(cp.rain_in_hr)}</td>
                  <td>{formatRate(cp.snow_in_hr)}</td>
                  <td>
                    <span className="pill" style={{ borderColor: style.color, color: style.color }}>
                      {cp.risk.label}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
