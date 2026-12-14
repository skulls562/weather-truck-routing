import { useId, useState } from "react";
import type { KeyboardEvent } from "react";
import { MIN_QUERY_LENGTH, usePlaceSuggestions } from "../hooks/usePlaceSuggestions";
import type { Place } from "../types";

interface Props {
  label: string;
  placeholder: string;
  text: string;
  selected: Place | null;
  onTextChange: (text: string) => void;
  onSelect: (place: Place) => void;
}

export function PlaceInput({ label, placeholder, text, selected, onTextChange, onSelect }: Props) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [highlight, setHighlight] = useState(0);
  const { places, loading, error } = usePlaceSuggestions(text, open && !selected);
  const showList = open && !selected && text.trim().length >= MIN_QUERY_LENGTH;

  const choose = (place: Place) => {
    onSelect(place);
    setOpen(false);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (!showList) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setHighlight((h) => Math.min(h + 1, places.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setHighlight((h) => Math.max(h - 1, 0));
    } else if (event.key === "Enter" && places[highlight]) {
      event.preventDefault();
      choose(places[highlight]);
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  };

  return (
    <div className="field place-field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="text"
        role="combobox"
        aria-expanded={showList}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        autoComplete="off"
        placeholder={placeholder}
        value={text}
        data-confirmed={selected ? "true" : "false"}
        onChange={(e) => {
          onTextChange(e.target.value);
          setHighlight(0);
          setOpen(true);
        }}
        onFocus={() => {
          setOpen(true);
        }}
        onBlur={() => {
          window.setTimeout(() => {
            setOpen(false);
          }, 120);
        }}
        onKeyDown={onKeyDown}
      />
      {selected && (
        <span className="field-hint ok">
          Location confirmed ({selected.lat.toFixed(3)}, {selected.lon.toFixed(3)})
        </span>
      )}
      {showList && (
        <ul id={`${id}-list`} className="suggestions" role="listbox">
          {loading && <li className="suggestion-note">Searching…</li>}
          {error && <li className="suggestion-note error">{error}</li>}
          {!loading && !error && places.length === 0 && (
            <li className="suggestion-note">No matches. Try adding the state.</li>
          )}
          {places.map((place, i) => (
            <li
              key={`${place.lat},${place.lon}`}
              role="option"
              aria-selected={i === highlight}
              className={i === highlight ? "active" : undefined}
              onMouseDown={(e) => {
                e.preventDefault();
                choose(place);
              }}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
