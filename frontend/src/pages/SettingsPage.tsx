import { useApp } from "../state/store";

export default function SettingsPage() {
  const { s, a } = useApp();
  const clear = () => { try { localStorage.removeItem("compoedu.draft.v1"); } catch { /* sin almacenamiento */ } a.newComposition(); a.toast("ok", "Borrador local eliminado."); };
  return (
    <div className="panel max-w-3xl space-y-4" data-testid="settings">
      <div className="panel-title">Ajustes y estado</div>
      <table className="text-xs"><tbody>
        <tr><td className="pr-4 font-semibold">Versión</td><td>{s.health?.version ?? "—"}</td></tr>
        <tr><td className="pr-4 font-semibold">Servidor</td><td>{s.health ? "conectado" : s.healthError ?? "…"}</td></tr>
        <tr><td className="pr-4 font-semibold">IA para letras</td><td>{s.health?.ai_available ? "activa (ANTHROPIC_API_KEY detectada)" : "no configurada (opcional)"}</td></tr>
      </tbody></table>
      <div className="box-info">Para activar la IA, define la variable de entorno <code>ANTHROPIC_API_KEY</code> antes de iniciar CompoEdu. Toda letra propuesta se vuelve a validar (sílabas y acentos) antes de mostrarse. Esta vía no se ha probado todavía con la API real.</div>
      <div>
        <div className="mb-1 text-sm font-semibold">Qué hay y qué falta</div>
        <ul className="ml-4 list-disc text-xs text-slate-700">
          <li><b>Funciona:</b> generación determinista con restricciones de ritmo y melodía, validación independiente, prosodia en castellano, edición manual, reproducción, MusicXML/MXL/MIDI/WAV/PDF (impresión), proyectos con versiones.</li>
          <li><b>Pendiente:</b> exportar MP3; PDF y WAV con calidad profesional (hoy: el PDF es la impresión del navegador y el WAV usa el sintetizador básico); SoundFonts; más de una voz; armonía y cifrado; prosodia del gallego; regeneración selectiva de compases.</li>
          <li><b>Sin verificar:</b> apertura de los MusicXML en Sibelius.</li>
        </ul>
      </div>
      <button className="btn" onClick={clear}>Borrar el borrador local del navegador</button>
    </div>
  );
}
