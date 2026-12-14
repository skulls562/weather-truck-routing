import { useEffect, useMemo, useState } from "react";
import { fetchHeatmap } from "../api/client";
import { pathParam } from "../lib/heat";
import type { HeatmapResponse, Route } from "../types";

export type HeatmapState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; data: HeatmapResponse };

/**
 * Loads all 49 forecast frames for the corridor of `route` in one request.
 * Results are kept per corridor, so switching routes back and forth or moving
 * the slider never triggers another download.
 */
export function useHeatmap(route: Route | null, start: string | null): HeatmapState {
  const [loaded, setLoaded] = useState<Record<string, HeatmapResponse>>({});
  const [failed, setFailed] = useState<Record<string, string>>({});

  const path = useMemo(
    () => (route ? pathParam(route.checkpoints.map((c) => [c.lat, c.lon])) : null),
    [route],
  );
  const key = path && start ? `${start}|${path}` : null;
  const known = key !== null && (key in loaded || key in failed);

  useEffect(() => {
    if (!key || !path || !start || known) return;
    const controller = new AbortController();
    fetchHeatmap(path, start, controller.signal)
      .then((data) => {
        setLoaded((prev) => ({ ...prev, [key]: data }));
      })
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        const message = cause instanceof Error ? cause.message : "Heat map unavailable";
        setFailed((prev) => ({ ...prev, [key]: message }));
      });
    return () => {
      controller.abort();
    };
  }, [key, path, start, known]);

  if (!key) return { status: "idle" };
  const data = loaded[key];
  if (data) return { status: "ready", data };
  const message = failed[key];
  if (message !== undefined) return { status: "error", message };
  return { status: "loading" };
}
