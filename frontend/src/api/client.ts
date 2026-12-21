import type {
  CompositionJson, CurriculumResponse, CurriculumTemplate, FitResponse, GenerateRequest, GenerateResponse, Health,
  ImportResponse, ProjectDetail, ProjectState, ProjectSummary, ProsodyResponse, RenderResponse, SuggestResponse,
  ValidateRequest, ValidateResponse, VersionDetail,
} from "./types";

export class ApiError extends Error {
  status: number;
  conflicts: string[];
  constructor(status: number, message: string, conflicts: string[] = []) {
    super(message);
    this.status = status;
    this.conflicts = conflicts;
  }
}

async function parseError(res: Response): Promise<ApiError> {
  let message = `Error ${res.status}`;
  let conflicts: string[] = [];
  try {
    const body = (await res.json()) as { detail?: unknown };
    const d = body.detail;
    if (typeof d === "string") message = d;
    else if (d && typeof d === "object") {
      const o = d as { message?: string; conflicts?: string[] };
      if (o.message) message = o.message;
      if (Array.isArray(o.conflicts)) conflicts = o.conflicts;
    } else if (Array.isArray(d)) {
      // errores de validación de FastAPI
      message = d.map((x: { msg?: string }) => x.msg ?? "").filter(Boolean).join("; ") || message;
    }
  } catch {
    /* cuerpo no JSON */
  }
  return new ApiError(res.status, message, conflicts);
}

async function request<T>(method: string, url: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, {
      method,
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "No se puede conectar con el servidor de CompoEdu. ¿Sigue en marcha?");
  }
  if (!res.ok) throw await parseError(res);
  return (await res.json()) as T;
}

export const api = {
  health: () => request<Health>("GET", "/api/health"),
  generate: (r: GenerateRequest) => request<GenerateResponse>("POST", "/api/generate", r),
  validate: (r: ValidateRequest, signal?: AbortSignal) => request<ValidateResponse>("POST", "/api/validate", r, signal),
  render: (composition: CompositionJson, signal?: AbortSignal) =>
    request<RenderResponse>("POST", "/api/render", { composition }, signal),
  prosody: (text: string, language: string) => request<ProsodyResponse>("POST", "/api/prosody/analyze", { text, language }),
  fit: (composition: CompositionJson, text: string, language: string, verse = 1) =>
    request<FitResponse>("POST", "/api/lyrics/fit", { composition, text, language, verse }),
  suggest: (composition: CompositionJson, prompt: string, language: string, rhyme: string, stanza_lines: number) =>
    request<SuggestResponse>("POST", "/api/lyrics/suggest", { composition, prompt, language, rhyme, stanza_lines }),
  importFile: async (file: File): Promise<ImportResponse> => {
    const fd = new FormData();
    fd.append("file", file);
    let res: Response;
    try {
      res = await fetch("/api/import", { method: "POST", body: fd });
    } catch {
      throw new ApiError(0, "No se puede conectar con el servidor de CompoEdu.");
    }
    if (!res.ok) throw await parseError(res);
    return (await res.json()) as ImportResponse;
  },
  exportFile: async (fmt: "musicxml" | "mxl" | "midi", composition: CompositionJson): Promise<{ blob: Blob; filename: string }> => {
    let res: Response;
    try {
      res = await fetch(`/api/export/${fmt}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ composition }),
      });
    } catch {
      throw new ApiError(0, "No se puede conectar con el servidor de CompoEdu.");
    }
    if (!res.ok) throw await parseError(res);
    const cd = res.headers.get("Content-Disposition") ?? "";
    const star = /filename\*=UTF-8''([^;]+)/i.exec(cd);
    const plain = /filename="?([^";]+)"?/i.exec(cd);
    const raw = star?.[1] ?? plain?.[1];
    const filename = raw ? decodeURIComponent(raw) : `composicion.${fmt === "midi" ? "mid" : fmt}`;
    return { blob: await res.blob(), filename };
  },
  projects: {
    list: () => request<ProjectSummary[]>("GET", "/api/projects"),
    create: (name: string, state: ProjectState) =>
      request<{ id: number; version: number }>("POST", "/api/projects", { name, state }),
    get: (id: number) => request<ProjectDetail>("GET", `/api/projects/${id}`),
    update: (id: number, state: ProjectState, name?: string, label?: string) =>
      request<{ id: number; version: number }>("PUT", `/api/projects/${id}`, { name, state, label }),
    version: (id: number, n: number) => request<VersionDetail>("GET", `/api/projects/${id}/versions/${n}`),
    remove: (id: number) => request<{ ok: boolean }>("DELETE", `/api/projects/${id}`),
  },
  curriculum: {
    get: () => request<CurriculumResponse>("GET", "/api/curriculum"),
    put: (key: string, template: CurriculumTemplate) => request<{ ok: boolean }>("PUT", "/api/curriculum", { key, template }),
    reset: (key: string) => request<{ ok: boolean }>("DELETE", `/api/curriculum?key=${encodeURIComponent(key)}`),
  },
};
