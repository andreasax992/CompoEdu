"""Prueba de extremo a extremo: servidor real + navegador real (Chromium/Playwright). Uso: python3 e2e/e2e.py"""
import os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
PORT = int(os.environ.get("E2E_PORT", "8765"))
URL = f"http://127.0.0.1:{PORT}"
SHOTS = Path(os.environ.get("E2E_SHOTS", tempfile.mkdtemp(prefix="compoedu_shots_")))
data = tempfile.mkdtemp(prefix="compoedu_data_")
env = {**os.environ, "COMPOEDU_DATA": data, "PYTHONDONTWRITEBYTECODE": "1"}
env.pop("ANTHROPIC_API_KEY", None)
srv = subprocess.Popen([sys.executable, "-B", "-m", "compoedu", "--port", str(PORT), "--no-browser"], cwd=ROOT / "backend", env=env)
fails: list[str] = []


def check(name, cond, extra=""):
    print(("OK   " if cond else "FALLA"), name, extra)
    if not cond:
        fails.append(name)


try:
    for _ in range(60):
        try:
            urllib.request.urlopen(URL + "/api/health", timeout=1); break
        except Exception:
            time.sleep(0.25)
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        ctx = b.new_context(viewport={"width": 1400, "height": 1000}, accept_downloads=True)
        page = ctx.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(URL)
        expect(page.get_by_text("♪ CompoEdu")).to_be_visible()

        # 1. plantilla curricular + generación
        page.get_by_test_id("sel-level").select_option("1.º de Grado Elemental")
        check("plantilla aplicada", page.get_by_test_id("template-note").is_visible())
        check("la plantilla rellena la consigna", "negras" in page.get_by_test_id("rhythm-directive").input_value())
        page.get_by_test_id("btn-generate").click()
        expect(page.get_by_test_id("validation-badge").first).to_be_visible(timeout=20000)
        check("generación cumple lo obligatorio", "Cumple" in page.get_by_test_id("validation-badge").first.inner_text())
        page.wait_for_selector("[data-testid=score-host] svg", timeout=30000)
        check("partitura dibujada (SVG)", page.locator("[data-testid=score-host] svg").count() >= 1)
        check("indica el origen", "sin IA" in page.get_by_test_id("provenance").inner_text())
        check("interpretación visible", page.get_by_test_id("interp-ok").is_visible() or page.get_by_test_id("interpretation").is_visible())
        page.screenshot(path=str(SHOTS / "01_generada.png"), full_page=True)

        # 2. misma semilla = misma salida
        seed = page.get_by_test_id("seed-tag").inner_text()
        page.get_by_role("button", name="Repetir con la misma semilla").click()
        page.wait_for_timeout(1500)
        check("misma semilla", page.get_by_test_id("seed-tag").inner_text() == seed)

        # 3. reproducción
        page.get_by_test_id("btn-play").click()
        expect(page.get_by_test_id("btn-pause")).to_be_visible(timeout=5000)
        page.wait_for_timeout(1200)
        t = page.get_by_test_id("player-time").inner_text()
        check("el tiempo avanza al reproducir", not t.startswith("0:00 / 0:00") and t.split(" / ")[0] != "0:00", t)
        page.get_by_test_id("btn-stop").click()
        expect(page.get_by_test_id("btn-play")).to_be_visible()

        # 4. edición que rompe un compás -> aviso y bloqueo; deshacer lo arregla
        page.get_by_test_id("ed-measure-1").get_by_role("button").first.click()
        page.get_by_test_id("ed-measure-1").get_by_label("Borrar figura").first.click()
        expect(page.get_by_test_id("render-error")).to_be_visible(timeout=10000)
        check("compás roto se detecta", True)
        check("exportar bloqueado con compás roto", page.get_by_test_id("export-musicxml").is_disabled())
        page.get_by_test_id("btn-undo").click()
        expect(page.get_by_test_id("render-error")).to_have_count(0, timeout=10000)
        check("deshacer restaura", page.get_by_test_id("export-musicxml").is_enabled())

        # 5. edición válida: cambiar una altura se valida de nuevo
        page.get_by_test_id("ed-measure-1").get_by_label("Octava").first.fill("6")
        page.wait_for_timeout(1500)
        check("cambio de altura se revalida", "Incumple" in page.get_by_test_id("validation-badge").first.inner_text(),
              page.get_by_test_id("validation-badge").first.inner_text())
        page.get_by_test_id("btn-undo").click()
        page.wait_for_timeout(1000)

        # 6. exportar MusicXML y MIDI
        with page.expect_download() as d:
            page.get_by_test_id("export-musicxml").click()
        p = Path(d.value.path()); head = p.read_bytes()[:40]
        check("MusicXML descargado", head.startswith(b"<?xml"), d.value.suggested_filename)
        check("el nombre conserva la tilde", d.value.suggested_filename == "Nueva_composición.musicxml", d.value.suggested_filename)
        with page.expect_download() as d:
            page.get_by_test_id("export-midi").click()
        check("MIDI descargado", Path(d.value.path()).read_bytes()[:4] == b"MThd")
        check("solo MP3 queda pendiente", page.get_by_test_id("export-panel").get_by_text("pendiente").count() == 1)
        with page.expect_download(timeout=60000) as d:
            page.get_by_test_id("export-wav").click()
        wav = Path(d.value.path()).read_bytes()
        import struct
        dur = struct.unpack("<I", wav[40:44])[0] / 2 / 44100
        check("WAV válido y con la duración de la partitura", wav[:4] == b"RIFF" and wav[8:12] == b"WAVE" and 8 < dur < 30, f"{dur:.1f}s")
        import array
        samples = array.array("h"); samples.frombytes(wav[44:])
        check("el WAV no está en silencio", max(abs(x) for x in samples[::50]) > 500)
        page.emulate_media(media="print")
        pdf = SHOTS / "partitura.pdf"
        page.pdf(path=str(pdf), format="A4", landscape=True)
        page.emulate_media(media="screen")
        raw = pdf.read_bytes()
        check("PDF de impresión generado", raw[:4] == b"%PDF", f"{len(raw)//1024} KB")
        import re as _re
        pages = len(_re.findall(rb"/Type\s*/Page[^s]", raw))
        check("el PDF tiene una sola página", pages == 1, f"{pages} páginas")
        import subprocess as sp
        txt = sp.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True).stdout if sp.run(["which", "pdftotext"], capture_output=True).returncode == 0 else None
        if txt is not None:
            check("el PDF solo contiene la partitura", "Nueva composici" in txt and "Reproducción" not in txt and "Validación" not in txt, txt[:60].replace("\n", " "))

        # 7. guardar y biblioteca
        page.get_by_test_id("project-name").fill("Mi primera prueba")
        page.get_by_test_id("btn-save").click()
        expect(page.get_by_test_id("toast")).to_contain_text("guardado", ignore_case=True, timeout=5000)
        page.get_by_test_id("tab-library").click()
        expect(page.get_by_test_id("library").get_by_text("Mi primera prueba")).to_be_visible(timeout=5000)
        page.get_by_role("button", name="Abrir").first.click()
        expect(page.get_by_test_id("validation-badge").first).to_be_visible(timeout=15000)
        check("abrir proyecto guardado", page.get_by_test_id("tab-compose").get_attribute("aria-current") == "page")

        # 8. consigna imposible -> mensaje con motivo
        page.get_by_test_id("rhythm-directive").fill("Utilizar exclusivamente negras. Incluir silencios de corchea.")
        page.get_by_test_id("btn-generate").click()
        expect(page.get_by_test_id("gen-error")).to_be_visible(timeout=10000)
        check("consigna imposible se explica", "corchea" in page.get_by_test_id("gen-error").inner_text())

        # 9. consigna no entendida se muestra
        page.get_by_test_id("rhythm-directive").fill("Utilizar exclusivamente negras y blancas. Que suene alegre.")
        page.get_by_test_id("btn-generate").click()
        expect(page.get_by_test_id("unrecognized")).to_be_visible(timeout=15000)
        check("lo no entendido se muestra", "alegre" in page.get_by_test_id("unrecognized").inner_text())

        # 10. música a partir de letra
        page.get_by_test_id("mode-music_from_lyrics").check()
        page.get_by_test_id("rhythm-directive").fill("")
        page.get_by_test_id("lyrics-input").fill("Cantemos todos juntos hoy\nque la luna ya salió")
        page.get_by_test_id("btn-generate").click()
        expect(page.get_by_test_id("lyrics-panel")).to_be_visible(timeout=20000)
        page.wait_for_timeout(1500)
        cnt = page.get_by_test_id("syllable-count").inner_text()
        check("sílabas = notas con la letra", "deben coincidir" not in cnt, cnt)
        check("acento visible", page.locator(".syl-stress").count() > 0)
        page.screenshot(path=str(SHOTS / "02_letra.png"), full_page=True)

        # 11. plantillas
        page.get_by_test_id("tab-curriculum").click()
        expect(page.get_by_test_id("curriculum")).to_be_visible()
        page.get_by_test_id("tab-settings").click()
        check("ajustes muestran lo pendiente", "Pendiente" in page.get_by_test_id("settings").inner_text())
        page.screenshot(path=str(SHOTS / "03_ajustes.png"))

        # 409/422 son respuestas esperadas de esta prueba (compás roto, consigna imposible)
        real = [e for e in errors if not (e.startswith("Failed to load resource") and ("409" in e or "422" in e))]
        check("sin errores de consola/JS", not real, "; ".join(real[:3]))
        b.close()
finally:
    srv.terminate()
    try:
        srv.wait(5)
    except Exception:
        srv.kill()

print("capturas en", SHOTS)
print("RESULTADO:", "TODO OK" if not fails else f"{len(fails)} fallo(s): {fails}")
sys.exit(1 if fails else 0)
