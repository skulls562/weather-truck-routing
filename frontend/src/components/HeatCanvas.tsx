import L from "leaflet";
import { useEffect, useRef } from "react";
import { useMap } from "react-leaflet";
import { renderField } from "../lib/heat";
import type { ScreenPoint } from "../lib/heat";

const CELL_PX = 10;
const SIGMA_MILES = 16;
const MILES_PER_DEGREE_LAT = 69;
const PANE = "heat";
const PANE_Z_INDEX = "250"; // above tiles (200), below routes (400)

interface Props {
  points: readonly [number, number][];
  values: readonly number[];
}

/**
 * Canvas heat layer. Only the intensity values change when the forecast hour
 * changes, so a slider move is one interpolation pass over ~10k cells.
 */
export function HeatCanvas({ points, values }: Props) {
  const map = useMap();
  const repaintRef = useRef<(() => void) | null>(null);
  const dataRef = useRef({ points, values });
  const frameRef = useRef(0);

  useEffect(() => {
    const pane = map.getPane(PANE) ?? map.createPane(PANE);
    pane.style.zIndex = PANE_Z_INDEX;
    pane.style.pointerEvents = "none";
    const canvas = L.DomUtil.create("canvas", "heat-canvas", pane);

    const paint = () => {
      frameRef.current = 0;
      const size = map.getSize();
      const cols = Math.ceil(size.x / CELL_PX);
      const rows = Math.ceil(size.y / CELL_PX);
      canvas.width = cols;
      canvas.height = rows;
      canvas.style.width = `${cols * CELL_PX}px`;
      canvas.style.height = `${rows * CELL_PX}px`;
      L.DomUtil.setPosition(canvas, map.containerPointToLayerPoint([0, 0]));
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      const { points: pts, values: vals } = dataRef.current;
      const screen: ScreenPoint[] = pts.map(([lat, lon]) => {
        const p = map.latLngToContainerPoint([lat, lon]);
        return { x: p.x, y: p.y };
      });
      const center = map.getCenter();
      const north = map.latLngToContainerPoint([center.lat + 0.1, center.lng]);
      const here = map.latLngToContainerPoint(center);
      const pxPerMile = Math.abs(here.y - north.y) / (0.1 * MILES_PER_DEGREE_LAT);
      const pixels = renderField(screen, vals, { cols, rows, cell: CELL_PX }, SIGMA_MILES * pxPerMile);
      ctx.putImageData(new ImageData(pixels, cols, rows), 0, 0);
    };
    const schedule = () => {
      frameRef.current ||= requestAnimationFrame(paint);
    };
    const hide = () => {
      canvas.style.visibility = "hidden";
    };
    const show = () => {
      canvas.style.visibility = "visible";
      schedule();
    };

    map.on("move resize", schedule);
    map.on("zoomstart", hide);
    map.on("zoomend", show);
    repaintRef.current = schedule;
    schedule();
    return () => {
      map.off("move resize", schedule);
      map.off("zoomstart", hide);
      map.off("zoomend", show);
      cancelAnimationFrame(frameRef.current);
      frameRef.current = 0;
      canvas.remove();
      repaintRef.current = null;
    };
  }, [map]);

  useEffect(() => {
    dataRef.current = { points, values };
    repaintRef.current?.();
  }, [points, values]);

  return null;
}
