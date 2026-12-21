// Tipos del contrato docs/API.md (v1). Las fracciones viajan como cadenas "n/d".

export type Step = "C" | "D" | "E" | "F" | "G" | "A" | "B";
export type Syllabic = "single" | "begin" | "middle" | "end";
export type Mode = "both" | "music_from_lyrics" | "lyrics_from_music";

export interface PitchJson { step: Step; alter: number; octave: number }
export interface TupletJson { actual: number; normal: number }
export interface DurationJson { base: string; dots: number; tuplet?: TupletJson }
export interface LyricJson { text: string; syllabic: Syllabic; verse: number; extend: boolean; stress?: boolean | null }

export interface NoteJson {
  type: "note"; duration: DurationJson; pitch: PitchJson;
  tie_start: boolean; tie_stop: boolean; lyric?: LyricJson | null;
}
export interface RestJson { type: "rest"; duration: DurationJson; measure_rest: boolean }
export interface ChordJson {
  type: "chord"; duration: DurationJson; pitches: PitchJson[]; tie_start: boolean; tie_stop: boolean;
}
export type EventJson = NoteJson | RestJson | ChordJson;

export interface TimeSignatureJson { numerator: number; denominator: number; groups?: number[] }
export interface KeySignatureJson { fifths: number; mode: string }

export interface MeasureJson {
  number: number;
  time_signature?: TimeSignatureJson;
  key_signature?: KeySignatureJson;
  actual_length?: string;
  voices: Record<string, EventJson[]>;
  harmony?: unknown[];
}
export interface InstrumentJson { name: string; midi_program: number; clef: string; transposition: number }
export interface PartJson { id: string; name: string; instrument: InstrumentJson; measures: MeasureJson[] }
export interface CompositionJson {
  schema_version: number; title: string; composer: string; language: string | null;
  metadata: Record<string, unknown>;
  tempo: { beat: DurationJson; bpm: string };
  parts: PartJson[];
}

export interface Violation {
  code: string; message: string; severity: "error" | "warning";
  part_id: string | null; measure: number | null; voice: number | null; offset: string | null;
}
export interface IntegrityIssue {
  code: string; message: string; part_id?: string | null; measure?: number | null; voice?: number | null;
}
export interface ValidationOut { ok: boolean; violations: Violation[]; integrity: IntegrityIssue[] }

export interface Unrecognized { clause: string; reason: string }
export interface InterpPart { unrecognized: Unrecognized[]; assumptions: string[] }
export interface Interpretation { rhythm: InterpPart; melody: InterpPart; conflicts: string[] }

export interface PlayEvent {
  part: string; voice: number; measure: number; start_s: number; dur_s: number;
  midi: number[]; lyric: string | null; beat_level: number;
}
export interface PlayInfo { events: PlayEvent[]; total_seconds: number; measure_starts_s: Record<string, number> }

export interface SyllableTemplateItem { measure: number; text_pattern: string; count: number }
export interface LyricsInfo {
  syllable_template: SyllableTemplateItem[] | null;
  prosody: ValidationOut | null;
  ai_used: boolean;
  messages: string[];
}

export interface GenerateRequest {
  mode: Mode; title: string; level: string; term: string; language: "es" | "gl" | "es+gl";
  meter: string; key: string; tempo_bpm: number; bars: number; form: string; voices: string;
  range_low: string | null; range_high: string | null;
  rhythm_directive: string; melody_directive: string;
  lyrics: string; prompt: string; seed: number | null;
  composition: CompositionJson | null;
}
export interface GenerateResponse extends PlayInfo {
  ok: boolean; seed: number; composition: CompositionJson; musicxml: string;
  validation: ValidationOut; interpretation: Interpretation; lyrics: LyricsInfo; messages: string[];
}
export interface ValidateRequest {
  composition: CompositionJson; rhythm_directive: string; melody_directive: string;
  range_low: string | null; range_high: string | null; language: string;
}
export interface ValidateResponse { validation: ValidationOut; interpretation: Interpretation; prosody: ValidationOut | null }
export interface RenderResponse extends PlayInfo { musicxml: string; integrity: IntegrityIssue[] }
export interface ImportResponse { composition: CompositionJson; warnings: string[] }

export interface ProsodySyllable { text: string; stressed: boolean; word: string; syllabic: Syllabic }
export interface ProsodyLine { text: string; syllables: ProsodySyllable[]; count: number }
export interface ProsodyResponse { lines: ProsodyLine[]; total_syllables: number }
export interface FitResponse { composition: CompositionJson; prosody: ValidationOut; messages: string[] }
export interface SuggestResponse { text: string; composition: CompositionJson; prosody: ValidationOut; attempts: number }

export interface ProjectSummary { id: number; name: string; updated_at: string; level: string; language: string; versions: number }
export interface VersionInfo { version: number; saved_at: string; label: string }
export interface ProjectDetail { id: number; name: string; state: ProjectState; versions: VersionInfo[] }
export interface VersionDetail { version: number; saved_at: string; label: string; state: ProjectState }

/** Estado que la interfaz guarda en el servidor (opaco para este). */
export interface ProjectState {
  request: GenerateRequest;
  composition: CompositionJson | null;
  seed?: number | null;
  [k: string]: unknown;
}

export interface CurriculumTemplate {
  meter: string; key: string; tempo_bpm: number; bars: number;
  range_low: string; range_high: string; rhythm_directive: string; melody_directive: string;
  objectives: string; source?: string;
}
export interface CurriculumResponse {
  levels: string[]; terms: string[]; templates: Record<string, CurriculumTemplate>;
}
export interface Health { ok: boolean; version: string; ai_available: boolean }

export interface ApiErrorBody { detail: string | { message?: string; conflicts?: string[]; [k: string]: unknown } }
