import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from "react";
import type { CompositionJson, PlayInfo } from "../api/types";
import { Player } from "../lib/audio";
import { metronomeClicks } from "../lib/music";
import type { ScoreHandle } from "./ScoreView";

interface Props {
  comp: CompositionJson;
  play: PlayInfo;
  score: RefObject<ScoreHandle>;
  disabled?: boolean;
}

/** Reproducción de la partitura con sintetizador básico (sin SoundFont todavía). */
export default function PlayerBar({ comp, play, score, disabled }: Props) {
  const player = useRef(new Player());
  const raf = useRef(0);
  const [state, setState] = useState<"stopped" | "playing" | "paused">("stopped");
  const [pos, setPos] = useState(0);
  const [tempoPct, setTempoPct] = useState(100);
  const [volume, setVolume] = useState(0.8);
  const [metro, setMetro] = useState(false);
  const [fromM, setFromM] = useState<number | "all">("all");
  const [toM, setToM] = useState<number | "all">("all");

  const measures = comp.parts[0]?.measures ?? [];
  const starts = play.measure_starts_s;
  const clicks = useMemo(() => metronomeClicks(comp, starts, play.total_seconds), [comp, starts, play.total_seconds]);

  const range = useCallback((): { from: number; to: number | null } => {
    const from = fromM === "all" ? 0 : starts[String(fromM)] ?? 0;
    let to: number | null = null;
    if (toM !== "all") {
      const idx = measures.findIndex((m) => m.number === toM);
      const next = idx >= 0 ? measures[idx + 1] : undefined;
      to = next ? starts[String(next.number)] ?? null : play.total_seconds;
    }
    return { from, to };
  }, [fromM, toM, starts, measures, play.total_seconds]);

  const tick = useCallback(() => {
    const p = player.current;
    setPos(p.position());
    score.current?.seek(p.position());
    if (p.finished) {
      p.stop();
      setState("stopped");
      score.current?.showCursor(false);
      return;
    }
    raf.current = requestAnimationFrame(tick);
  }, [score]);

  const start = () => {
    const { from, to } = range();
    player.current.start({
      events: play.events, fromS: from, toS: to, rate: tempoPct / 100, volume,
      mutedVoices: new Set(), soloVoice: null, clicks: metro ? clicks : null,
    });
    setState("playing");
    score.current?.showCursor(true);
    cancelAnimationFrame(raf.current);
    raf.current = requestAnimationFrame(tick);
  };
  const pause = () => {
    player.current.pause();
    setState("paused");
    cancelAnimationFrame(raf.current);
  };
  const resume = () => {
    player.current.resume();
    setState("playing");
    raf.current = requestAnimationFrame(tick);
  };
  const stop = useCallback(() => {
    cancelAnimationFrame(raf.current);
    player.current.stop();
    setState("stopped");
    setPos(0);
    score.current?.showCursor(false);
  }, [score]);

  // si cambia la partitura (edición, nueva generación) se detiene la reproducción
  useEffect(() => { stop(); }, [play, stop]);
  useEffect(() => () => { cancelAnimationFrame(raf.current); player.current.stop(); }, []);
  useEffect(() => { player.current.setVolume(volume); }, [volume]);

  const total = play.total_seconds;
  const fmt = (t: number) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;
  const opts = measures.map((m) => <option key={m.number} value={m.number}>{m.number === 0 ? "Anacrusa" : `Compás ${m.number}`}</option>);

  return (
    <div className="panel" data-testid="player">
      <div className="panel-title">Reproducción</div>
      <div className="flex flex-wrap items-center gap-2">
        {state === "stopped" && <button className="btn btn-primary" data-testid="btn-play" onClick={start} disabled={disabled || play.events.length === 0}>▶ Reproducir</button>}
        {state === "playing" && <button className="btn btn-primary" data-testid="btn-pause" onClick={pause}>⏸ Pausa</button>}
        {state === "paused" && <button className="btn btn-primary" onClick={resume}>▶ Continuar</button>}
        <button className="btn" data-testid="btn-stop" onClick={stop} disabled={state === "stopped"}>■ Parar</button>
        <span className="text-xs tabular-nums text-muted" data-testid="player-time">{fmt(pos)} / {fmt(total)}</span>
      </div>
      <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">
        <label className="text-xs">Tempo: {tempoPct} %
          <input type="range" min={40} max={160} step={5} value={tempoPct} className="w-full"
            aria-label="Tempo de reproducción" onChange={(e) => setTempoPct(Number(e.target.value))} disabled={state !== "stopped"} />
        </label>
        <label className="text-xs">Volumen
          <input type="range" min={0} max={1} step={0.05} value={volume} className="w-full" aria-label="Volumen" onChange={(e) => setVolume(Number(e.target.value))} />
        </label>
        <label className="text-xs">Desde
          <select className="input" value={fromM} onChange={(e) => setFromM(e.target.value === "all" ? "all" : Number(e.target.value))} disabled={state !== "stopped"}>
            <option value="all">Principio</option>{opts}
          </select>
        </label>
        <label className="text-xs">Hasta (incluido)
          <select className="input" value={toM} onChange={(e) => setToM(e.target.value === "all" ? "all" : Number(e.target.value))} disabled={state !== "stopped"}>
            <option value="all">Final</option>{opts}
          </select>
        </label>
      </div>
      <label className="mt-3 flex items-center gap-2 text-xs">
        <input type="checkbox" checked={metro} onChange={(e) => setMetro(e.target.checked)} disabled={state !== "stopped"} /> Metrónomo
      </label>
      <p className="hint">Sonido de sintetizador básico; todavía no hay SoundFonts. El cursor de la partitura sigue la reproducción.</p>
    </div>
  );
}
