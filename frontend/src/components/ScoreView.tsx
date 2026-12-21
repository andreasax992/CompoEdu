import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { OpenSheetMusicDisplay } from "opensheetmusicdisplay";

export interface ScoreHandle {
  /** Mueve el cursor a la posición (segundos de partitura). */
  seek: (posS: number) => void;
  showCursor: (show: boolean) => void;
  /** Resalta un compás (por número) y lo hace visible. */
  flashMeasure: (number: number) => boolean;
}

interface Props {
  musicxml: string | null;
  zoom: number;
  measureNumbers: number[];
  totalSeconds: number;
  totalWhole: number;
  onStatus?: (s: { rendering: boolean; error: string | null }) => void;
}

const SvgLayer = "score-host";

/** Partitura con OpenSheetMusicDisplay. Los errores de OSMD se muestran, no rompen la aplicación. */
const ScoreView = forwardRef<ScoreHandle, Props>(function ScoreView(
  { musicxml, zoom, measureNumbers, totalSeconds, totalWhole, onStatus },
  ref,
) {
  const holder = useRef<HTMLDivElement>(null);
  const wrap = useRef<HTMLDivElement>(null);
  const osmd = useRef<OpenSheetMusicDisplay | null>(null);
  const stamps = useRef<number[]>([]);
  const cursorIdx = useRef(-1);
  const loadId = useRef(0);
  const flashEl = useRef<HTMLDivElement | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const meta = useRef({ measureNumbers, totalSeconds, totalWhole, zoom });
  meta.current = { measureNumbers, totalSeconds, totalWhole, zoom };

  useEffect(() => {
    onStatus?.({ rendering: busy, error });
  }, [busy, error, onStatus]);

  // (re)carga de la partitura
  useEffect(() => {
    const el = holder.current;
    if (!el) return;
    if (!musicxml) {
      osmd.current?.clear();
      return;
    }
    const id = ++loadId.current;
    setBusy(true);
    (async () => {
      try {
        if (!osmd.current) {
          osmd.current = new OpenSheetMusicDisplay(el, {
            autoResize: true,
            backend: "svg",
            drawTitle: true,
            drawComposer: false,
            drawPartNames: false,
            drawingParameters: "default",
            followCursor: true,
          });
        }
        const o = osmd.current;
        await o.load(musicxml);
        if (id !== loadId.current) return;
        o.zoom = meta.current.zoom;
        o.render();
        // inventario de posiciones del cursor
        const c = o.cursor;
        c.reset();
        const arr: number[] = [];
        const it = c.Iterator;
        while (!it.EndReached) {
          arr.push(it.currentTimeStamp.RealValue);
          it.moveToNext();
        }
        c.reset();
        stamps.current = arr;
        cursorIdx.current = 0;
        c.hide();
        setError(null);
      } catch (e) {
        if (id === loadId.current) setError(`No se pudo dibujar la partitura: ${(e as Error).message ?? String(e)}`);
      } finally {
        if (id === loadId.current) setBusy(false);
      }
    })();
  }, [musicxml]);

  // zoom
  useEffect(() => {
    const o = osmd.current;
    if (!o || !musicxml || error) return;
    try {
      o.zoom = zoom;
      o.render();
    } catch (e) {
      setError(`No se pudo ajustar el zoom: ${(e as Error).message}`);
    }
  }, [zoom]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(
    () => () => {
      loadId.current++;
      try {
        osmd.current?.clear();
      } catch {
        /* nada que limpiar */
      }
    },
    [],
  );

  useImperativeHandle(ref, () => ({
    showCursor(show) {
      const o = osmd.current;
      if (!o || stamps.current.length === 0) return;
      if (show) {
        o.cursor.show();
      } else {
        o.cursor.hide();
      }
    },
    seek(posS) {
      const o = osmd.current;
      const { totalSeconds: ts, totalWhole: tw } = meta.current;
      if (!o || stamps.current.length === 0 || ts <= 0) return;
      const whole = (posS * tw) / ts;
      let idx = 0;
      const arr = stamps.current;
      for (let i = 0; i < arr.length; i++) {
        if (arr[i] <= whole + 1e-6) idx = i;
        else break;
      }
      if (idx === cursorIdx.current) return;
      const c = o.cursor;
      if (idx < cursorIdx.current) {
        c.reset();
        cursorIdx.current = 0;
      }
      while (cursorIdx.current < idx) {
        c.next();
        cursorIdx.current++;
      }
    },
    flashMeasure(number) {
      const o = osmd.current;
      const host = wrap.current;
      if (!o || !host || error) return false;
      const mi = meta.current.measureNumbers.indexOf(number);
      if (mi < 0) return false;
      try {
        const gm = o.GraphicSheet.MeasureList[mi]?.[0];
        if (!gm) return false;
        const box = gm.PositionAndShape;
        const k = 10 * meta.current.zoom;
        const hostRect = host.getBoundingClientRect();
        const svg = holder.current?.querySelector("svg");
        const svgRect = svg?.getBoundingClientRect();
        if (!svgRect) return false;
        flashEl.current?.remove();
        const div = document.createElement("div");
        div.className = "measure-flash";
        div.setAttribute("data-testid", "measure-flash");
        div.style.left = `${svgRect.left - hostRect.left + host.scrollLeft + box.AbsolutePosition.x * k}px`;
        div.style.top = `${svgRect.top - hostRect.top + host.scrollTop + (box.AbsolutePosition.y - 1.5) * k}px`;
        div.style.width = `${box.Size.width * k}px`;
        div.style.height = `${(box.Size.height + 3) * k}px`;
        host.appendChild(div);
        flashEl.current = div;
        div.scrollIntoView({ block: "center", inline: "center", behavior: "smooth" });
        window.setTimeout(() => {
          if (flashEl.current === div) {
            div.style.opacity = "0";
            window.setTimeout(() => div.remove(), 400);
          }
        }, 3500);
        return true;
      } catch {
        return false;
      }
    },
  }));

  return (
    <div className="relative">
      <div
        ref={wrap}
        className="relative overflow-auto rounded-lg border border-line bg-white"
        style={{ minHeight: 220, maxHeight: 520 }}
        data-testid="score-wrap"
      >
        <div ref={holder} className={SvgLayer} data-testid="score-host" />
        {!musicxml && (
          <div className="absolute inset-0 flex items-center justify-center p-6 text-center text-muted">
            Aún no hay partitura. Configura los parámetros y pulsa «Generar».
          </div>
        )}
        {busy && (
          <div className="absolute right-2 top-2 rounded bg-white/90 px-2 py-1 text-[11px] text-muted shadow" role="status">
            Dibujando…
          </div>
        )}
      </div>
      {error && <div className="box-bad mt-2" role="alert">{error}</div>}
    </div>
  );
});

export default ScoreView;
