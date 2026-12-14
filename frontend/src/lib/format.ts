const ETA_FORMAT = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

const HOUR_FORMAT = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
  hour: "2-digit",
  minute: "2-digit",
});

export function formatDuration(totalMinutes: number): string {
  const minutes = Math.round(totalMinutes);
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (h === 0) return `${m} min`;
  return `${h} h ${String(m).padStart(2, "0")} min`;
}

export function formatMiles(miles: number): string {
  return `${miles.toLocaleString(undefined, { maximumFractionDigits: 1 })} mi`;
}

export function formatEta(iso: string): string {
  return ETA_FORMAT.format(new Date(iso));
}

export function formatHourOffset(startIso: string, hour: number): string {
  return HOUR_FORMAT.format(new Date(Date.parse(startIso) + hour * 3_600_000));
}

export function formatRate(value: number): string {
  return value.toFixed(2);
}
