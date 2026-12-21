import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { CurriculumTemplate } from "../api/types";
import { KEYS, METERS } from "../lib/options";
import { useApp } from "../state/store";

export default function CurriculumPage() {
  const { s, a } = useApp();
  const cur = s.curriculum;
  const [level, setLevel] = useState(cur?.levels[0] ?? "");
  const [term, setTerm] = useState(cur?.terms[0] ?? "");
  const [t, setT] = useState<CurriculumTemplate | null>(null);
  const key = `${level}|${term}`;

  useEffect(() => { if (cur && !level) { setLevel(cur.levels[0]); setTerm(cur.terms[0]); } }, [cur, level]);
  useEffect(() => { setT(cur?.templates[key] ? { ...cur.templates[key] } : null); }, [cur, key]);

  const reload = async () => a.set({ curriculum: await api.curriculum.get() });
  const save = async () => { if (!t) return; try { await api.curriculum.put(key, t); await reload(); a.toast("ok", "Plantilla guardada."); } catch (e) { a.toast("error", (e as Error).message); } };
  const reset = async () => { try { await api.curriculum.reset(key); await reload(); a.toast("ok", "Se ha restaurado la sugerencia."); } catch (e) { a.toast("error", (e as Error).message); } };
  const use = () => { a.applyTemplate(level, term); a.set({ tab: "compose" }); };
  if (!cur) return <div className="panel">Cargando plantillas…</div>;
  const set = <K extends keyof CurriculumTemplate>(k: K, v: CurriculumTemplate[K]) => setT((x) => (x ? { ...x, [k]: v } : x));

  return (
    <div className="panel max-w-3xl" data-testid="curriculum">
      <div className="panel-title">Configuración curricular</div>
      <div className="box-info mb-3">Las plantillas son <b>sugerencias editables</b>, no un currículo oficial ni una secuencia impuesta. Cámbialas como quieras: lo que guardes sustituye a la sugerencia hasta que la restaures.</div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div><label className="label" htmlFor="c-level">Nivel</label><select id="c-level" className="input" value={level} onChange={(e) => setLevel(e.target.value)}>{cur.levels.map((l) => <option key={l}>{l}</option>)}</select></div>
        <div><label className="label" htmlFor="c-term">Periodo</label><select id="c-term" className="input" value={term} onChange={(e) => setTerm(e.target.value)}>{cur.terms.map((l) => <option key={l}>{l}</option>)}</select></div>
      </div>
      {t && (
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <div className="sm:col-span-2 text-xs text-muted">Origen: {t.source === "usuaria" ? "guardada por ti" : "sugerencia"}</div>
          <div><label className="label">Compás</label><select className="input" value={t.meter} onChange={(e) => set("meter", e.target.value)}>{(METERS.includes(t.meter) ? METERS : [t.meter, ...METERS]).map((x) => <option key={x}>{x}</option>)}</select></div>
          <div><label className="label">Tonalidad</label><select className="input" value={t.key} onChange={(e) => set("key", e.target.value)}>{(KEYS.includes(t.key) ? KEYS : [t.key, ...KEYS]).map((x) => <option key={x}>{x}</option>)}</select></div>
          <div><label className="label">Tempo</label><input type="number" className="input" value={t.tempo_bpm} onChange={(e) => set("tempo_bpm", Number(e.target.value))} /></div>
          <div><label className="label">Compases</label><input type="number" className="input" value={t.bars} onChange={(e) => set("bars", Number(e.target.value))} /></div>
          <div><label className="label">Nota más grave</label><input className="input" value={t.range_low} onChange={(e) => set("range_low", e.target.value)} /></div>
          <div><label className="label">Nota más aguda</label><input className="input" value={t.range_high} onChange={(e) => set("range_high", e.target.value)} /></div>
          <div className="sm:col-span-2"><label className="label">Consigna de ritmo</label><textarea className="input" value={t.rhythm_directive} onChange={(e) => set("rhythm_directive", e.target.value)} /></div>
          <div className="sm:col-span-2"><label className="label">Consigna de melodía</label><textarea className="input" value={t.melody_directive} onChange={(e) => set("melody_directive", e.target.value)} /></div>
          <div className="sm:col-span-2"><label className="label">Objetivos (texto libre)</label><textarea className="input" value={t.objectives} onChange={(e) => set("objectives", e.target.value)} /></div>
          <div className="flex flex-wrap gap-2 sm:col-span-2">
            <button className="btn btn-primary" data-testid="tpl-save" onClick={() => void save()}>Guardar mis cambios</button>
            <button className="btn" onClick={() => void reset()} disabled={t.source !== "usuaria"}>Restaurar sugerencia</button>
            <button className="btn ml-auto" onClick={use}>Usar en una composición</button>
          </div>
        </div>
      )}
    </div>
  );
}
