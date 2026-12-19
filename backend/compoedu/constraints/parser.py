"""Intérprete determinista de consignas rítmicas en castellano.

Reconoce un conjunto **pequeño y documentado** de fórmulas (las del enunciado del
proyecto y variantes cercanas). Todo lo demás se devuelve en ``unrecognized``
con su motivo: **ninguna frase se descarta en silencio** (el prototipo v0.1 sí lo
hacía). La interpretación de consignas libres corresponderá después al motor
generativo, que deberá producir un ``RhythmConstraints`` estructurado, y esa
salida pasa por los mismos validadores.

Fórmulas reconocidas (por cláusula; las cláusulas se separan con «.», «;», salto de
línea, «, no», «, sin», «y no», «y sin»):

* ``exclusivamente / solo / solamente / únicamente`` + figuras  -> solo esas figuras.
* ``no utilizar / sin`` + figuras                                -> figuras prohibidas.
* ``incluir / con / al menos`` + figuras                         -> figuras exigidas.
* ``silencios de <figura>``                                      -> la regla se aplica a silencios.
* ``no ... síncopas / contratiempos / ligaduras / tresillos
  (grupos de valoración especial) / puntillos / dobles puntillos / anacrusa``.

Frases como «utilizar negras y blancas» son ambiguas (¿solo esas, o al menos una de
cada?) y se devuelven como no resueltas para que la usuaria las aclare.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from fractions import Fraction

from ..model.duration import figure_base_from_name
from .rhythm import RhythmConstraints

_FIGURE_RE = re.compile(r"\b(cuadradas?|redondas?|blancas?|negras?|corcheas?|semicorcheas?|semifusas?|fusas?|garrapateas?)\b")
_EXCLUSIVE_RE = re.compile(r"\b(exclusivamente|solo|solamente|unicamente)\b")
_NEGATION_RE = re.compile(r"^(no|sin)\b|\bno\s+(utilizar|usar|emplear|incluir|admitir|permitir|se|hay|haya|queremos|quiero)\b")
_REQUIRE_RE = re.compile(r"\b(incluir|incluya|incluyan|con|al menos|debe haber|debe incluir)\b")
_USE_RE = re.compile(r"\b(utilizar|usar|emplear|utilice|use)\b")
_SPLIT_RE = re.compile(r"[.;\n]|,\s*(?=(?:no|sin)\b)|\s+y\s+(?=(?:no|sin)\b)")


@dataclass(frozen=True)
class Unrecognized:
    clause: str
    reason: str


@dataclass
class ParseResult:
    constraints: RhythmConstraints
    unrecognized: list[Unrecognized] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        """True si toda la consigna se interpretó sin ambigüedad."""
        return not self.unrecognized


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip()


def _figures(clause: str) -> frozenset[Fraction]:
    return frozenset(figure_base_from_name(m[:-1] if m.endswith("s") else m) for m in _FIGURE_RE.findall(clause))


def parse_rhythm_directive(text: str) -> ParseResult:
    c = RhythmConstraints()
    unrecognized: list[Unrecognized] = []
    assumptions: list[str] = []

    def apply(**changes) -> None:
        nonlocal c
        c = c.merge(RhythmConstraints(**changes))

    for raw in _SPLIT_RE.split(text or ""):
        original = raw.strip(" ,\t")
        clause = _norm(original)
        if not clause:
            continue
        negative = bool(_NEGATION_RE.search(clause))
        figs = _figures(clause)
        rests_only = "silencio" in clause
        recognized = False

        if negative:
            if "sincopa" in clause:
                apply(allow_syncopation=False); recognized = True
            if "contratiempo" in clause:
                apply(allow_counterbeats=False); recognized = True
            if "ligadura" in clause:
                apply(allow_ties=False); recognized = True
            if re.search(r"tresillo|quintillo|seisillo|valoracion especial|grupos? irregular", clause):
                apply(allow_tuplets=False); recognized = True
            if "puntillo" in clause:
                apply(max_dots=1 if re.search(r"dobles? puntillo", clause) else 0); recognized = True
            if "anacrusa" in clause:
                apply(allow_pickup=False); recognized = True
            if figs:
                if rests_only:
                    apply(forbidden_rest_figures=figs)
                else:
                    apply(forbidden_note_figures=figs, forbidden_rest_figures=figs)
                recognized = True
        elif figs and _EXCLUSIVE_RE.search(clause):
            if rests_only:
                apply(allowed_rest_figures=figs)
            else:
                apply(allowed_note_figures=figs, allowed_rest_figures=figs)
            recognized = True
        elif figs and (_REQUIRE_RE.search(clause) or (rests_only and _USE_RE.search(clause))):
            if rests_only:
                apply(required_rest_figures=figs)
            else:
                apply(required_note_figures=figs)
            recognized = True
        elif figs and _USE_RE.search(clause):
            unrecognized.append(Unrecognized(original, "Ambigua: ¿solo esas figuras, o deben aparecer al menos una vez? "
                                                       "Indica «exclusivamente…» o «incluir…»."))
            continue

        if recognized:
            if figs and not rests_only and not assumptions:
                assumptions.append("Las figuras citadas sin «silencios de…» se aplican tanto a notas como a silencios "
                                   "cuando se restringen o se prohíben, y solo a notas cuando se exigen.")
        else:
            unrecognized.append(Unrecognized(original, "Fórmula no reconocida por el intérprete determinista."))

    return ParseResult(c, unrecognized, assumptions)
