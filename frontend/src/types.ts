export type RiskValue = 0 | 1 | 2 | 3 | 4;

export interface Risk {
  value: RiskValue;
  label: string;
}

export interface Place {
  label: string;
  lat: number;
  lon: number;
}

export interface Checkpoint {
  index: number;
  distance_mi: number;
  lat: number;
  lon: number;
  eta: string;
  wind_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  risk: Risk;
  wind_risk: Risk;
  rain_risk: Risk;
  snow_risk: Risk;
  driver: "wind" | "rain" | "snow" | null;
  load_rule: string | null;
}

export interface Segment {
  level: RiskValue;
  start_mi: number;
  end_mi: number;
  path: [number, number][];
}

export interface RouteSummary {
  miles_by_level: Record<string, number>;
  avg_risk: number;
  max_risk: Risk;
}

export interface Route {
  id: string;
  label: string;
  source: "osrm" | "via_variant";
  distance_mi: number;
  duration_min: number;
  arrival: string;
  viable: boolean;
  summary: RouteSummary;
  notes: string[];
  checkpoints: Checkpoint[];
  segments: Segment[];
}

export interface Recommendation {
  route_id: string | null;
  decided_by: string;
  reasons: string[];
  ranking: { route_id: string; rank: number; viable: boolean }[];
}

export interface PlanResponse {
  request: {
    origin: Place;
    destination: Place;
    departure: string;
    load_lb: number;
    interval_mi: number;
  };
  routes: Route[];
  recommendation: Recommendation;
  warnings: string[];
}

export interface PlanInput {
  origin: Place;
  destination: Place;
  departure: string;
  load_lb: number;
  interval_mi: IntervalMiles;
}

export type IntervalMiles = 10 | 25 | 50;

export interface HeatmapResponse {
  start: string;
  hours: number;
  points: [number, number][];
  frames: number[][];
}
