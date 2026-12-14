import { useCallback, useMemo, useState } from "react";
import { planTrip } from "./api/client";
import { CheckpointTable } from "./components/CheckpointTable";
import { HeatmapControl } from "./components/HeatmapControl";
import { Legend } from "./components/Legend";
import { MapView } from "./components/MapView";
import type { HeatLayerData } from "./components/MapView";
import { PlanForm } from "./components/PlanForm";
import { ResultsPanel } from "./components/ResultsPanel";
import { useHeatmap } from "./hooks/useHeatmap";
import { clampHour } from "./lib/heat";
import type { PlanInput, PlanResponse } from "./types";

export function App() {
  const [plan, setPlan] = useState<PlanResponse | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hour, setHour] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [heatVisible, setHeatVisible] = useState(true);
  const [pick, setPick] = useState<{ index: number; nonce: number } | null>(null);

  const selected = useMemo(
    () => plan?.routes.find((r) => r.id === selectedId) ?? null,
    [plan, selectedId],
  );
  const heatState = useHeatmap(selected, plan?.request.departure ?? null);

  const heatLayer: HeatLayerData | null = useMemo(() => {
    if (heatState.status !== "ready" || !heatVisible) return null;
    const frame = heatState.data.frames[clampHour(hour)];
    return frame ? { points: heatState.data.points, values: frame } : null;
  }, [heatState, heatVisible, hour]);

  const submit = useCallback((input: PlanInput) => {
    setBusy(true);
    setError(null);
    setPlaying(false);
    planTrip(input)
      .then((result) => {
        setPlan(result);
        setSelectedId(result.recommendation.route_id ?? result.routes[0]?.id ?? null);
        setHour(0);
        setPick(null);
      })
      .catch((cause: unknown) => {
        setError(cause instanceof Error ? cause.message : "Something went wrong.");
      })
      .finally(() => {
        setBusy(false);
      });
  }, []);

  return (
    <div className="app">
      <aside className="sidebar">
        <header className="brand">
          <h1>Weather-aware truck routing</h1>
          <p>Compare three routes by the weather your truck will actually meet, hour by hour.</p>
        </header>
        <PlanForm busy={busy} onSubmit={submit} />
        {error && (
          <div className="banner error" role="alert">
            <strong>Could not plan the trip.</strong> {error}
          </div>
        )}
        {busy && (
          <div className="banner info" role="status">
            Routing and checking the forecast at every checkpoint… this takes a few seconds.
          </div>
        )}
        {plan && selectedId && (
          <>
            <ResultsPanel plan={plan} selectedId={selectedId} onSelect={setSelectedId} />
            {selected && (
              <CheckpointTable
                checkpoints={selected.checkpoints}
                activeIndex={pick?.index ?? null}
                onPick={(index) => {
                  setPick({ index, nonce: Date.now() });
                }}
              />
            )}
          </>
        )}
      </aside>
      <main className="map-area">
        <MapView
          plan={plan}
          selectedId={selectedId}
          heat={heatLayer}
          pick={pick}
          onSelectRoute={setSelectedId}
        />
        <Legend />
        <HeatmapControl
          state={heatState}
          start={plan?.request.departure ?? null}
          hour={hour}
          playing={playing}
          visible={heatVisible}
          onHour={setHour}
          onPlaying={setPlaying}
          onVisible={setHeatVisible}
        />
      </main>
    </div>
  );
}
