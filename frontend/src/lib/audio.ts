import type { PlayEvent } from "../api/types";
import type { Click } from "./music";

export interface StartOptions {
  events: PlayEvent[];
  fromS: number;
  toS: number | null;
  rate: number; // 1 = tempo original
  volume: number; // 0..1
  mutedVoices: ReadonlySet<number>;
  soloVoice: number | null;
  clicks: Click[] | null; // null = metrónomo apagado
}


function tone(ctx: BaseAudioContext, out: AudioNode, midi: number, when: number, dur: number, peak: number): void {
  const osc = ctx.createOscillator();
  const g = ctx.createGain();
  osc.type = "triangle";
  osc.frequency.value = 440 * Math.pow(2, (midi - 69) / 12);
  const a = 0.012;
  const d = 0.08;
  const sustain = peak * 0.65;
  const r = Math.min(0.12, dur * 0.4);
  const end = when + dur;
  g.gain.setValueAtTime(0.0001, when);
  g.gain.linearRampToValueAtTime(peak, when + a);
  g.gain.linearRampToValueAtTime(sustain, when + a + d);
  g.gain.setValueAtTime(sustain, Math.max(when + a + d, end - r));
  g.gain.linearRampToValueAtTime(0.0001, end);
  osc.connect(g);
  g.connect(out);
  osc.start(when);
  osc.stop(end + 0.02);
}

function click(ctx: BaseAudioContext, out: AudioNode, when: number, accent: boolean): void {
  const osc = ctx.createOscillator();
  const g = ctx.createGain();
  osc.type = "square";
  osc.frequency.value = accent ? 1500 : 1000;
  g.gain.setValueAtTime(0.0001, when);
  g.gain.linearRampToValueAtTime(accent ? 0.5 : 0.3, when + 0.002);
  g.gain.exponentialRampToValueAtTime(0.0001, when + 0.05);
  osc.connect(g);
  g.connect(out);
  osc.start(when);
  osc.stop(when + 0.06);
}

type State = "stopped" | "playing" | "paused";

/** Motor de audio sintético (osciladores + envolvente ADSR). No hay SoundFont todavía. */
export class Player {
  private ctx: AudioContext | null = null;
  private master: GainNode | null = null;
  private t0 = 0;
  private fromS = 0;
  private rate = 1;
  private pausedAt = 0;
  private endS = 0;
  state: State = "stopped";

  private ensure(): AudioContext {
    if (!this.ctx) {
      const Ctor = window.AudioContext ?? (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      this.ctx = new Ctor();
    }
    return this.ctx;
  }

  start(o: StartOptions): void {
    this.stop();
    const ctx = this.ensure();
    void ctx.resume();
    const master = ctx.createGain();
    master.gain.value = o.volume;
    master.connect(ctx.destination);
    this.master = master;
    this.fromS = o.fromS;
    this.rate = o.rate;
    this.endS = o.toS ?? Number.POSITIVE_INFINITY;
    this.t0 = ctx.currentTime + 0.08;
    this.state = "playing";

    let last = o.fromS;
    for (const ev of o.events) {
      if (ev.midi.length === 0) continue;
      if (ev.start_s < o.fromS - 1e-9) continue;
      if (o.toS !== null && ev.start_s >= o.toS - 1e-9) continue;
      if (o.mutedVoices.has(ev.voice)) continue;
      if (o.soloVoice !== null && o.soloVoice !== ev.voice) continue;
      const when = this.t0 + (ev.start_s - o.fromS) / o.rate;
      const dur = Math.max(0.06, ev.dur_s / o.rate);
      for (const m of ev.midi) tone(ctx, master, m, when, dur, 0.32 / Math.sqrt(ev.midi.length));
      last = Math.max(last, ev.start_s + ev.dur_s);
    }
    if (o.toS === null) this.endS = last;
    if (o.clicks) {
      for (const c of o.clicks) {
        if (c.t < o.fromS - 1e-9 || (o.toS !== null && c.t >= o.toS - 1e-9)) continue;
        click(ctx, master, this.t0 + (c.t - o.fromS) / o.rate, c.accent);
      }
    }
  }

  pause(): void {
    if (this.state !== "playing" || !this.ctx) return;
    this.pausedAt = this.position();
    void this.ctx.suspend();
    this.state = "paused";
  }

  resume(): void {
    if (this.state !== "paused" || !this.ctx) return;
    void this.ctx.resume();
    this.state = "playing";
  }

  stop(): void {
    if (this.master) {
      try {
        this.master.disconnect();
      } catch {
        /* ya desconectado */
      }
      this.master = null;
    }
    if (this.ctx && this.ctx.state === "suspended") void this.ctx.resume();
    this.state = "stopped";
  }

  setVolume(v: number): void {
    if (this.master) this.master.gain.value = v;
  }

  /** Posición actual en segundos de partitura (independiente del tempo elegido). */
  position(): number {
    if (this.state === "paused") return this.pausedAt;
    if (this.state !== "playing" || !this.ctx) return this.fromS;
    return Math.max(this.fromS, this.fromS + (this.ctx.currentTime - this.t0) * this.rate);
  }

  get finished(): boolean {
    return this.state === "playing" && this.position() >= this.endS + 0.15;
  }
}

/** Renderiza la partitura a WAV (16 bits, mono, 44,1 kHz) con el mismo sintetizador, sin tiempo real. */
export async function renderWav(events: PlayEvent[], totalSeconds: number, clicks: Click[] | null, volume = 0.8): Promise<Blob> {
  const rate = 44100;
  const length = Math.ceil((totalSeconds + 1.2) * rate);
  const ctx = new OfflineAudioContext(1, length, rate);
  const master = ctx.createGain();
  master.gain.value = volume;
  master.connect(ctx.destination);
  for (const ev of events) {
    if (ev.midi.length === 0) continue;
    for (const m of ev.midi) tone(ctx, master, m, ev.start_s, Math.max(0.06, ev.dur_s), 0.32 / Math.sqrt(ev.midi.length));
  }
  if (clicks) for (const c of clicks) click(ctx, master, c.t, c.accent);
  const data = (await ctx.startRendering()).getChannelData(0);
  const buf = new ArrayBuffer(44 + data.length * 2);
  const v = new DataView(buf);
  const str = (o: number, t: string) => { for (let i = 0; i < t.length; i++) v.setUint8(o + i, t.charCodeAt(i)); };
  str(0, "RIFF"); v.setUint32(4, 36 + data.length * 2, true); str(8, "WAVE"); str(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true);
  v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); str(36, "data"); v.setUint32(40, data.length * 2, true);
  for (let i = 0; i < data.length; i++) v.setInt16(44 + i * 2, Math.max(-1, Math.min(1, data[i])) * 0x7fff, true);
  return new Blob([buf], { type: "audio/wav" });
}
