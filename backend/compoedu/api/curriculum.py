"""Plantillas curriculares SUGERIDAS (editables). No son un currículo oficial: son un punto de partida.

La usuaria puede sobrescribir cualquier plantilla (se guarda en la base de datos local) y restaurar la sugerencia.
Cada plantilla usa solo consignas que el intérprete entiende por completo (hay una prueba que lo comprueba).
"""

from __future__ import annotations

LEVELS = ["1.º de Grado Elemental", "2.º de Grado Elemental", "3.º de Grado Elemental", "4.º de Grado Elemental",
          "1.º de Grado Profesional", "2.º de Grado Profesional", "Personalizado"]
TERMS = ["Primer trimestre", "Segundo trimestre", "Tercer trimestre", "Curso completo"]

_NOTE = "Sugerencia editable, no es un currículo oficial: ajústala a tu programación."

# (compás, tonalidad, tempo, compases, grave, agudo, ritmo, melodía, objetivos) por nivel y trimestre
_T = {
    "1.º de Grado Elemental": [
        ("2/4", "Do mayor", 80, 8, "Do4", "Sol4", "Utilizar exclusivamente negras y corcheas. No utilizar síncopas.",
         "Empezar y terminar en la tónica. Solo movimiento conjunto.", "Pulso y subdivisión binaria; escala de Do por grados conjuntos."),
        ("3/4", "Sol mayor", 88, 8, "Sol3", "Re4", "Utilizar exclusivamente negras, blancas y corcheas. No utilizar síncopas.",
         "Empezar y terminar en la tónica. Intervalos de 2.ª y 3.ª mayores y menores. Sin cromatismos.", "Compás ternario; terceras."),
        ("4/4", "Fa mayor", 96, 8, "Do4", "Do5", "Utilizar exclusivamente negras, blancas y corcheas. No utilizar síncopas. Incluir silencios de corchea.",
         "Empezar y terminar en la tónica. Sin cromatismos.", "Silencios de corchea; ámbito de octava."),
    ],
    "2.º de Grado Elemental": [
        ("4/4", "Do mayor", 100, 8, "Do4", "La4", "Utilizar exclusivamente negras, blancas y corcheas. No utilizar síncopas.",
         "Empezar y terminar en la tónica. No usar saltos mayores de una 5.ª.", "Saltos de 4.ª y 5.ª."),
        ("3/4", "Re mayor", 96, 8, "Re4", "Re5", "Utilizar exclusivamente negras, blancas y corcheas. Incluir silencios de corchea.",
         "Empezar y terminar en la tónica. Predominio de movimiento conjunto.", "Mayor con dos sostenidos."),
        ("2/4", "La menor", 88, 8, "La3", "Mi4", "Utilizar exclusivamente negras, blancas y corcheas. No utilizar síncopas.",
         "Empezar y terminar en la tónica. Sin cromatismos.", "Primer contacto con el modo menor."),
    ],
    "3.º de Grado Elemental": [
        ("6/8", "Sol mayor", 60, 8, "Re4", "Re5", "Utilizar exclusivamente negras, blancas y corcheas.",
         "Empezar y terminar en la tónica. Predominio de movimiento conjunto.", "Compás compuesto 6/8."),
        ("4/4", "Re menor", 92, 8, "Re4", "Re5", "Utilizar exclusivamente negras, blancas y corcheas. No utilizar semicorcheas.",
         "Empezar y terminar en la tónica.", "Modo menor; blancas y negras."),
        ("3/4", "Sib mayor", 100, 8, "Sib3", "Fa4", "No utilizar semicorcheas.", "Empezar y terminar en la tónica.", "Armaduras con bemoles."),
    ],
    "4.º de Grado Elemental": [
        ("4/4", "Mi menor", 100, 8, "Mi4", "Mi5", "No utilizar semicorcheas.", "Empezar y terminar en la tónica. No usar saltos mayores de una 5.ª.", "Melodía más amplia."),
        ("9/8", "Do mayor", 60, 8, "Do4", "Sol4", "Utilizar exclusivamente negras, blancas y corcheas.", "Empezar y terminar en la tónica. Sin cromatismos.", "Compás compuesto 9/8."),
        ("12/8", "Fa mayor", 54, 8, "Do4", "Do5", "Utilizar exclusivamente negras, blancas y corcheas.", "Empezar y terminar en la tónica. Predominio de movimiento conjunto.", "Compás compuesto 12/8."),
    ],
    "1.º de Grado Profesional": [
        ("4/4", "Lab mayor", 100, 8, "Lab3", "Mib4", "No utilizar semicorcheas.", "Empezar y terminar en la tónica.", "Tonalidades con varios bemoles."),
        ("3/4", "Si menor", 96, 8, "Si3", "Si4", "No utilizar semicorcheas.", "Empezar y terminar en la tónica.", "Modo menor con armadura de dos sostenidos."),
        ("2/2", "Mib mayor", 84, 8, "Sib3", "Sib4", "No utilizar semicorcheas.", "Empezar y terminar en la tónica.", "Compás de dos por dos."),
    ],
    "2.º de Grado Profesional": [
        ("4/4", "Mi mayor", 100, 8, "Mi4", "Mi5", "", "Empezar y terminar en la tónica.", "Armaduras con cuatro sostenidos."),
        ("6/8", "Do menor", 72, 8, "Do4", "Do5", "", "Empezar y terminar en la tónica.", "6/8 en modo menor."),
        ("3/4", "Fa# menor", 96, 8, "Fa#3", "Fa#4", "", "Empezar y terminar en la tónica.", "Armaduras con tres sostenidos."),
    ],
    "Personalizado": [
        ("4/4", "Do mayor", 100, 8, "", "", "", "", "Rellena tú los criterios.")] * 3,
}


def _tpl(row, source: str = "sugerencia_editable") -> dict:
    meter, key, bpm, bars, lo, hi, rhy, mel, obj = row
    return {"meter": meter, "key": key, "tempo_bpm": bpm, "bars": bars, "range_low": lo, "range_high": hi,
            "rhythm_directive": rhy, "melody_directive": mel, "objectives": f"{obj} {_NOTE}", "source": source}


def default_templates() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for level, rows in _T.items():
        for term, row in zip(TERMS[:3], rows):
            out[f"{level}|{term}"] = _tpl(row)
        full = list(rows[-1])
        full[3] = 16
        full[8] = "Recorrido del curso: combina lo trabajado en los tres trimestres."
        out[f"{level}|{TERMS[3]}"] = _tpl(full)
    return out
