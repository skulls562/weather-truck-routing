import type { Dispatch, SetStateAction } from "react";
import { useEffect } from "react";
import { FORECAST_HOURS } from "../lib/heat";
import { formatHourOffset } from "../lib/format";
import type { HeatmapState } from "../hooks/useHeatmap";

const PLAY_INTERVAL_MS = 650;
const TICKS = [0, 12, 24, 36, 48];

interface Props {
  state: HeatmapState;
  start: string | null;
  hour: number;
  playing: boolean;
  visible: boolean;
  onHour: Dispatch<SetStateAction<number>>;
  onPlaying: (playing: boolean) => void;
  onVisible: (visible: boolean) => void;
}

export function HeatmapControl({
  state,
  start,
  hour,
  playing,
  visible,
  onHour,
  onPlaying,
  onVisible,
}: Props) {
  const ready = state.status === "ready";

  useEffect(() => {
    if (!playing || !ready) return;
    const timer = window.setInterval(() => {
      onHour((h) => (h >= FORECAST_HOURS ? 0 : h + 1));
    }, PLAY_INTERVAL_MS);
    return () => {
      window.clearInterval(timer);
    };
  }, [playing, ready, onHour]);

  return (
    <section className="heat-control" aria-label="Weather heat map">
      <div className="heat-head">
        <h3>Weather heat map</h3>
        <label className="toggle">
          <input
            type="checkbox"
            checked={visible}
            onChange={(e) => {
              onVisible(e.target.checked);
            }}
          />
          Show
        </label>
      </div>
      {state.status === "idle" && <p className="muted">Plan a trip to see the weather corridor.</p>}
      {state.status === "loading" && <p className="muted" role="status">Loading 48 h of forecast…</p>}
      {state.status === "error" && (
        <p className="error-inline" role="alert">
          {state.message}
        </p>
      )}
      {ready && start && (
        <>
          <div className="slider-row">
            <button
              type="button"
              className="ghost icon"
              aria-label={playing ? "Pause animation" : "Play animation"}
              onClick={() => {
                onPlaying(!playing);
              }}
            >
              {playing ? "❚❚" : "▶"}
            </button>
            <input
              type="range"
              min={0}
              max={FORECAST_HOURS}
              step={1}
              value={hour}
              aria-label="Forecast hour after departure"
              aria-valuetext={`${hour} hours after departure, ${formatHourOffset(start, hour)}`}
              onChange={(e) => {
                onPlaying(false);
                onHour(Number(e.target.value));
              }}
            />
          </div>
          <div className="ticks" aria-hidden="true">
            {TICKS.map((t) => (
              <span key={t}>+{t}h</span>
            ))}
          </div>
          <p className="heat-time">
            <strong>+{hour} h</strong> · {formatHourOffset(start, hour)}
            <span className="muted"> · forecast intensity of wind, rain and snow</span>
          </p>
        </>
      )}
    </section>
  );
}
