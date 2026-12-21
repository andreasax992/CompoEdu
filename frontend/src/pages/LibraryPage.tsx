import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { ProjectDetail, ProjectSummary } from "../api/types";
import { useApp } from "../state/store";

export default function LibraryPage() {
  const { s, a } = useApp();
  const [items, setItems] = useState<ProjectSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [detail, setDetail] = useState<ProjectDetail | null>(null);

  const load = useCallback(() => {
    api.projects.list().then((r) => { setItems(r); setError(null); }, (e: Error) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  const open = async (id: number) => {
    try { const p = await api.projects.get(id); a.loadProject(p.state, p.id, p.name); } catch (e) { a.toast("error", (e as Error).message); }
  };
  const showVersions = async (id: number) => {
    try { setDetail(detail?.id === id ? null : await api.projects.get(id)); } catch (e) { a.toast("error", (e as Error).message); }
  };
  const restore = async (id: number, n: number, name: string) => {
    try { const v = await api.projects.version(id, n); a.loadProject(v.state, id, name); a.toast("ok", `Versión ${n} cargada. Al guardar se creará una versión nueva.`); } catch (e) { a.toast("error", (e as Error).message); }
  };
  const remove = async (id: number, name: string) => {
    if (!window.confirm(`¿Borrar el proyecto «${name}» y todas sus versiones? No se puede deshacer.`)) return;
    try { await api.projects.remove(id); if (s.projectId === id) a.set({ projectId: null }); setDetail(null); load(); } catch (e) { a.toast("error", (e as Error).message); }
  };

  return (
    <div className="panel" data-testid="library">
      <div className="panel-title">Biblioteca de proyectos</div>
      {error && <div className="box-bad" role="alert">{error}</div>}
      {items && items.length === 0 && <p className="text-muted">Aún no has guardado ningún proyecto. Genera una composición y pulsa «Guardar».</p>}
      <ul className="divide-y divide-line">
        {(items ?? []).map((p) => (
          <li key={p.id} className="py-3" data-testid={`project-${p.id}`}>
            <div className="flex flex-wrap items-center gap-2">
              <div className="min-w-0"><b>{p.name}</b><div className="text-xs text-muted">{p.level || "—"} · {p.language || "—"} · {p.versions} versión(es) · {p.updated_at.replace("T", " ")}</div></div>
              <div className="ml-auto flex gap-2">
                <button className="btn btn-primary" onClick={() => void open(p.id)}>Abrir</button>
                <button className="btn" onClick={() => void showVersions(p.id)}>Versiones</button>
                <button className="btn btn-danger" onClick={() => void remove(p.id, p.name)}>Borrar</button>
              </div>
            </div>
            {detail?.id === p.id && (
              <ul className="mt-2 space-y-1 rounded-md bg-slate-50 p-2 text-xs">
                {[...detail.versions].reverse().map((v) => (
                  <li key={v.version} className="flex items-center gap-2"><span>v{v.version} · {v.saved_at.replace("T", " ")} · {v.label}</span>
                    <button className="btn ml-auto !py-1" onClick={() => void restore(p.id, v.version, p.name)}>Cargar esta versión</button></li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
