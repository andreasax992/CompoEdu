import { useRef, useState } from "react";
import { api } from "../api/client";
import ScoreView, { type ScoreHandle } from "../components/ScoreView";
import PlayerBar from "../components/Player";
import Editor from "../components/Editor";
import { ExportPanel, InterpretationPanel, LyricsPanel, ValidationPanel } from "../components/Panels";
import { FORMS, KEYS, LEVELS, MELODY_EXAMPLES, METERS, MODES, RHYTHM_EXAMPLES, TERMS, VOICE_OPTIONS } from "../lib/options";
import { fadd, frac, measureCapacity } from "../lib/music";
import { useApp } from "../state/store";

const PROV = { generador: "Generado por el generador determinista (sin IA)", editado: "Editado a mano", cargado: "Cargado (proyecto o archivo importado)" };

function Field({ label, id, children, hint }: { label: string; id: string; children: React.ReactNode; hint?: string }) {
  return <div><label className="label" htmlFor={id}>{label}</label>{children}{hint && <p className="hint">{hint}</p>}</div>;
}

function append(text: string, add: string) {
  const t = text.trim();
  return t ? `${t} ${add}` : add;
}

export default function ComposePage() {
  const { s, a } = useApp();
  const r = s.request;
  const score = useRef<ScoreHandle>(null);
  const [zoom, setZoom] = useState(0.8);
  const [importMsg, setImportMsg] = useState<string[]>([]);
  const comp = s.composition;
  const measures = comp?.parts[0]?.measures ?? [];
  const totalWhole = comp ? measures.reduce((acc, _m, i) => fadd(acc, measureCapacity(comp, i)), frac(0)) : frac(0);
  const noteCount = measures.reduce((n, m) => n + (m.voices["1"] ?? []).filter((e) => e.type === "note").length, 0);
  const needsLyrics = r.mode === "music_from_lyrics";
  const needsMusic = r.mode === "lyrics_from_music";

  const importFile = async (f: File | undefined) => {
    if (!f) return;
    try {
      const res = await api.importFile(f);
      a.setRequest({ composition: res.composition, title: res.composition.title || r.title });
      a.edit(res.composition);
      a.set({ past: [], future: [], provenance: "cargado", genOk: null, messages: [], lyricsInfo: null });
      setImportMsg(res.warnings);
      a.toast("ok", `Importado «${f.name}»`);
    } catch (e) { a.toast("error", (e as Error).message); }
  };

  const generate = (same = false) => void a.generate(same);

  return (
    <div className="grid gap-4 lg:grid-cols-[400px_1fr]">
      {/* ---------------- formulario ---------------- */}
      <section className="space-y-4" aria-label="Parámetros">
        <div className="panel space-y-3">
          <div className="panel-title">Modo de trabajo</div>
          <div className="space-y-1">
            {MODES.map((m) => (
              <label key={m.value} className="flex cursor-pointer items-start gap-2 rounded-md border border-line p-2 text-xs hover:bg-slate-50">
                <input type="radio" name="mode" data-testid={`mode-${m.value}`} checked={r.mode === m.value} onChange={() => a.setRequest({ mode: m.value })} />
                <span><b>{m.label}</b><br /><span className="text-muted">{m.hint}</span></span>
              </label>
            ))}
          </div>
          {needsMusic && (
            <div>
              <label className="btn cursor-pointer" data-testid="import-label">Importar partitura (MusicXML / MXL)
                <input type="file" accept=".musicxml,.xml,.mxl" className="hidden" data-testid="import-file" onChange={(e) => void importFile(e.target.files?.[0])} />
              </label>
              {importMsg.map((w) => <div key={w} className="box-warn mt-1">{w}</div>)}
            </div>
          )}
        </div>

        <div className="panel space-y-3">
          <div className="panel-title">Nivel y curso</div>
          <div className="grid grid-cols-1 gap-3">
            <Field label="Nivel" id="level">
              <select id="level" data-testid="sel-level" className="input" value={r.level} onChange={(e) => a.applyTemplate(e.target.value, r.term)}>{LEVELS.map((l) => <option key={l}>{l}</option>)}</select>
            </Field>
            <Field label="Periodo" id="term">
              <select id="term" data-testid="sel-term" className="input" value={r.term} onChange={(e) => a.applyTemplate(r.level, e.target.value)}>{TERMS.map((l) => <option key={l}>{l}</option>)}</select>
            </Field>
          </div>
          {s.templateNote && <div className="box-info" data-testid="template-note">{s.templateNote}. Puedes cambiar cualquier valor.</div>}
        </div>

        <div className="panel space-y-3">
          <div className="panel-title">Parámetros musicales</div>
          <Field label="Título" id="title"><input id="title" className="input" value={r.title} onChange={(e) => a.setRequest({ title: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Compás" id="meter"><select id="meter" data-testid="sel-meter" className="input" value={r.meter} onChange={(e) => a.setRequest({ meter: e.target.value })}>{(METERS.includes(r.meter) ? METERS : [r.meter, ...METERS]).map((m) => <option key={m}>{m}</option>)}</select></Field>
            <Field label="Tonalidad" id="key"><select id="key" data-testid="sel-key" className="input" value={r.key} onChange={(e) => a.setRequest({ key: e.target.value })}>{(KEYS.includes(r.key) ? KEYS : [r.key, ...KEYS]).map((k) => <option key={k}>{k}</option>)}</select></Field>
            <Field label="Tempo (negras/min)" id="bpm"><input id="bpm" type="number" min={30} max={240} className="input" value={r.tempo_bpm} onChange={(e) => a.setRequest({ tempo_bpm: Number(e.target.value) })} /></Field>
            <Field label="Compases" id="bars"><input id="bars" data-testid="in-bars" type="number" min={1} max={64} className="input" value={r.bars} onChange={(e) => a.setRequest({ bars: Number(e.target.value) })} disabled={needsLyrics} /></Field>
            <Field label="Forma" id="form"><select id="form" className="input" value={r.form} onChange={(e) => a.setRequest({ form: e.target.value })}>{FORMS.map((f) => <option key={f}>{f}</option>)}</select></Field>
            <Field label="Voces" id="voices"><select id="voices" className="input" value={r.voices} onChange={(e) => a.setRequest({ voices: e.target.value })}>{VOICE_OPTIONS.map((v) => <option key={v.value} value={v.value} disabled={!v.enabled}>{v.value}{v.enabled ? "" : " (pendiente)"}</option>)}</select></Field>
            <Field label="Nota más grave" id="lo"><input id="lo" className="input" placeholder="Do4" value={r.range_low ?? ""} onChange={(e) => a.setRequest({ range_low: e.target.value || null })} /></Field>
            <Field label="Nota más aguda" id="hi"><input id="hi" className="input" placeholder="Sol4" value={r.range_high ?? ""} onChange={(e) => a.setRequest({ range_high: e.target.value || null })} /></Field>
          </div>
          <Field label="Idioma de la letra" id="lang">
            <select id="lang" className="input" value={r.language} onChange={(e) => a.setRequest({ language: e.target.value as "es" | "gl" | "es+gl" })}>
              <option value="es">Castellano</option><option value="gl">Gallego (prosodia pendiente)</option><option value="es+gl">Bilingüe (prosodia pendiente)</option>
            </select>
          </Field>
        </div>

        <div className="panel space-y-3">
          <div className="panel-title">Consignas</div>
          <Field label="Ritmo" id="rhy" hint="Frases como: «Utilizar exclusivamente negras, blancas y corcheas. No utilizar síncopas.»">
            <textarea id="rhy" data-testid="rhythm-directive" className="input min-h-[70px]" value={r.rhythm_directive} onChange={(e) => a.setRequest({ rhythm_directive: e.target.value })} />
            <div className="mt-1 flex flex-wrap gap-1">{RHYTHM_EXAMPLES.map((x) => <button key={x} className="chip" onClick={() => a.setRequest({ rhythm_directive: append(r.rhythm_directive, x) })}>+ {x}</button>)}</div>
          </Field>
          <Field label="Melodía" id="mel" hint="Frases como: «Empezar y terminar en la tónica. Intervalos de 2.ª y 3.ª. Sin cromatismos.»">
            <textarea id="mel" data-testid="melody-directive" className="input min-h-[70px]" value={r.melody_directive} onChange={(e) => a.setRequest({ melody_directive: e.target.value })} />
            <div className="mt-1 flex flex-wrap gap-1">{MELODY_EXAMPLES.map((x) => <button key={x} className="chip" onClick={() => a.setRequest({ melody_directive: append(r.melody_directive, x) })}>+ {x}</button>)}</div>
          </Field>
        </div>

        {(needsLyrics || r.mode === "both") && (
          <div className="panel space-y-3">
            <div className="panel-title">{needsLyrics ? "Letra de partida" : "Letra (opcional)"}</div>
            <textarea data-testid="lyrics-input" aria-label="Letra" className="input min-h-[90px]" placeholder="Un verso por línea" value={r.lyrics} onChange={(e) => a.setRequest({ lyrics: e.target.value })} />
            {s.health?.ai_available && <Field label="Tema para la IA (opcional)" id="prompt"><input id="prompt" className="input" value={r.prompt} onChange={(e) => a.setRequest({ prompt: e.target.value })} /></Field>}
          </div>
        )}

        <div className="panel space-y-2">
          <Field label="Semilla (vacía = aleatoria; la misma semilla repite el resultado)" id="seed">
            <input id="seed" type="number" className="input" value={r.seed ?? ""} onChange={(e) => a.setRequest({ seed: e.target.value === "" ? null : Number(e.target.value) })} />
          </Field>
          <button className="btn btn-primary w-full !py-3 !text-sm" data-testid="btn-generate" disabled={s.generating || (needsMusic && !r.composition && !comp)} onClick={() => generate(false)}>
            {s.generating ? "Generando…" : needsMusic ? "Generar letra" : "Generar"}
          </button>
          {needsMusic && !comp && <p className="hint">Importa antes una partitura.</p>}
          {s.genError && (
            <div className="box-bad" role="alert" data-testid="gen-error">
              <b>{s.genError.message}</b>
              {s.genError.conflicts.length > 0 && <ul className="ml-4 list-disc">{s.genError.conflicts.map((c) => <li key={c}>{c}</li>)}</ul>}
            </div>
          )}
        </div>
      </section>

      {/* ---------------- resultados ---------------- */}
      <section className="min-w-0 space-y-4" aria-label="Resultado">
        <div className="panel">
          <div className="panel-title">
            Partitura
            <span className="ml-auto flex items-center gap-2 text-xs font-normal">
              {s.provenance && <span className="tag" data-testid="provenance">{PROV[s.provenance]}</span>}
              {s.seed !== null && <span className="tag" data-testid="seed-tag">semilla {s.seed}</span>}
              <label>Zoom <input type="range" min={0.4} max={1.4} step={0.1} value={zoom} onChange={(e) => setZoom(Number(e.target.value))} aria-label="Zoom de la partitura" /></label>
            </span>
          </div>
          <ScoreView ref={score} musicxml={s.musicxml} zoom={zoom} measureNumbers={measures.map((m) => m.number)}
            totalSeconds={s.play?.total_seconds ?? 0} totalWhole={totalWhole[0] / totalWhole[1]} />
          {s.renderError && <div className="box-bad mt-2" role="alert" data-testid="render-error">{s.renderError}</div>}
          {comp && (
            <div className="mt-3 flex flex-wrap gap-2">
              <button className="btn" data-testid="btn-regenerate" disabled={s.generating || needsMusic} onClick={() => generate(false)}>Regenerar (otra semilla)</button>
              <button className="btn" disabled={s.generating || needsMusic || s.seed === null} onClick={() => generate(true)}>Repetir con la misma semilla</button>
              <button className="btn ml-auto" onClick={a.newComposition}>Nueva composición</button>
            </div>
          )}
        </div>

        {s.messages.length > 0 && <div className="box-info" data-testid="messages"><ul className="ml-4 list-disc">{s.messages.map((m, i) => <li key={i}>{m}</li>)}</ul></div>}
        {s.interpretation && <div className="panel"><div className="panel-title">Qué ha entendido CompoEdu de tus consignas</div><InterpretationPanel i={s.interpretation} /></div>}
        {s.validation && <div className="panel"><ValidationPanel v={s.validation} score={score} title="Validación independiente" />{s.refreshing && <p className="hint">Recalculando…</p>}</div>}

        {comp && s.play && <PlayerBar comp={comp} play={s.play} score={score} disabled={!!s.renderError} />}
        {comp && <LyricsPanel scoreNotes={noteCount} />}
        {comp && <Editor comp={comp} />}
        {comp && <ExportPanel />}
        {comp && <SavePanel />}
      </section>
    </div>
  );
}

function SavePanel() {
  const { s, a } = useApp();
  const [name, setName] = useState(s.projectName || s.request.title);
  const [label, setLabel] = useState("");
  return (
    <div className="panel" data-testid="save-panel">
      <div className="panel-title">Guardar proyecto</div>
      <div className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
        <input aria-label="Nombre del proyecto" data-testid="project-name" className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Nombre del proyecto" />
        <input aria-label="Nota de la versión" className="input" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Nota de la versión (opcional)" />
        <button className="btn btn-primary" data-testid="btn-save" onClick={() => void a.saveProject(name.trim() || "Sin título", label, false)}>{s.projectId === null ? "Guardar" : "Guardar nueva versión"}</button>
      </div>
      <p className="hint">{s.projectId === null ? "Se guarda en este ordenador (base de datos local) con historial de versiones." : `Proyecto n.º ${s.projectId}: cada guardado crea una versión que podrás recuperar en la Biblioteca.`}</p>
    </div>
  );
}
