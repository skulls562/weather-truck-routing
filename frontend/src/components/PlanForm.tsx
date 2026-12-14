import { useState } from "react";
import type { SyntheticEvent } from "react";
import { localInputToIso, nextFullHour, toLocalInputValue } from "../lib/datetime";
import type { IntervalMiles, Place, PlanInput } from "../types";
import { PlaceInput } from "./PlaceInput";

const INTERVALS: readonly IntervalMiles[] = [10, 25, 50];
const MAX_LOAD_LB = 80_000;

interface Props {
  busy: boolean;
  onSubmit: (input: PlanInput) => void;
}

interface PlaceField {
  text: string;
  place: Place | null;
}

const EMPTY: PlaceField = { text: "", place: null };

export function PlanForm({ busy, onSubmit }: Props) {
  const [origin, setOrigin] = useState<PlaceField>(EMPTY);
  const [destination, setDestination] = useState<PlaceField>(EMPTY);
  const [departure, setDeparture] = useState(() => toLocalInputValue(nextFullHour(new Date())));
  const [load, setLoad] = useState("42000");
  const [interval, setInterval] = useState<IntervalMiles>(25);
  const [problem, setProblem] = useState<string | null>(null);

  const submit = (event: SyntheticEvent<HTMLFormElement, SubmitEvent>) => {
    event.preventDefault();
    const departureIso = localInputToIso(departure);
    const loadLb = Number(load);
    if (!origin.place || !destination.place) {
      setProblem("Pick the origin and destination from the suggestions.");
    } else if (!departureIso) {
      setProblem("Enter a valid departure date and time.");
    } else if (!Number.isInteger(loadLb) || loadLb < 0 || loadLb > MAX_LOAD_LB) {
      setProblem(`Cargo weight must be a whole number between 0 and ${MAX_LOAD_LB.toLocaleString()} lb.`);
    } else {
      setProblem(null);
      onSubmit({
        origin: origin.place,
        destination: destination.place,
        departure: departureIso,
        load_lb: loadLb,
        interval_mi: interval,
      });
    }
  };

  const useExample = () => {
    setOrigin({
      text: "Chicago, Illinois",
      place: { label: "Chicago, Illinois, United States", lat: 41.8756, lon: -87.6244 },
    });
    setDestination({
      text: "Denver, Colorado",
      place: { label: "Denver, Colorado, United States", lat: 39.7392, lon: -104.9849 },
    });
    setLoad("42000");
  };

  return (
    <form className="plan-form" onSubmit={submit} noValidate>
      <PlaceInput
        label="Origin"
        placeholder="City, address or place"
        text={origin.text}
        selected={origin.place}
        onTextChange={(text) => {
          setOrigin({ text, place: null });
        }}
        onSelect={(place) => {
          setOrigin({ text: place.label, place });
        }}
      />
      <PlaceInput
        label="Destination"
        placeholder="City, address or place"
        text={destination.text}
        selected={destination.place}
        onTextChange={(text) => {
          setDestination({ text, place: null });
        }}
        onSelect={(place) => {
          setDestination({ text: place.label, place });
        }}
      />
      <div className="row">
        <div className="field">
          <label htmlFor="departure">Departure (your local time)</label>
          <input
            id="departure"
            type="datetime-local"
            value={departure}
            onChange={(e) => {
              setDeparture(e.target.value);
            }}
          />
        </div>
        <div className="field">
          <label htmlFor="load">Cargo weight (lb)</label>
          <input
            id="load"
            type="number"
            inputMode="numeric"
            min={0}
            max={MAX_LOAD_LB}
            step={500}
            value={load}
            onChange={(e) => {
              setLoad(e.target.value);
            }}
          />
        </div>
      </div>
      <fieldset className="field segmented">
        <legend>Weather checkpoint every</legend>
        <div role="radiogroup" className="segments">
          {INTERVALS.map((miles) => (
            <label key={miles} className={interval === miles ? "on" : undefined}>
              <input
                type="radio"
                name="interval"
                value={miles}
                checked={interval === miles}
                onChange={() => {
                  setInterval(miles);
                }}
              />
              {miles} mi
            </label>
          ))}
        </div>
      </fieldset>
      {problem && (
        <p className="form-problem" role="alert">
          {problem}
        </p>
      )}
      <div className="actions">
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Planning…" : "Find safest route"}
        </button>
        <button type="button" className="ghost" onClick={useExample} disabled={busy}>
          Use example
        </button>
      </div>
    </form>
  );
}
