import type { CompositionJson, DurationJson, EventJson, MeasureJson, PitchJson, Step, TimeSignatureJson } from "../api/types";

// ---------- fracciones exactas (enteros pequeños; sin decimales) ----------
export type Frac = readonly [number, number];
const gcd = (a: number, b: number): number => (b === 0 ? Math.abs(a) : gcd(b, a % b));
export const frac = (n: number, d = 1): Frac => {
  const g = gcd(n, d) || 1;
  return d < 0 ? [-n / g, -d / g] : [n / g, d / g];
};
export const fadd = (a: Frac, b: Frac): Frac => frac(a[0] * b[1] + b[0] * a[1], a[1] * b[1]);
export const fsub = (a: Frac, b: Frac): Frac => frac(a[0] * b[1] - b[0] * a[1], a[1] * b[1]);
export const fmul = (a: Frac, b: Frac): Frac => frac(a[0] * b[0], a[1] * b[1]);
export const fcmp = (a: Frac, b: Frac): number => a[0] * b[1] - b[0] * a[1];
export const fstr = (a: Frac): string => `${a[0]}/${a[1]}`;
export const fparse = (s: string): Frac => {
  const [n, d] = s.split("/");
  return frac(Number(n), d === undefined ? 1 : Number(d));
};

// ---------- notas ----------
export const STEPS: Step[] = ["C", "D", "E", "F", "G", "A", "B"];
export const STEP_NAME: Record<Step, string> = { C: "Do", D: "Re", E: "Mi", F: "Fa", G: "Sol", A: "La", B: "Si" };
export const ALTER_SYMBOL: Record<number, string> = { [-2]: "𝄫", [-1]: "♭", 0: "", 1: "♯", 2: "𝄪" };

export const pitchLabel = (p: PitchJson): string => `${STEP_NAME[p.step]}${ALTER_SYMBOL[p.alter] ?? ""}${p.octave}`;

/** «Do4», «Sib3», «Fa#5» → PitchJson (null si no es válido). */
export function parsePitch(text: string): PitchJson | null {
  const m = /^\s*(do|re|mi|fa|sol|la|si)\s*(##|bb|#|b|♯|♭)?\s*(-?\d)\s*$/i.exec(text);
  if (!m) return null;
  const names: Record<string, Step> = { do: "C", re: "D", mi: "E", fa: "F", sol: "G", la: "A", si: "B" };
  const accs: Record<string, number> = { "##": 2, "#": 1, "♯": 1, b: -1, "♭": -1, bb: -2 };
  const octave = Number(m[3]);
  if (octave < -1 || octave > 9) return null;
  return { step: names[m[1].toLowerCase()], alter: m[2] ? accs[m[2].toLowerCase()] : 0, octave };
}

// ---------- duraciones ----------
export const BASES: { base: string; name: string }[] = [
  { base: "2", name: "Cuadrada" },
  { base: "1", name: "Redonda" },
  { base: "1/2", name: "Blanca" },
  { base: "1/4", name: "Negra" },
  { base: "1/8", name: "Corchea" },
  { base: "1/16", name: "Semicorchea" },
  { base: "1/32", name: "Fusa" },
  { base: "1/64", name: "Semifusa" },
  { base: "1/128", name: "Garrapatea" },
];
export const baseName = (base: string): string => BASES.find((b) => b.base === base)?.name ?? base;

export function durationValue(d: DurationJson): Frac {
  let v = fparse(d.base);
  let dotted = frac(1);
  let add = frac(1);
  for (let i = 0; i < d.dots; i++) {
    add = fmul(add, frac(1, 2));
    dotted = fadd(dotted, add);
  }
  v = fmul(v, dotted);
  if (d.tuplet) v = fmul(v, frac(d.tuplet.normal, d.tuplet.actual));
  return v;
}
export const eventLength = (e: EventJson): Frac => durationValue(e.duration);

export function durationLabel(d: DurationJson): string {
  const dots = ".".repeat(d.dots);
  const t = d.tuplet ? ` (${d.tuplet.actual}:${d.tuplet.normal})` : "";
  return `${baseName(d.base)}${dots}${t}`;
}

// ---------- compases ----------
export interface MeterInfo { numerator: number; denominator: number; compound: boolean; beatLen: Frac; beats: number }

export function meterInfo(ts: TimeSignatureJson): MeterInfo {
  const compound = !ts.groups && ts.denominator >= 8 && ts.numerator % 3 === 0 && ts.numerator >= 6;
  const beatLen = compound ? frac(3, ts.denominator) : frac(1, ts.denominator);
  const beats = compound ? ts.numerator / 3 : ts.numerator;
  return { numerator: ts.numerator, denominator: ts.denominator, compound, beatLen, beats };
}

/** Compás vigente en cada índice de la parte (hereda el anterior). */
export function timeSignatureAt(comp: CompositionJson, mi: number): TimeSignatureJson {
  const ms = comp.parts[0]?.measures ?? [];
  for (let i = mi; i >= 0; i--) {
    const ts = ms[i]?.time_signature;
    if (ts) return ts;
  }
  return { numerator: 4, denominator: 4 };
}

export function measureCapacity(comp: CompositionJson, mi: number): Frac {
  const m = comp.parts[0].measures[mi];
  if (m.actual_length) return fparse(m.actual_length);
  const ts = timeSignatureAt(comp, mi);
  return frac(ts.numerator, ts.denominator);
}

export function voiceLength(m: MeasureJson, voice = "1"): Frac {
  return (m.voices[voice] ?? []).reduce((acc, e) => fadd(acc, eventLength(e)), frac(0));
}

export const measureTitle = (m: MeasureJson): string => (m.number === 0 ? "Anacrusa" : `Compás ${m.number}`);

// ---------- pulsos para el metrónomo ----------
export interface Click { t: number; accent: boolean }

/** Instantes (en segundos de partitura) de cada pulso, calculados desde el compás y los inicios de compás. */
export function metronomeClicks(comp: CompositionJson, starts: Record<string, number>, totalSeconds: number): Click[] {
  const ms = comp.parts[0]?.measures ?? [];
  const clicks: Click[] = [];
  ms.forEach((m, i) => {
    const start = starts[String(m.number)];
    if (start === undefined) return;
    const next = ms[i + 1] ? starts[String(ms[i + 1].number)] : totalSeconds;
    if (next === undefined) return;
    const cap = frac(timeSignatureAt(comp, i).numerator, timeSignatureAt(comp, i).denominator);
    const actual = m.actual_length ? fparse(m.actual_length) : cap;
    const info = meterInfo(timeSignatureAt(comp, i));
    const secPerWhole = (next - start) / (actual[0] / actual[1]);
    const shift = fsub(cap, actual); // la anacrusa ocupa el final del compás métrico
    for (let k = 0; k < info.beats; k++) {
      const pos = fsub(fmul(info.beatLen, frac(k)), shift);
      if (fcmp(pos, frac(0)) < 0 || fcmp(pos, actual) >= 0) continue;
      clicks.push({ t: start + (pos[0] / pos[1]) * secPerWhole, accent: k === 0 });
    }
  });
  return clicks;
}

// ---------- composición vacía / utilidades ----------
export const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T;

export const newNote = (like?: EventJson): EventJson => ({
  type: "note",
  duration: like ? { base: like.duration.base, dots: like.duration.dots } : { base: "1/4", dots: 0 },
  pitch: like && like.type === "note" ? { ...like.pitch } : { step: "C", alter: 0, octave: 4 },
  tie_start: false,
  tie_stop: false,
});
export const newRest = (like?: EventJson): EventJson => ({
  type: "rest",
  duration: like ? { base: like.duration.base, dots: like.duration.dots } : { base: "1/4", dots: 0 },
  measure_rest: false,
});
