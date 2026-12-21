"""Genera los archivos de prueba para abrir en Sibelius (docs/sibelius_tests/).

Cada archivo se comprueba antes de escribirse: integridad del modelo, ida y vuelta con nuestro
importador y lectura con music21 (si está instalado). Eso NO garantiza que Sibelius lo abra bien:
para eso están los archivos. Uso:  python tools/make_sibelius_test_files.py
"""

from __future__ import annotations

import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "backend" / "tests")]

from helpers import build  # noqa: E402

from compoedu.model import (  # noqa: E402
    Chord, Duration, Lyric, Note, Pitch, check_integrity, composition_to_dict,
)
from compoedu.musicxml import composition_to_musicxml, import_musicxml, musicxml_to_mxl  # noqa: E402

OUT = ROOT / "docs" / "sibelius_tests"
P, D = Pitch.parse, Duration.from_name


def with_lyrics(comp, voice, syllables):
    """Asigna sílabas (texto, silabeo) a las notas de la voz, en orden. Solo para pruebas de letra."""
    it = iter(syllables)
    for m in comp.parts[0].measures:
        evs = m.voices.get(voice, [])
        for i, e in enumerate(evs):
            if isinstance(e, Note):
                text, syl = next(it)
                evs[i] = Note(e.duration, e.pitch, e.tie_start, e.tie_stop, Lyric(text, syl))
    return comp


def case_basic():
    c = build([["n4:Do4", "n4:Re4", "n4:Mi4", "n4:Fa4"], ["n4:Sol4", "n4:Mi4", "n2:Do4"], ["n4:Re4", "n4:Fa4", "n4:Mi4", "n4:Re4"], ["n1:Do4"]])
    c.title, c.composer, c.language = "Prueba 1 - 4/4 con letra", "CompoEdu", "es"
    # Sílabas puestas a mano para probar cómo se pinta la letra (no es un análisis prosódico).
    syl = [("Can", "begin"), ("ta", "middle"), ("mos", "end"), ("to", "begin"),   # compás 1 (4 notas)
           ("dos", "end"), ("jun", "begin"), ("tos", "end"),                      # compás 2 (3 notas)
           ("hoy", "single"), ("can", "begin"), ("ta", "middle"), ("mos", "end"),  # compás 3 (4 notas)
           ("ya", "single")]                                                      # compás 4 (1 nota)
    return with_lyrics(c, 1, syl)


def case_compound():
    c = build([["n8:Sol4", "n8:La4", "n8:Si4", "n4.:Re5"], ["n8:Re5", "n8:Si4", "n8:Sol4", "n4.:Si4"], ["n4.:Do5", "n8:Si4", "n8:La4", "n8:Sol4"], ["n4.:Sol4", "r4."]],
              ts=(6, 8), key="Sol mayor")
    c.title, c.composer = "Prueba 2 - 6/8 (el caso que fallaba en v0.1)", "CompoEdu"
    return c


def case_stress():
    c = build(
        [["n4:Do5"],
         ["n8t:Fa4", "n8t:Sol4", "n8t:La4", "n4:Sib4", "n2:La4"],
         ["n4.:La4", "n8:Sol4", "n2:Fa4>"],
         ["<n2:Fa4", "n4:Sol4", "n4:La4"],
         ["n2..:Do5", "n8:Sib4"],
         ["n1:Fa4"]],
        key="Fa mayor", pickup=F(1, 4), check=False,  # la integridad se comprueba en check(), tras añadir la 2.ª voz
    )
    # segunda voz y acorde, añadidos a mano (el helper de pruebas no los expresa)
    ms = c.parts[0].measures
    ms[1].voices[2] = [Note(D("blanca", 1), P("Fa3")), Note(D("negra"), P("Do3"))]
    ms[2].voices[2] = [Chord(D("redonda"), (P("Fa3"), P("La3"), P("Do4")))]
    ms[3].voices[2] = [Note(D("blanca"), P("Fa3")), Note(D("blanca"), P("Do3"))]
    c.title, c.composer = "Prueba 3 - anacrusa, tresillos, ligadura, doble puntillo, 2 voces, acorde", "CompoEdu"
    return c


CASES = {
    "01_basico_4-4_con_letra": case_basic,
    "02_compas_compuesto_6-8": case_compound,
    "03_esfuerzo_anacrusa_tresillos_ligadura_dos_voces": case_stress,
}


def check(name: str, comp, xml: str) -> list[str]:
    notes = []
    issues = check_integrity(comp)
    assert not issues, f"{name}: {[str(i) for i in issues]}"
    back = import_musicxml(xml).composition
    a, b = composition_to_dict(comp)["parts"][0]["measures"], composition_to_dict(back)["parts"][0]["measures"]
    assert a == b, f"{name}: la ida y vuelta no conserva el contenido"
    notes.append("integridad OK, ida y vuelta OK")
    try:
        import music21 as m21
    except ImportError:
        notes.append("music21 no instalado: sin verificación independiente")
        return notes
    score = m21.converter.parseData(xml, format="musicxml")
    n21 = sum(1 for _ in score.recurse().notesAndRests)
    nmine = sum(len(v) for m in comp.parts[0].measures for v in m.voices.values())
    assert n21 == nmine, f"{name}: music21 lee {n21} eventos y el modelo tiene {nmine}"
    notes.append(f"music21 lee los mismos {n21} eventos")
    return notes


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, make in CASES.items():
        comp = make()
        xml = composition_to_musicxml(comp)
        results = check(name, comp, xml)
        (OUT / f"{name}.musicxml").write_text(xml, encoding="utf-8")
        (OUT / f"{name}.mxl").write_bytes(musicxml_to_mxl(xml))
        print(f"{name}: " + "; ".join(results))


if __name__ == "__main__":
    main()
