import { useState } from "react";
import type { CompositionJson, EventJson, NoteJson, PitchJson, Step } from "../api/types";
import { deleteEvent, insertAfter, insertAtStart, setEvent, toggleRest, withLyric } from "../lib/edit";
import { BASES, STEPS, STEP_NAME, durationLabel, fcmp, fstr, fsub, measureCapacity, measureTitle, voiceLength } from "../lib/music";
import { useApp } from "../state/store";

const ALTERS = [{ v: -1, l: "♭" }, { v: 0, l: "♮" }, { v: 1, l: "♯" }];

/** Editor manual: cada cambio crea una composición nueva (deshacer/rehacer) y se vuelve a validar en el servidor. */
export default function Editor({ comp }: { comp: CompositionJson }) {
  const { s, a } = useApp();
  const [open, setOpen] = useState<number | null>(null);
  const ms = comp.parts[0].measures;

  const setPitch = (mi: number, ei: number, p: Partial<PitchJson>) =>
    a.edit(setEvent(comp, mi, ei, (e) => (e.type === "note" ? { ...e, pitch: { ...e.pitch, ...p } } : e)));

  return (
    <div className="panel" data-testid="editor">
      <div className="panel-title">Edición manual
        <span className="ml-auto flex gap-2">
          <button className="btn" data-testid="btn-undo" onClick={a.undo} disabled={s.past.length === 0}>↶ Deshacer</button>
          <button className="btn" data-testid="btn-redo" onClick={a.redo} disabled={s.future.length === 0}>↷ Rehacer</button>
        </span>
      </div>
      <p className="hint mb-2">Cada compás debe sumar exactamente su duración: si no, no se puede dibujar ni exportar. Tras editar, la validación se recalcula.</p>
      <div className="space-y-1">
        {ms.map((m, mi) => {
          const cap = measureCapacity(comp, mi);
          const len = voiceLength(m);
          const diff = fsub(cap, len);
          const full = fcmp(diff, [0, 1]) === 0;
          return (
            <div key={mi} className="rounded-md border border-line" data-testid={`ed-measure-${m.number}`}>
              <button className="flex w-full items-center gap-2 px-3 py-2 text-left text-xs font-semibold hover:bg-slate-50" onClick={() => setOpen(open === mi ? null : mi)} aria-expanded={open === mi}>
                <span>{open === mi ? "▾" : "▸"} {measureTitle(m)}</span>
                <span className="font-normal text-muted">{(m.voices["1"] ?? []).length} figuras</span>
                <span className={`ml-auto ${full ? "text-good" : "font-bold text-bad"}`}>{full ? "completo" : fcmp(diff, [0, 1]) > 0 ? `falta ${fstr(diff)}` : `sobra ${fstr(fsub([0, 1], diff))}`}</span>
              </button>
              {open === mi && (
                <div className="overflow-x-auto border-t border-line p-2">
                  <table className="w-full text-xs">
                    <thead><tr className="text-left text-muted"><th>#</th><th>Tipo</th><th>Altura</th><th>Figura</th><th>Pta.</th><th>Lig.</th><th>Sílaba</th><th /></tr></thead>
                    <tbody>
                      {(m.voices["1"] ?? []).map((e: EventJson, ei: number) => (
                        <tr key={ei} className="border-t border-line align-middle">
                          <td className="py-1 pr-2 text-muted">{ei + 1}</td>
                          <td><button className="btn !px-2 !py-1" title="Cambiar entre nota y silencio" onClick={() => a.edit(toggleRest(comp, mi, ei))}>{e.type === "note" ? "Nota" : e.type === "rest" ? "Silencio" : "Acorde"}</button></td>
                          <td>
                            {e.type === "note" ? (
                              <span className="flex gap-1">
                                <select aria-label="Nota" className="input !w-auto !py-1" value={e.pitch.step} onChange={(ev) => setPitch(mi, ei, { step: ev.target.value as Step })}>{STEPS.map((st) => <option key={st} value={st}>{STEP_NAME[st]}</option>)}</select>
                                <select aria-label="Alteración" className="input !w-auto !py-1" value={e.pitch.alter} onChange={(ev) => setPitch(mi, ei, { alter: Number(ev.target.value) })}>{ALTERS.map((x) => <option key={x.v} value={x.v}>{x.l}</option>)}</select>
                                <input aria-label="Octava" type="number" min={0} max={8} className="input !w-14 !py-1" value={e.pitch.octave} onChange={(ev) => setPitch(mi, ei, { octave: Number(ev.target.value) })} />
                              </span>
                            ) : <span className="text-muted">—</span>}
                          </td>
                          <td>
                            <select aria-label="Figura" className="input !w-auto !py-1" value={e.duration.base} onChange={(ev) => a.edit(setEvent(comp, mi, ei, (x) => ({ ...x, duration: { ...x.duration, base: ev.target.value } })))}>
                              {BASES.map((b) => <option key={b.base} value={b.base}>{b.name}</option>)}
                            </select>
                            {e.duration.tuplet && <span className="ml-1 text-[10px] text-muted">{durationLabel(e.duration).replace(/^.*?(\()/, "(")}</span>}
                          </td>
                          <td><select aria-label="Puntillos" className="input !w-auto !py-1" value={e.duration.dots} onChange={(ev) => a.edit(setEvent(comp, mi, ei, (x) => ({ ...x, duration: { ...x.duration, dots: Number(ev.target.value) } })))}>{[0, 1, 2].map((d) => <option key={d} value={d}>{d}</option>)}</select></td>
                          <td>
                            {e.type !== "rest" && (
                              <label title="Ligadura con la siguiente nota (la nota siguiente debe tener la misma altura)"><input type="checkbox" checked={e.tie_start} onChange={(ev) => a.edit(setEvent(comp, mi, ei, (x) => (x.type === "rest" ? x : { ...x, tie_start: ev.target.checked })))} /> →</label>
                            )}
                          </td>
                          <td>{e.type === "note" && <input aria-label="Sílaba" className="input !w-24 !py-1" value={e.lyric?.text ?? ""} onChange={(ev) => a.edit(setEvent(comp, mi, ei, (x) => withLyric(x as NoteJson, { text: ev.target.value })))} />}</td>
                          <td className="whitespace-nowrap text-right">
                            <button className="btn !px-2 !py-1" title="Insertar nota después" onClick={() => a.edit(insertAfter(comp, mi, ei, "note"))}>+♪</button>{" "}
                            <button className="btn !px-2 !py-1" title="Insertar silencio después" onClick={() => a.edit(insertAfter(comp, mi, ei, "rest"))}>+𝄽</button>{" "}
                            <button className="btn btn-danger !px-2 !py-1" aria-label="Borrar figura" onClick={() => a.edit(deleteEvent(comp, mi, ei))}>✕</button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <div className="mt-2 flex gap-2">
                    <button className="btn" onClick={() => a.edit(insertAtStart(comp, mi, "note"))}>+ Nota al inicio</button>
                    <button className="btn" onClick={() => a.edit(insertAtStart(comp, mi, "rest"))}>+ Silencio al inicio</button>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
