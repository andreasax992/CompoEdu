import { createContext, useCallback, useContext, useEffect, useMemo, useReducer, useRef, type ReactNode } from "react";
import { api, ApiError } from "../api/client";
import type {
  CompositionJson, CurriculumResponse, GenerateRequest, Health, Interpretation, LyricsInfo, PlayInfo,
  ProjectState, ValidationOut,
} from "../api/types";
import { clone } from "../lib/music";
import { defaultRequest } from "../lib/options";

export type Tab = "compose" | "library" | "curriculum" | "settings";

export interface State {
  tab: Tab;
  request: GenerateRequest;
  templateNote: string | null;
  composition: CompositionJson | null;
  past: CompositionJson[];
  future: CompositionJson[];
  musicxml: string | null;
  play: PlayInfo | null;
  validation: ValidationOut | null;
  prosody: ValidationOut | null;
  interpretation: Interpretation | null;
  lyricsInfo: LyricsInfo | null;
  messages: string[];
  seed: number | null;
  genOk: boolean | null;
  provenance: "generador" | "editado" | "cargado" | null;
  generating: boolean;
  genError: { message: string; conflicts: string[] } | null;
  refreshing: boolean;
  renderError: string | null;
  projectId: number | null;
  projectName: string;
  health: Health | null;
  healthError: string | null;
  curriculum: CurriculumResponse | null;
  toast: { kind: "ok" | "error"; text: string } | null;
}

const initial: State = {
  tab: "compose",
  request: defaultRequest(),
  templateNote: null,
  composition: null,
  past: [],
  future: [],
  musicxml: null,
  play: null,
  validation: null,
  prosody: null,
  interpretation: null,
  lyricsInfo: null,
  messages: [],
  seed: null,
  genOk: null,
  provenance: null,
  generating: false,
  genError: null,
  refreshing: false,
  renderError: null,
  projectId: null,
  projectName: "",
  health: null,
  healthError: null,
  curriculum: null,
  toast: null,
};

type Patch = Partial<State> | ((s: State) => Partial<State>);
const reducer = (s: State, p: Patch): State => ({ ...s, ...(typeof p === "function" ? p(s) : p) });

const DRAFT_KEY = "compoedu.draft.v1";

interface Actions {
  set: (p: Patch) => void;
  setRequest: (patch: Partial<GenerateRequest>) => void;
  applyTemplate: (level: string, term: string) => void;
  generate: (sameSeed?: boolean) => Promise<void>;
  edit: (next: CompositionJson) => void;
  undo: () => void;
  redo: () => void;
  loadProject: (state: ProjectState, id: number | null, name: string) => void;
  currentState: () => ProjectState;
  saveProject: (name: string, label: string, asNew: boolean) => Promise<void>;
  toast: (kind: "ok" | "error", text: string) => void;
  newComposition: () => void;
}

const Ctx = createContext<{ s: State; a: Actions } | null>(null);

export function useApp(): { s: State; a: Actions } {
  const v = useContext(Ctx);
  if (!v) throw new Error("useApp fuera de AppProvider");
  return v;
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [s, dispatch] = useReducer(reducer, initial);
  const sRef = useRef(s);
  sRef.current = s;
  const refreshTimer = useRef<number | undefined>(undefined);
  const refreshAbort = useRef<AbortController | null>(null);
  const toastTimer = useRef<number | undefined>(undefined);

  const toast = useCallback((kind: "ok" | "error", text: string) => {
    dispatch({ toast: { kind, text } });
    window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => dispatch({ toast: null }), kind === "error" ? 8000 : 3500);
  }, []);

  /** render + validate tras una edición. Si no es íntegra, conserva el último XML válido. */
  const refresh = useCallback(async (comp: CompositionJson, immediate = false) => {
    window.clearTimeout(refreshTimer.current);
    const run = async () => {
      refreshAbort.current?.abort();
      const ac = new AbortController();
      refreshAbort.current = ac;
      dispatch({ refreshing: true });
      const req = sRef.current.request;
      try {
        const rendered = await api.render(comp, ac.signal).then(
          (r) => ({ ok: true as const, r }),
          (e: unknown) => {
            if (e instanceof ApiError && e.status === 409) return { ok: false as const, msg: e.message };
            throw e;
          },
        );
        if (ac.signal.aborted) return;
        if (rendered.ok) {
          dispatch({ musicxml: rendered.r.musicxml, play: rendered.r, renderError: null });
        } else {
          dispatch({ renderError: rendered.msg });
        }
        const v = await api.validate(
          {
            composition: comp,
            rhythm_directive: req.rhythm_directive,
            melody_directive: req.melody_directive,
            range_low: req.range_low,
            range_high: req.range_high,
            language: req.language,
          },
          ac.signal,
        );
        if (ac.signal.aborted) return;
        dispatch({ validation: v.validation, interpretation: v.interpretation, prosody: v.prosody });
      } catch (e) {
        if ((e as Error).name === "AbortError") return;
        dispatch({ renderError: (e as Error).message });
      } finally {
        if (!ac.signal.aborted) dispatch({ refreshing: false });
      }
    };
    if (immediate) await run();
    else refreshTimer.current = window.setTimeout(() => void run(), 400);
  }, []);

  const edit = useCallback(
    (next: CompositionJson) => {
      dispatch((st) => ({
        past: st.composition ? [...st.past, st.composition] : st.past,
        future: [],
        composition: next,
        provenance: "editado",
      }));
      void refresh(next);
    },
    [refresh],
  );

  const undo = useCallback(() => {
    const st = sRef.current;
    if (st.past.length === 0 || !st.composition) return;
    const prev = st.past[st.past.length - 1];
    dispatch({ past: st.past.slice(0, -1), future: [st.composition, ...st.future], composition: prev });
    void refresh(prev);
  }, [refresh]);

  const redo = useCallback(() => {
    const st = sRef.current;
    if (st.future.length === 0 || !st.composition) return;
    const [next, ...rest] = st.future;
    dispatch({ past: [...st.past, st.composition], future: rest, composition: next });
    void refresh(next);
  }, [refresh]);

  const setRequest = useCallback((patch: Partial<GenerateRequest>) => {
    dispatch((st) => ({ request: { ...st.request, ...patch } }));
  }, []);

  const applyTemplate = useCallback((level: string, term: string) => {
    const st = sRef.current;
    const key = `${level}|${term}`;
    const t = st.curriculum?.templates[key];
    if (!t) {
      dispatch((x) => ({ request: { ...x.request, level, term }, templateNote: null }));
      return;
    }
    dispatch((x) => ({
      request: {
        ...x.request, level, term, meter: t.meter, key: t.key, tempo_bpm: t.tempo_bpm, bars: t.bars,
        range_low: t.range_low || null, range_high: t.range_high || null,
        rhythm_directive: t.rhythm_directive, melody_directive: t.melody_directive,
      },
      templateNote: `Plantilla aplicada: ${level} · ${term} (editable${t.source === "usuaria" ? ", guardada por ti" : ", sugerencia"})`,
    }));
  }, []);

  const generate = useCallback(
    async (sameSeed = false) => {
      const st = sRef.current;
      const req: GenerateRequest = {
        ...st.request,
        seed: sameSeed ? st.seed : st.request.seed,
        composition: st.request.mode === "lyrics_from_music" ? st.request.composition : null,
      };
      dispatch({ generating: true, genError: null });
      try {
        const r = await api.generate(req);
        dispatch((x) => ({
          composition: r.composition,
          past: [],
          future: [],
          musicxml: r.musicxml,
          play: r,
          validation: r.validation,
          prosody: r.lyrics?.prosody ?? null,
          interpretation: r.interpretation,
          lyricsInfo: r.lyrics,
          messages: r.messages,
          seed: r.seed,
          genOk: r.ok,
          provenance: "generador",
          renderError: null,
          request: { ...x.request, title: r.composition.title || x.request.title },
        }));
      } catch (e) {
        const err = e as ApiError;
        dispatch({ genError: { message: err.message, conflicts: err.conflicts ?? [] } });
      } finally {
        dispatch({ generating: false });
      }
    },
    [],
  );

  const currentState = useCallback((): ProjectState => {
    const st = sRef.current;
    return { request: st.request, composition: st.composition, seed: st.seed };
  }, []);

  const loadProject = useCallback(
    (state: ProjectState, id: number | null, name: string) => {
      dispatch({
        request: { ...defaultRequest(), ...state.request },
        composition: state.composition,
        past: [],
        future: [],
        seed: state.seed ?? null,
        projectId: id,
        projectName: name,
        tab: "compose",
        provenance: state.composition ? "cargado" : null,
        genError: null,
        messages: [],
        genOk: null,
        lyricsInfo: null,
        musicxml: null,
        play: null,
        validation: null,
        interpretation: null,
        prosody: null,
        renderError: null,
      });
      if (state.composition) void refresh(state.composition, true);
    },
    [refresh],
  );

  const saveProject = useCallback(
    async (name: string, label: string, asNew: boolean) => {
      const st = sRef.current;
      const state = currentState();
      try {
        if (st.projectId !== null && !asNew) {
          const r = await api.projects.update(st.projectId, state, name, label || undefined);
          dispatch({ projectName: name });
          toast("ok", `Guardado como versión ${r.version}.`);
        } else if (st.projectId !== null && asNew) {
          const r = await api.projects.update(st.projectId, state, name, label || undefined);
          dispatch({ projectName: name });
          toast("ok", `Nueva versión ${r.version} guardada.`);
        } else {
          const r = await api.projects.create(name, state);
          dispatch({ projectId: r.id, projectName: name });
          toast("ok", "Proyecto guardado.");
        }
      } catch (e) {
        toast("error", `No se pudo guardar: ${(e as Error).message}`);
      }
    },
    [currentState, toast],
  );

  const newComposition = useCallback(() => {
    dispatch({
      ...initial,
      request: defaultRequest(),
      health: sRef.current.health,
      curriculum: sRef.current.curriculum,
      tab: "compose",
    });
  }, []);

  // arranque: salud, currículo y borrador local
  useEffect(() => {
    api.health().then((h) => dispatch({ health: h, healthError: null }), (e: Error) => dispatch({ healthError: e.message }));
    api.curriculum.get().then((c) => dispatch({ curriculum: c }), () => undefined);
    try {
      const raw = localStorage.getItem(DRAFT_KEY);
      if (raw) {
        const d = JSON.parse(raw) as ProjectState;
        if (d && d.request) {
          dispatch({ request: { ...defaultRequest(), ...d.request }, composition: d.composition, seed: d.seed ?? null,
            provenance: d.composition ? "cargado" : null });
          if (d.composition) void refresh(d.composition, true);
        }
      }
    } catch {
      /* sin almacenamiento local: la aplicación funciona igual */
    }
  }, [refresh]);

  // autoguardado local del borrador
  useEffect(() => {
    const t = window.setTimeout(() => {
      try {
        localStorage.setItem(DRAFT_KEY, JSON.stringify({ request: s.request, composition: s.composition, seed: s.seed }));
      } catch {
        /* cuota llena o bloqueado */
      }
    }, 600);
    return () => window.clearTimeout(t);
  }, [s.request, s.composition, s.seed]);

  const set = useCallback((p: Patch) => dispatch(p), []);

  const actions = useMemo<Actions>(
    () => ({ set, setRequest, applyTemplate, generate, edit, undo, redo, loadProject, currentState, saveProject, toast, newComposition }),
    [set, setRequest, applyTemplate, generate, edit, undo, redo, loadProject, currentState, saveProject, toast, newComposition],
  );

  return <Ctx.Provider value={{ s, a: actions }}>{children}</Ctx.Provider>;
}

export const deepEqual = (a: unknown, b: unknown): boolean => JSON.stringify(a) === JSON.stringify(b);
export { clone };
