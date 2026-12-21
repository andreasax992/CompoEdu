import { useApp, type Tab } from "./state/store";
import ComposePage from "./pages/ComposePage";
import LibraryPage from "./pages/LibraryPage";
import CurriculumPage from "./pages/CurriculumPage";
import SettingsPage from "./pages/SettingsPage";

const TABS: { id: Tab; label: string }[] = [
  { id: "compose", label: "Composición" },
  { id: "library", label: "Biblioteca" },
  { id: "curriculum", label: "Configuración curricular" },
  { id: "settings", label: "Ajustes" },
];

export default function App() {
  const { s, a } = useApp();
  return (
    <div className="min-h-full">
      <header className="bg-header text-white">
        <div className="mx-auto flex max-w-[1500px] flex-wrap items-center gap-4 px-4 py-3">
          <div className="text-lg font-bold tracking-tight">♪ CompoEdu</div>
          <nav className="flex gap-1" aria-label="Secciones">
            {TABS.map((t) => (
              <button
                key={t.id}
                data-testid={`tab-${t.id}`}
                onClick={() => a.set({ tab: t.id })}
                aria-current={s.tab === t.id ? "page" : undefined}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold ${s.tab === t.id ? "bg-white text-header" : "text-white/80 hover:bg-white/10"}`}
              >
                {t.label}
              </button>
            ))}
          </nav>
          <div className="ml-auto text-[11px] text-white/70">
            {s.health ? `v${s.health.version} · ${s.health.ai_available ? "IA activa" : "Generador determinista (sin IA)"}` : ""}
          </div>
        </div>
      </header>
      {s.healthError && (
        <div className="mx-auto max-w-[1500px] px-4 pt-3">
          <div className="box-bad" role="alert">{s.healthError}</div>
        </div>
      )}
      <main className="mx-auto max-w-[1500px] px-4 py-4">
        {s.tab === "compose" && <ComposePage />}
        {s.tab === "library" && <LibraryPage />}
        {s.tab === "curriculum" && <CurriculumPage />}
        {s.tab === "settings" && <SettingsPage />}
      </main>
      {s.toast && (
        <div
          role="status"
          data-testid="toast"
          className={`fixed bottom-4 right-4 z-50 max-w-sm rounded-lg px-4 py-3 text-xs font-semibold text-white shadow-lg ${s.toast.kind === "ok" ? "bg-good" : "bg-bad"}`}
        >
          {s.toast.text}
        </div>
      )}
    </div>
  );
}
