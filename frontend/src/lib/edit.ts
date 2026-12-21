import type { CompositionJson, EventJson, LyricJson, NoteJson } from "../api/types";
import { clone, newNote, newRest } from "./music";

/** Todas las operaciones devuelven una composición NUEVA (la original no se muta): sirve para deshacer/rehacer. */
type Edit = (c: CompositionJson) => void;
function apply(c: CompositionJson, f: Edit): CompositionJson {
  const n = clone(c);
  f(n);
  return n;
}
const events = (c: CompositionJson, mi: number): EventJson[] => {
  const m = c.parts[0].measures[mi];
  if (!m.voices["1"]) m.voices["1"] = [];
  return m.voices["1"];
};

export const setEvent = (c: CompositionJson, mi: number, ei: number, patch: (e: EventJson) => EventJson): CompositionJson =>
  apply(c, (n) => {
    const evs = events(n, mi);
    evs[ei] = patch(evs[ei]);
  });

export const deleteEvent = (c: CompositionJson, mi: number, ei: number): CompositionJson =>
  apply(c, (n) => {
    events(n, mi).splice(ei, 1);
  });

export const insertAfter = (c: CompositionJson, mi: number, ei: number, kind: "note" | "rest"): CompositionJson =>
  apply(c, (n) => {
    const evs = events(n, mi);
    const like = evs[ei];
    evs.splice(ei + 1, 0, kind === "note" ? newNote(like) : newRest(like));
  });

export const insertAtStart = (c: CompositionJson, mi: number, kind: "note" | "rest"): CompositionJson =>
  apply(c, (n) => {
    events(n, mi).unshift(kind === "note" ? newNote() : newRest());
  });

/** Nota ↔ silencio conservando la duración. */
export const toggleRest = (c: CompositionJson, mi: number, ei: number): CompositionJson =>
  setEvent(c, mi, ei, (e) => {
    if (e.type === "rest") {
      const note = newNote(e) as NoteJson;
      return { ...note, duration: e.duration };
    }
    return { type: "rest", duration: e.duration, measure_rest: false };
  });

export const withLyric = (n: NoteJson, patch: Partial<LyricJson> | null): NoteJson => {
  if (patch === null) return { ...n, lyric: null };
  const base: LyricJson = n.lyric ?? { text: "", syllabic: "single", verse: 1, extend: false };
  const merged = { ...base, ...patch };
  return { ...n, lyric: merged.text === "" && !merged.extend ? null : merged };
};
