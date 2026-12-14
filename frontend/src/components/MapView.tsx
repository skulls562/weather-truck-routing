import L from "leaflet";
import { useEffect, useMemo, useRef } from "react";
import { CircleMarker, MapContainer, Polyline, Popup, TileLayer, Tooltip, useMap } from "react-leaflet";
import { formatEta, formatMiles, formatRate } from "../lib/format";
import { riskStyle } from "../lib/risk";
import type { Checkpoint, PlanResponse, Route } from "../types";
import { HeatCanvas } from "./HeatCanvas";

// Keyless OpenStreetMap tiles, darkened with a CSS filter (see styles.css).
const TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
const US_CENTER: [number, number] = [39.5, -98.35];
const NO_TRAVEL_DASH = "6 9";

export interface HeatLayerData {
  points: [number, number][];
  values: number[];
}

interface Props {
  plan: PlanResponse | null;
  selectedId: string | null;
  heat: HeatLayerData | null;
  pick: { index: number; nonce: number } | null;
  onSelectRoute: (routeId: string) => void;
}

function FitToPlan({ plan }: { plan: PlanResponse | null }) {
  const map = useMap();
  useEffect(() => {
    if (!plan) return;
    const bounds = L.latLngBounds(
      plan.routes.flatMap((r) => r.checkpoints.map((c): [number, number] => [c.lat, c.lon])),
    );
    map.fitBounds(bounds, { padding: [40, 40] });
  }, [plan, map]);
  return null;
}

function CheckpointPopup({ cp }: { cp: Checkpoint }) {
  return (
    <div className="popup">
      <h4>
        Checkpoint {cp.index + 1} · mile {formatMiles(cp.distance_mi)}
      </h4>
      <p className="popup-eta">ETA {formatEta(cp.eta)}</p>
      <p>
        <strong style={{ color: riskStyle(cp.risk.value).color }}>{cp.risk.label}</strong>
        {cp.driver ? ` (driven by ${cp.driver})` : ""}
      </p>
      <ul>
        <li>
          Wind {cp.wind_mph.toFixed(1)} mph · {cp.wind_risk.label}
        </li>
        <li>
          Rain {formatRate(cp.rain_in_hr)} in/h · {cp.rain_risk.label}
        </li>
        <li>
          Snow {formatRate(cp.snow_in_hr)} in/h · {cp.snow_risk.label}
        </li>
      </ul>
      {cp.load_rule && <p className="popup-rule">{cp.load_rule}</p>}
    </div>
  );
}

function RouteLines({
  route,
  selected,
  onSelect,
}: {
  route: Route;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <>
      {route.segments.map((seg) => (
        <Polyline
          key={`${route.id}-${seg.start_mi}`}
          positions={seg.path}
          pathOptions={{
            color: riskStyle(seg.level).color,
            weight: selected ? 6 : 3,
            opacity: selected ? 0.95 : 0.5,
            dashArray: seg.level === 4 ? NO_TRAVEL_DASH : undefined,
            lineCap: "round",
          }}
          eventHandlers={{ click: onSelect }}
        >
          <Tooltip sticky>
            {route.label} · {riskStyle(seg.level).label}
          </Tooltip>
        </Polyline>
      ))}
    </>
  );
}

function Checkpoints({ route, markers }: { route: Route; markers: React.RefObject<Map<number, L.CircleMarker>> }) {
  return (
    <>
      {route.checkpoints.map((cp) => (
        <CircleMarker
          key={`${route.id}-${cp.index}`}
          center={[cp.lat, cp.lon]}
          radius={6}
          pathOptions={{
            color: "#0f1419",
            weight: 2,
            fillColor: riskStyle(cp.risk.value).color,
            fillOpacity: 1,
          }}
          ref={(marker) => {
            if (marker) markers.current.set(cp.index, marker);
            return () => {
              markers.current.delete(cp.index);
            };
          }}
        >
          <Popup>
            <CheckpointPopup cp={cp} />
          </Popup>
        </CircleMarker>
      ))}
    </>
  );
}

function PickHandler({
  pick,
  markers,
}: {
  pick: Props["pick"];
  markers: React.RefObject<Map<number, L.CircleMarker>>;
}) {
  const map = useMap();
  useEffect(() => {
    if (!pick) return;
    const marker = markers.current.get(pick.index);
    if (!marker) return;
    map.panTo(marker.getLatLng());
    marker.openPopup();
  }, [pick, map, markers]);
  return null;
}

export function MapView({ plan, selectedId, heat, pick, onSelectRoute }: Props) {
  const markers = useRef(new Map<number, L.CircleMarker>());
  const selected = useMemo(
    () => plan?.routes.find((r) => r.id === selectedId) ?? null,
    [plan, selectedId],
  );
  const others = plan?.routes.filter((r) => r.id !== selectedId) ?? [];
  return (
    <MapContainer center={US_CENTER} zoom={4} preferCanvas className="map" zoomControl>
      <TileLayer url={TILES} attribution={ATTRIBUTION} maxZoom={19} />
      <FitToPlan plan={plan} />
      {heat && <HeatCanvas points={heat.points} values={heat.values} />}
      {others.map((route) => (
        <RouteLines
          key={route.id}
          route={route}
          selected={false}
          onSelect={() => {
            onSelectRoute(route.id);
          }}
        />
      ))}
      {selected && (
        <>
          <RouteLines
            route={selected}
            selected
            onSelect={() => {
              onSelectRoute(selected.id);
            }}
          />
          <Checkpoints route={selected} markers={markers} />
        </>
      )}
      {plan && (
        <>
          <CircleMarker
            center={[plan.request.origin.lat, plan.request.origin.lon]}
            radius={9}
            pathOptions={{ color: "#fff", weight: 2, fillColor: "#2f81f7", fillOpacity: 1 }}
          >
            <Tooltip permanent direction="top" offset={[0, -8]}>
              Origin
            </Tooltip>
          </CircleMarker>
          <CircleMarker
            center={[plan.request.destination.lat, plan.request.destination.lon]}
            radius={9}
            pathOptions={{ color: "#fff", weight: 2, fillColor: "#e6edf3", fillOpacity: 1 }}
          >
            <Tooltip permanent direction="top" offset={[0, -8]}>
              Destination
            </Tooltip>
          </CircleMarker>
        </>
      )}
      <PickHandler pick={pick} markers={markers} />
    </MapContainer>
  );
}
