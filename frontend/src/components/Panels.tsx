import { useEffect, useRef, useState, type RefObject } from "react";
import { api } from "../api/client";
import type { Interpretation, ProsodyResponse, ValidationOut } from "../api/types";
import { renderWav } from "../lib/audio";
import { PENDING_EXPORTS } from "../lib/options";
import { useApp } from "../state/store";
import type { ScoreHandle } from "./ScoreView";

export function InterpretationPanel({ i }: { i: Interpretation }) {
  const un = [...i.rhythm.unrecognized, ...i.melody.unrecognized];
  const asm = [...i.rhythm.assumptions, ...i.melody.assumptions];
  if (!un.length && !asm.length && !i.conflicts.length) {
    return <div className="box-good" data-testid="interp-ok">Todas las consignas se han entendido por completo.</div>;
  }
  return (
    <div className="space-y-2" data-testid="interpretation">
      {i.conflicts.length > 0 && (
        <div className="box-bad"><b>Contradicciones:</b><ul className="ml-4 list-disc">{i.conflicts.map((c) => <li key={c}>{c}</li>)}</ul></div>
      )}
      {un.length > 0 && (
        <div className="box-warn" data-testid="unrecognized">
          <b>No he entendido (no se aplica, nada se ignora en silencio):</b>
          <ul className="ml-4 list-disc">{un.map((u) => <li key={u.clause}>«{u.clause}»: {u.reason}</li>)}</ul>
        </div>
      )}
      {asm.length > 0 && (
        <div className="box-info" data-testid="assumptions">
          <b>Suposiciones que he hecho:</b>
          <ul className="ml-4 list-disc">{asm.map((x) => <li key={x}>{x}</li>)}</ul>
        </div>
      )}
    </div>
  );
}

export function ValidationPanel({ v, score, title = "Validación" }: { v: ValidationOut; score?: RefObject<ScoreHandle>; title?: string }) {
  const errors = v.violations.filter((x) => x.severity === "error");
  const warns = v.violations.filter((x) => x.severity !== "error");
  const go = (m: number | null) => { if (m !== null) score?.current?.flashMeasure(m); };
  const row = (x: ValidationOut["violations"][number], i: number) => (
    <li key={i}>
      <button className="text-left hover:underline" onClick={() => go(x.measure)}>
        <span className={x.severity === "error" ? "font-bold text-bad" : "font-bold text-warn"}>{x.code}</span>
        {x.measure !== null && <> · compás {x.measure}</>}{x.offset && <> · pos. {x.offset}</>} — {x.message}
      </button>
    </li>
  );
  return (
    <div data-testid="validation">
      <div className="mb-2 flex items-center gap-2 text-sm font-semibold">
        {title}
        <span data-testid="validation-badge" className={`tag ${v.ok ? "!bg-green-100 !text-good" : "!bg-red-100 !text-bad"}`}>
          {v.ok ? "Cumple todo lo obligatorio" : "Incumple restricciones"}
        </span>
      </div>
      {v.integrity.length > 0 && (
        <div className="box-bad mb-2"><b>Integridad:</b><ul className="ml-4 list-disc">{v.integrity.map((x, i) => <li key={i}>{x.message}</li>)}</ul></div>
      )}
      {errors.length > 0 && <ul className="mb-2 space-y-1 text-xs" data-testid="violations">{errors.map(row)}</ul>}
      {warns.length > 0 && <details><summary className="cursor-pointer text-xs text-warn">{warns.length} aviso(s)</summary><ul className="mt-1 space-y-1 text-xs">{warns.map(row)}</ul></details>}
      {v.ok && !warns.length && <p className="text-xs text-muted">Sin incumplimientos ni avisos.</p>}
    </div>
  );
}

export function ExportPanel() {
  const { s, a } = useApp();
  const [busy, setBusy] = useState<string | null>(null);
  const blocked = !s.composition || !!s.renderError;
  const download = async (fmt: "musicxml" | "mxl" | "midi") => {
    if (!s.composition) return;
    setBusy(fmt);
    try {
      const { blob, filename } = await api.exportFile(fmt, s.composition);
      const url = URL.createObjectURL(blob);
      const el = document.createElement("a");
      el.href = url; el.download = filename; document.body.appendChild(el); el.click(); el.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
      a.toast("ok", `Descargado ${filename}`);
    } catch (e) {
      a.toast("error", (e as Error).message);
    } finally { setBusy(null); }
  };
  const wav = async () => {
    if (!s.composition || !s.play) return;
    setBusy("wav");
    try {
      const blob = await renderWav(s.play.events, s.play.total_seconds, null);
      const url = URL.createObjectURL(blob);
      const el = document.createElement("a");
      el.href = url; el.download = `${(s.composition.title || "composicion").replace(/[^\p{L}\p{N}_ -]+/gu, "").trim().replace(/ /g, "_") || "composicion"}.wav`;
      document.body.appendChild(el); el.click(); el.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
      a.toast("ok", "Descargado el WAV (sintetizador básico).");
    } catch (e) { a.toast("error", `No se pudo generar el WAV: ${(e as Error).message}`); } finally { setBusy(null); }
  };
  return (
    <div className="panel" data-testid="export-panel">
      <div className="panel-title">Exportar</div>
      <div className="flex flex-wrap gap-2">
        <button className="btn" data-testid="export-musicxml" disabled={blocked || busy !== null} onClick={() => void download("musicxml")}>MusicXML (Sibelius)</button>
        <button className="btn" data-testid="export-mxl" disabled={blocked || busy !== null} onClick={() => void download("mxl")}>MXL</button>
        <button className="btn" data-testid="export-wav" disabled={blocked || busy !== null || !s.play} onClick={() => void wav()}>WAV</button>
        <button className="btn" data-testid="export-pdf" disabled={blocked || !s.musicxml} onClick={() => window.print()} title="Se abre el diálogo de impresión: elige «Guardar como PDF»">PDF (imprimir)</button>
        <button className="btn" data-testid="export-midi" disabled={blocked || busy !== null} onClick={() => void download("midi")}>MIDI</button>
        {PENDING_EXPORTS.map((f) => (
          <button key={f} className="btn" disabled title="Todavía no está implementado">{f} <span className="tag tag-pending">pendiente</span></button>
        ))}
      </div>
      <p className="hint">Abre el MusicXML en Sibelius con Archivo ▸ Abrir. No se genera .sib. «PDF» abre el diálogo de impresión del navegador (elige «Guardar como PDF»): imprime solo la partitura. El WAV usa el sintetizador básico, no instrumentos reales. La compatibilidad con Sibelius aún no ha sido verificada por el equipo de desarrollo: revisa el archivo y avísanos de cualquier diferencia.</p>
    </div>
  );
}

/** Texto de la letra con recuento de sílabas métricas y sílabas tónicas resaltadas. */
export function LyricsPanel({ scoreNotes }: { scoreNotes: number }) {
  const { s, a } = useApp();
  const [pros, setPros] = useState<ProsodyResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ kind: "ok" | "bad"; text: string } | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const text = s.request.lyrics;

  useEffect(() => {
    window.clearTimeout(timer.current);
    if (!text.trim()) { setPros(null); return; }
    timer.current = window.setTimeout(() => {
      api.prosody(text, s.request.language).then(setPros, () => setPros(null));
    }, 350);
    return () => window.clearTimeout(timer.current);
  }, [text, s.request.language]);

  const fit = async () => {
    if (!s.composition) return;
    setBusy(true); setMsg(null);
    try {
      const r = await api.fit(s.composition, text, s.request.language);
      a.edit(r.composition);
      a.set({ prosody: r.prosody });
      setMsg({ kind: "ok", text: r.messages.join(" ") });
    } catch (e) { setMsg({ kind: "bad", text: (e as Error).message }); } finally { setBusy(false); }
  };
  const suggest = async () => {
    if (!s.composition) return;
    setBusy(true); setMsg(null);
    try {
      const r = await api.suggest(s.composition, s.request.prompt, s.request.language, "libre", 4);
      a.setRequest({ lyrics: r.text });
      a.edit(r.composition);
      a.set({ prosody: r.prosody });
      setMsg({ kind: "ok", text: `Letra propuesta por IA y validada (intento ${r.attempts}).` });
    } catch (e) { setMsg({ kind: "bad", text: (e as Error).message }); } finally { setBusy(false); }
  };

  const tpl = s.lyricsInfo?.syllable_template;
  return (
    <div className="panel" data-testid="lyrics-panel">
      <div className="panel-title">Letra y prosodia</div>
      {tpl && tpl.length > 0 && (
        <div className="mb-3" data-testid="syllable-template">
          <div className="label">Plantilla métrica (X = sílaba tónica en tiempo fuerte)</div>
          <ul className="space-y-0.5 font-mono text-xs">
            {tpl.map((t, i) => <li key={i}>Verso {i + 1} · {t.count} sílabas · {t.text_pattern}</li>)}
          </ul>
        </div>
      )}
      <label className="label" htmlFor="lyrics-edit">Letra (un verso por línea)</label>
      <textarea id="lyrics-edit" data-testid="lyrics-edit" className="input min-h-[90px]" value={text} onChange={(e) => a.setRequest({ lyrics: e.target.value })} />
      <div className="mt-1 text-xs text-muted" data-testid="syllable-count">
        {pros ? `${pros.total_syllables} sílabas métricas` : "—"} · {scoreNotes} notas en la melodía
        {pros && pros.total_syllables !== scoreNotes && <b className="text-warn"> (deben coincidir)</b>}
      </div>
      {pros && (
        <div className="mt-2 space-y-1 text-sm" data-testid="prosody-lines">
          {pros.lines.map((ln, i) => (
            <div key={i}>{ln.syllables.map((sy, j) => <span key={j} className={sy.stressed ? "syl-stress" : ""}>{sy.text}{j < ln.syllables.length - 1 ? "·" : ""}</span>)}
              <span className="ml-2 text-[11px] text-muted">({ln.count})</span></div>
          ))}
        </div>
      )}
      {s.request.language !== "es" && <div className="box-warn mt-2">El análisis prosódico del gallego no está implementado: se usan reglas del castellano y el resultado no es fiable.</div>}
      <div className="mt-3 flex flex-wrap gap-2">
        <button className="btn btn-primary" data-testid="btn-fit" disabled={busy || !s.composition || !text.trim()} onClick={() => void fit()}>Encajar letra en la melodía</button>
        <button className="btn" data-testid="btn-suggest" disabled={busy || !s.composition || !s.health?.ai_available} onClick={() => void suggest()}
          title={s.health?.ai_available ? "" : "Requiere la variable ANTHROPIC_API_KEY"}>Sugerir letra con IA</button>
      </div>
      {!s.health?.ai_available && <p className="hint">La IA no está configurada (opcional). Sin ella, escribe tú la letra siguiendo la plantilla.</p>}
      {msg && <div className={`mt-2 ${msg.kind === "ok" ? "box-good" : "box-bad"}`} data-testid="lyrics-msg">{msg.text}</div>}
      {s.prosody && <div className="mt-3"><ValidationPanel v={s.prosody} title="Prosodia" /></div>}
    </div>
  );
}
