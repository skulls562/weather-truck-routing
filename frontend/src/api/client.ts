import type { HeatmapResponse, PlanInput, PlanResponse, Place } from "../types";

const BASE = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, "") ?? "";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly service?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

interface ErrorBody {
  error?: { message?: string; service?: string; fields?: Record<string, string> };
}

function describeError(body: ErrorBody, status: number): string {
  const error = body.error;
  if (error?.fields) {
    return Object.entries(error.fields)
      .map(([field, message]) => `${field}: ${message}`)
      .join(" · ");
  }
  return error?.message ?? `The server answered with an error (HTTP ${status}).`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, init);
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError("Could not reach the server. Check your connection and try again.", 0);
  }
  const body = (await response.json().catch(() => ({}))) as T & ErrorBody;
  if (!response.ok) {
    throw new ApiError(describeError(body, response.status), response.status, body.error?.service);
  }
  return body;
}

export function searchPlaces(query: string, signal: AbortSignal): Promise<Place[]> {
  return request<{ results: Place[] }>(`/api/geocode?q=${encodeURIComponent(query)}`, {
    signal,
  }).then((r) => r.results);
}

export function planTrip(input: PlanInput, signal?: AbortSignal): Promise<PlanResponse> {
  return request<PlanResponse>("/api/plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
    signal,
  });
}

export function fetchHeatmap(
  path: string,
  start: string,
  signal?: AbortSignal,
): Promise<HeatmapResponse> {
  const query = new URLSearchParams({ path, start });
  return request<HeatmapResponse>(`/api/heatmap?${query.toString()}`, { signal });
}
