import type { GenerateRequest, Mode } from "../api/types";

export const LEVELS = [
  "1.º de Grado Elemental", "2.º de Grado Elemental", "3.º de Grado Elemental", "4.º de Grado Elemental",
  "1.º de Grado Profesional", "2.º de Grado Profesional", "Personalizado",
];
export const TERMS = ["Primer trimestre", "Segundo trimestre", "Tercer trimestre", "Curso completo", "No aplicable"];
export const METERS = ["2/4", "3/4", "4/4", "2/2", "3/8", "6/8", "9/8", "12/8"];
export const KEYS = [
  "Do mayor", "Sol mayor", "Re mayor", "La mayor", "Mi mayor", "Si mayor", "Fa mayor", "Sib mayor", "Mib mayor", "Lab mayor",
  "La menor", "Mi menor", "Si menor", "Re menor", "Sol menor", "Do menor", "Fa# menor", "Do# menor",
];
export const FORMS = ["Libre", "A", "AB", "ABA", "Estrofa y estribillo", "Pregunta-respuesta"];
export const VOICE_OPTIONS: { value: string; enabled: boolean }[] = [
  { value: "Una voz", enabled: true },
  { value: "Dos voces", enabled: false },
  { value: "Tres voces", enabled: false },
  { value: "Canon", enabled: false },
  { value: "Pregunta-respuesta", enabled: false },
  { value: "Melodía y acompañamiento", enabled: false },
];
export const MODES: { value: Mode; label: string; hint: string }[] = [
  { value: "both", label: "Música + letra", hint: "Crea la música y su plantilla métrica para la letra." },
  { value: "music_from_lyrics", label: "Música a partir de letra", hint: "Escribe la letra: la música se adapta a sus acentos." },
  { value: "lyrics_from_music", label: "Letra a partir de música", hint: "Carga una partitura (MusicXML) y encaja o sugiere la letra." },
];
export const RHYTHM_EXAMPLES = [
  "Utilizar exclusivamente negras, blancas y corcheas.",
  "No utilizar semicorcheas.",
  "Incluir silencios de corchea.",
  "No utilizar síncopas.",
];
export const MELODY_EXAMPLES = [
  "Ámbito Do4–Sol4.",
  "Empezar y terminar en la tónica.",
  "Intervalos de 2.ª y 3.ª mayores y menores.",
  "Solo movimiento conjunto.",
  "No usar saltos mayores de una 5.ª.",
  "Sin cromatismos.",
];

export const defaultRequest = (): GenerateRequest => ({
  mode: "both",
  title: "Nueva composición",
  level: LEVELS[0],
  term: TERMS[0],
  language: "es",
  meter: "4/4",
  key: "Do mayor",
  tempo_bpm: 100,
  bars: 8,
  form: "Libre",
  voices: "Una voz",
  range_low: null,
  range_high: null,
  rhythm_directive: "",
  melody_directive: "",
  lyrics: "",
  prompt: "",
  seed: null,
  composition: null,
});

export const PENDING_EXPORTS = ["MP3"] as const;
