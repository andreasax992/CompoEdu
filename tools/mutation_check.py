"""Comprobación por mutaciones: ¿detectan las pruebas un fallo introducido a propósito?

Para cada mutante se sustituye un fragmento de código, se ejecutan las pruebas y se restaura el
archivo. «MUERTO» = alguna prueba falló (bien). «SOBREVIVE» = todas pasaron: o falta una prueba,
o el cambio era equivalente (código redundante). Cada superviviente exige una decisión consciente.

Uso:  python tools/mutation_check.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
PKG = BACKEND / "compoedu"

# (archivo relativo a compoedu/, original, reemplazo, descripción)
MUTANTS = [
    # --- validador rítmico ---
    ("validation/rhythm.py", "level < onset_level", "level <= onset_level", "síncopa con <= en vez de <"),
    ("validation/rhythm.py", "if s.is_rest or s.has_tuplet:", "if s.is_rest:", "no exentar grupos especiales de la síncopa"),
    ("validation/rhythm.py", "e.duration.dots > rules.max_dots", "e.duration.dots >= rules.max_dots", "puntillos: > por >="),
    ("model/timeline.py", "if index == 0 and m.actual_length is not None:", "if False:", "ignorar el desplazamiento de la anacrusa"),
    ("model/timeline.py", "if onset < g < end:", "if onset <= g <= end:", "pulsos inclusivos en los extremos"),
    # --- intervalos ---
    ("model/interval.py", "3: 4,", "3: 3,", "referencia de la 3.ª mayor mal"),
    ("model/interval.py", "diff = (asm - 12 * octaves) - _REF_SEMITONES[simple]", "diff = asm - _REF_SEMITONES[simple]", "no restar las octavas de los compuestos"),
    ("model/interval.py", "return self.generic <= 2", "return self.generic <= 3", "conjunto hasta la 3.ª"),
    # --- validador melódico ---
    ("validation/melody.py", "p.midi < rules.range_low.midi", "p.midi <= rules.range_low.midi", "ámbito grave exclusivo"),
    ("validation/melody.py", "p.midi > rules.range_high.midi", "p.midi >= rules.range_high.midi", "ámbito agudo exclusivo"),
    ("validation/melody.py", "key = part.key_signature_at(n.measure_index)\n            if key is None:",
     "key = part.key_signature_at(0)\n            if key is None:", "usar siempre la armadura del primer compás"),
    ("validation/melody.py", "iv.generic > rules.max_generic_interval", "iv.generic >= rules.max_generic_interval", "salto máximo exclusivo"),
    ("validation/melody.py", "if ratio < rules.min_stepwise_ratio:", "if ratio <= rules.min_stepwise_ratio:", "proporción: < por <="),
    ("validation/melody.py", "iv.direction < 0", "iv.direction <= 0", "la repetición viola «solo ascendente»"),
    ("validation/melody.py", "iv.direction == 0:", "iv.direction != 0:", "repetición invertida"),
    ("validation/melody.py", "iv.name not in rules.allowed_intervals", "iv.name in rules.allowed_intervals", "intervalos permitidos invertido"),
    ("validation/melody.py", "degree not in rules.allowed_degrees", "degree in rules.allowed_degrees", "grados permitidos invertido"),
    ("validation/melody.py", "rules.allow_chromatic is False", "rules.allow_chromatic is True", "cromatismo invertido"),
    ("validation/melody.py", '("inicial", line[0],', '("inicial", line[1],', "nota inicial = segunda nota"),
    ("validation/melody.py", '("final", line[-1],', '("final", line[-2],', "nota final = penúltima"),
    # --- restricciones ---
    ("constraints/melody.py", "lambda v: max(v, key=lambda p: p.midi)", "lambda v: min(v, key=lambda p: p.midi)", "fusión de ámbito: límite grave mal"),
    ("constraints/rhythm.py", "max_dots=min(dots) if dots else None", "max_dots=max(dots) if dots else None", "fusión de puntillos: el mayor"),
    # --- exportador e importador MusicXML ---
    ("musicxml/writer.py", "v = length * 4 * divisions", "v = length * 2 * divisions", "duraciones a la mitad"),
    ("musicxml/writer.py", '_sub(p, "alter", pitch.alter)', '_sub(p, "alter", -pitch.alter)', "alteración con el signo cambiado"),
    ("musicxml/writer.py", '_sub(n, "tie", type="start")', '_sub(n, "tie", type="stop")', "ligadura de inicio escrita como fin"),
    ("musicxml/writer.py", '_sub(tm, "actual-notes", t.actual)', '_sub(tm, "actual-notes", t.normal)', "grupo especial al revés"),
    ("musicxml/writer.py", "part.instrument.midi_program + 1", "part.instrument.midi_program", "programa MIDI sin pasar a base 1"),
    ("musicxml/writer.py", "if n < len(voices) - 1:", "if n < len(voices):", "backup de más tras la última voz"),
    ("musicxml/writer.py", "for _ in range(e.duration.dots):", "for _ in range(0):", "puntillos sin escribir"),
    ("musicxml/writer.py", "if idx > 0:\n            _sub(n, \"chord\")", "if idx > 1:\n            _sub(n, \"chord\")", "acorde: segunda nota sin <chord/>"),
    ("musicxml/writer.py", 'me.set("implicit", "yes")', 'me.set("implicit", "no")', "anacrusa no marcada como implícita"),
    ("musicxml/writer.py", "comp.tempo.bpm * comp.tempo.beat.value * 4", "comp.tempo.bpm * comp.tempo.beat.value", "tempo de sonido sin convertir a negras"),
    ("musicxml/writer.py", '_sub(k, "fifths", key.fifths)', '_sub(k, "fifths", -key.fifths)', "armadura con el signo cambiado"),
    ("musicxml/writer.py", "d = math.lcm(d, (e.length * 4).denominator)", "d = max(d, (e.length * 4).denominator)", "divisions: máximo en vez de mcm"),
    ("musicxml/writer.py", "if issues:\n        shown", "if False:\n        shown", "exportar aunque la integridad esté rota"),
    ("musicxml/reader.py", "if d.value != expected:", "if False:", "no comprobar la coherencia de <duration>"),
    ("musicxml/reader.py", '_int(sp.find("midi-instrument/midi-program"), "midi-program") - 1', '_int(sp.find("midi-instrument/midi-program"), "midi-program")', "importar programa MIDI sin restar 1"),
    # --- validador prosódico, letra, MIDI, generador y API ---
    ("validation/prosody.py", "if ev.lyric.stress and level == 3:", "if ev.lyric.stress and level == 2:", "tónica en nivel débil: umbral mal"),
    ("validation/prosody.py", "and not ts.is_compound and not ts.is_additive:", "and not ts.is_compound:", "aviso de tiempo débil en compás aditivo"),
    ("lyrics/fit.py", "if len(units) != len(slots):", "if len(units) > len(slots):", "aceptar letra más corta que la melodía"),
    ("midi/writer.py", "v = Fraction(t) * 4 * PPQ", "v = Fraction(t) * 2 * PPQ", "ticks MIDI a la mitad"),
    ("generator/engine.py", "if best is None or score < best[0]:", "if best is None or score > best[0]:", "quedarse con la peor propuesta"),
    ("generator/engine.py", "if e.definitive:", "if False:", "reintentar lo definitivamente imposible"),
    ("api/app.py", "if issues:\n            raise _err(409", "if False:\n            raise _err(409", "exportar una composición no íntegra"),
    ("api/app.py", "if req.mode == \"music_from_lyrics\" and not text:", "if False:", "música desde letra sin letra"),
    ("api/storage.py", "COALESCE(MAX(version),0)+1", "COALESCE(MAX(version),0)", "numeración de versiones repetida"),
    ("api/curriculum.py", "full[3] = 16", "full[3] = 8", "curso completo con los mismos compases"),
    # --- intérpretes ---
    ("constraints/melody_parser.py", "_PREDOMINANT_RATIO = Fraction(2, 3)", "_PREDOMINANT_RATIO = Fraction(3, 4)", "umbral de predominio"),
    ("constraints/melody_parser.py", "({_NOTE})(?![a-z0-9#]){not_article}", "({_NOTE})\\b{not_article}", "volver al «\\b» que perdía el sostenido"),
    ("constraints/parser.py", "negative = bool(_NEGATION_RE.search(clause))", "negative = False", "ignorar las negaciones rítmicas"),
]


def run_tests() -> bool:
    # Sin bytecode: un mutante del mismo tamaño que el original, escrito en el mismo segundo, haría que Python
    # reutilizase un .pyc obsoleto y los resultados serían falsos (en ambos sentidos).
    for cache in BACKEND.rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"],
                       cwd=BACKEND, capture_output=True, text=True, env=env)
    return r.returncode == 0


def main() -> int:
    if not run_tests():
        print("Las pruebas ya fallan sin mutar: corrige eso primero.")
        return 2
    survivors, skipped = [], []
    for rel, old, new, desc in MUTANTS:
        path = PKG / rel
        original = path.read_text(encoding="utf8")
        if old not in original:
            skipped.append(desc)
            print(f"  OMITIDO    {desc}  (el fragmento ya no existe)")
            continue
        try:
            path.write_text(original.replace(old, new, 1), encoding="utf8")
            killed = not run_tests()
        finally:
            path.write_text(original, encoding="utf8")
        print(f"  {'MUERTO   ' if killed else 'SOBREVIVE'}  {desc}")
        if not killed:
            survivors.append(desc)
    assert run_tests(), "Tras restaurar, las pruebas deberían pasar"
    total = len(MUTANTS) - len(skipped)
    print(f"\n{total - len(survivors)}/{total} mutantes detectados; sobreviven {len(survivors)}; omitidos {len(skipped)}.")
    return 1 if survivors else 0


if __name__ == "__main__":
    raise SystemExit(main())
