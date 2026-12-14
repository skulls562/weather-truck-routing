import { useEffect, useState } from "react";
import { searchPlaces } from "../api/client";
import type { Place } from "../types";

const DEBOUNCE_MS = 450;
export const MIN_QUERY_LENGTH = 3;

interface Suggestions {
  places: Place[];
  loading: boolean;
  error: string | null;
}

interface Settled {
  query: string;
  places: Place[];
  error: string | null;
}

const IDLE: Suggestions = { places: [], loading: false, error: null };

/** Debounced geocoding suggestions; a new keystroke cancels the previous request. */
export function usePlaceSuggestions(query: string, active: boolean): Suggestions {
  const [settled, setSettled] = useState<Settled | null>(null);
  const text = query.trim();
  const enabled = active && text.length >= MIN_QUERY_LENGTH;

  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      searchPlaces(text, controller.signal)
        .then((places) => {
          setSettled({ query: text, places, error: null });
        })
        .catch((cause: unknown) => {
          if (controller.signal.aborted) return;
          const message = cause instanceof Error ? cause.message : "Search failed";
          setSettled({ query: text, places: [], error: message });
        });
    }, DEBOUNCE_MS);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [text, enabled]);

  if (!enabled) return IDLE;
  if (settled?.query === text) {
    return { places: settled.places, loading: false, error: settled.error };
  }
  return { places: [], loading: true, error: null };
}
