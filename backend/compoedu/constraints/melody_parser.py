"""Intérprete determinista de consignas melódicas en castellano.

Igual que el rítmico: reconoce un conjunto pequeño y documentado de fórmulas y
devuelve en ``unrecognized`` todo lo demás; nada se descarta en silencio.

Fórmulas reconocidas:

* ``ámbito Do4–Sol4`` / ``ámbito de do4 a sol4``.
* ``empezar|comenzar en <tónica|dominante|...|grado N|nota>`` y ``terminar|acabar|finalizar|concluir en ...``.
* ``solo ascendente`` / ``solo descendente``.
* ``solo movimiento conjunto`` (100 %) y ``predominio de movimiento conjunto`` (ver supuestos).
* ``intervalos de 2.ª y 3.ª mayores y menores`` (quedan prohibidos los no citados).
* ``no saltos mayores de una 5.ª``.
* ``sin cromatismos`` / ``solo notas de la escala`` / ``solo los grados 1, 3 y 5``.
* ``sin notas repetidas``.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from fractions import Fraction

from ..model.pitch import Pitch, PitchClass, _ACCIDENTALS, _SOLFEGE_TO_STEP
from .melody import MelodyConstraints
from .parser import Unrecognized

_SPLIT_RE = re.compile(r"\.(?=\s|$)|[;\n]|,\s*(?=(?:no|sin)\b)|\s+y\s+(?=(?:no|sin)\b)")
_PITCH = r"(?:do|re|mi|fa|sol|la|si)(?:#|b)?-?\d"
_NOTE = r"(?:do|re|mi|fa|sol|la|si)(?:#|b)?"
_DEGREE_NAMES = {"tonica": 1, "supertonica": 2, "mediante": 3, "subdominante": 4, "dominante": 5, "submediante": 6, "sensible": 7}
_ORDINALS = {"unisono": 1, "segunda": 2, "tercera": 3, "cuarta": 4, "quinta": 5, "sexta": 6, "septima": 7, "octava": 8}
_QUALITIES = {"mayor": "M", "menor": "m", "justa": "J", "aumentada": "A", "disminuida": "d"}
_PERFECT = {1, 4, 5, 8}
_PREDOMINANT_RATIO = Fraction(2, 3)


@dataclass
class MelodyParseResult:
    constraints: MelodyConstraints
    unrecognized: list[Unrecognized] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return not self.unrecognized


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip()


def _generics(clause: str) -> list[int]:
    found = [int(n) for n in re.findall(r"(?<![\d#b])(\d)\s*\.?\s*[ªº]", clause)]
    found += [int(n) for n in re.findall(r"(?<![\d#b])(\d)\s*\.?\s*a\b", clause)]
    for word, n in _ORDINALS.items():
        if re.search(rf"\b{word}s?\b", clause):
            found.append(n)
    return sorted(set(found))


def _interval_names(clause: str) -> frozenset[str]:
    generics = _generics(clause)
    mentioned = [code for word, code in _QUALITIES.items() if re.search(rf"\b{word}(?:es|s)?\b", clause)]
    names: set[str] = set()
    for g in generics:
        natural = ["J"] if g in _PERFECT else ["M", "m"]
        for q in (mentioned or natural):
            names.add(f"{g}{q}")
    return frozenset(names)


def _anchor(text: str) -> tuple[frozenset[int] | None, frozenset[PitchClass] | None]:
    """Interpreta lo que sigue a «en»: grado (tónica, grado 3...) o nota (do, sol#...)."""
    # Se elige la mención más temprana, para que «dominante ... tónica» devuelva la dominante.
    candidates: list[tuple[int, frozenset[int] | None, frozenset[PitchClass] | None]] = []
    for word, deg in _DEGREE_NAMES.items():
        m = re.search(rf"\b{word}\b", text)
        if m:
            candidates.append((m.start(), frozenset({deg}), None))
    m = re.search(r"\bgrado\s+(\d)\b", text)
    if m and 1 <= int(m.group(1)) <= 7:
        candidates.append((m.start(), frozenset({int(m.group(1))}), None))
    # «en la dominante»: ese «la» es un artículo, no la nota La.
    not_article = r"(?!\s+(?:tonica|supertonica|mediante|subdominante|dominante|submediante|sensible|nota)\b)"
    # «(?![a-z0-9#])» en vez de «\b»: tras un «#» final no hay frontera de palabra y la expresión
    # retrocedería descartando en silencio la alteración (fa# se leería como fa).
    m = re.search(rf"\ben\s+(?:la\s+nota\s+|el\s+)?({_NOTE})(?![a-z0-9#]){not_article}", text)
    if m:
        name = m.group(1)
        base, acc = (name[:-1], name[-1]) if name[-1] in "#b" and name != "sib" else (name, "")
        if name == "sib":
            base, acc = "si", "b"
        candidates.append((m.start(), None, frozenset({PitchClass(_SOLFEGE_TO_STEP[base], _ACCIDENTALS[acc])})))
    if not candidates:
        return None, None
    _, deg, pcs = min(candidates, key=lambda t: t[0])
    return deg, pcs


def parse_melody_directive(text: str, voice: int = 1) -> MelodyParseResult:
    c = MelodyConstraints(voice=voice)
    unrecognized: list[Unrecognized] = []
    assumptions: list[str] = []

    def apply(**changes) -> None:
        nonlocal c
        c = c.merge(MelodyConstraints(voice=voice, **changes))

    for raw in _SPLIT_RE.split(text or ""):
        original = raw.strip(" ,\t")
        clause = _norm(original)
        if not clause:
            continue
        recognized = False
        flagged = False  # ya se devolvió algo de esta cláusula a la usuaria

        m = re.search(rf"\bambito\s*(?:de|:)?\s*({_PITCH})\s*(?:-|–|—|a|hasta)\s*({_PITCH})", clause)
        if m:
            lo, hi = Pitch.parse(m.group(1)), Pitch.parse(m.group(2))
            apply(range_low=lo, range_high=hi)
            recognized = True

        start_verbs = r"(?:empezar|empieza|empiece|comenzar|comienza|comience|iniciar|inicia)"
        end_verbs = r"(?:terminar|termina|termine|acabar|acaba|acabe|finalizar|finaliza|concluir|concluye)"
        spans: dict[str, str] = {}
        for verbs, other, which in ((start_verbs, end_verbs, "first"), (end_verbs, start_verbs, "last")):
            m = re.search(rf"\b{verbs}\b(.*?)(?=\b{other}\b|$)", clause)  # cada verbo solo ve su propio trozo
            if m:
                spans[which] = m.group(1)
        anchors = {which: _anchor(text) for which, text in spans.items()}
        for which, text in spans.items():
            deg, pcs = anchors[which]
            other = "last" if which == "first" else "first"
            if not (deg or pcs) and text.strip() in ("", "y", "e") and other in anchors:
                deg, pcs = anchors[other]  # «empezar y terminar en la tónica»
            if deg or pcs:
                apply(**({"first_degrees": deg, "first_pitch_classes": pcs} if which == "first"
                         else {"last_degrees": deg, "last_pitch_classes": pcs}))
                recognized = True
            else:
                unrecognized.append(Unrecognized(original, f"No se entiende en qué nota o grado debe {'empezar' if which == 'first' else 'terminar'}."))
                flagged = True

        if re.search(r"\b(solo|solamente|unicamente|exclusivamente)\s+(?:de\s+forma\s+|por\s+)?(ascendente|ascendentes|descendente|descendentes)\b", clause):
            apply(direction="up" if "ascendente" in clause else "down")
            recognized = True

        if "movimiento conjunto" in clause or "grados conjuntos" in clause:
            if re.search(r"\b(solo|solamente|unicamente|exclusivamente)\b", clause):
                apply(min_stepwise_ratio=Fraction(1))
            else:
                apply(min_stepwise_ratio=_PREDOMINANT_RATIO)
                assumptions.append("«Predominio de movimiento conjunto» se interpreta como al menos 2/3 de los intervalos "
                                   "conjuntos (repetición o grado conjunto); ajusta el umbral si lo prefieres.")
            recognized = True

        if re.search(r"\bintervalos?\b", clause) and _generics(clause) and not re.search(r"\b(no|sin)\b.*\b(saltos?|mayores?\s+de)\b", clause):
            names = _interval_names(clause)
            if names:
                apply(allowed_intervals=names)
                assumptions.append("Los intervalos no citados (incluida la repetición de nota, 1J) quedan prohibidos; "
                                   "añade «unísono» si admites notas repetidas.")
                recognized = True

        m = re.search(r"\b(?:no|sin)\b.*\b(?:saltos?|intervalos?)\s+(?:mayores?|superiores?)\s+(?:de|a)\s+(?:una\s+|un\s+)?(.+)", clause)
        if m:
            gen = _generics(m.group(1))
            if gen:
                apply(max_generic_interval=gen[0])
                recognized = True

        if re.search(r"\b(?:sin|no)\b.*\b(cromatismos?|alteraciones|notas\s+alteradas)\b", clause) or re.search(r"\b(solo|solamente|exclusivamente)\b.*\bnotas\s+(?:de\s+la\s+escala|diatonicas)\b", clause):
            apply(allow_chromatic=False)
            recognized = True

        m = re.search(r"\b(?:solo|solamente|unicamente|exclusivamente)\s+(?:los\s+)?grados?\s+([\d,\sy]+)", clause)
        if m:
            degs = [int(d) for d in re.findall(r"\d", m.group(1))]
            if degs and all(1 <= d <= 7 for d in degs):
                apply(allowed_degrees=frozenset(degs))
                recognized = True

        if re.search(r"\b(?:sin|no)\b.*\b(?:notas\s+repetidas|repetir\s+notas|repeticion(?:es)?\s+de\s+notas)\b", clause):
            apply(allow_repeated_notes=False)
            recognized = True

        if not recognized and not flagged:
            unrecognized.append(Unrecognized(original, "Fórmula no reconocida por el intérprete determinista."))

    return MelodyParseResult(c, unrecognized, list(dict.fromkeys(assumptions)))
