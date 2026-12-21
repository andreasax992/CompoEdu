"""Validador rítmico.

Independiente del generador: recibe una composición y unas restricciones y dice,
por código, compás, voz y posición, qué se incumple. No «opina»: aplica reglas
deterministas.

Definiciones operativas (documentadas porque en teoría musical admiten matices):

* **Síncopa**: un sonido (notas ligadas contadas como uno) cuyo ataque cae en una
  posición métrica *más débil* que algún pulso *más fuerte* que queda dentro de su
  duración (sin contar el instante de su final). Ejemplos en 4/4: corchea-negra-corchea
  (la negra empieza a contratiempo y cubre el 2.º pulso), blanca en el 2.º tiempo,
  negra en el 4.º tiempo ligada al compás siguiente. Los grupos de valoración
  especial no se evalúan como síncopa.
* **Contratiempo**: nota que ataca en una subdivisión (nivel métrico 3) y va precedida
  de un silencio que termina justo en su ataque y que empezaba en un pulso.
* **Anacrusa**: primer compás incompleto declarado con ``actual_length``.
"""

from __future__ import annotations

from fractions import Fraction

from ..constraints.rhythm import RhythmConstraints, RhythmPattern
from ..model.duration import figure_name_es
from ..model.events import Rest
from ..model.score import Composition, Part
from ..model.timeline import Placed, Span, beat_positions_between, metric_level_at, place_events, sounding_spans
from .report import ValidationReport, Violation


def find_syncopations(part: Part, spans: list[Span]) -> list[Span]:
    out = []
    for s in spans:
        if s.is_rest or s.has_tuplet:
            continue
        onset_level = metric_level_at(part, s.onset)
        if onset_level == 0:
            continue
        if any(level < onset_level for _, level in beat_positions_between(part, s.onset, s.end)):
            out.append(s)
    return out


def find_counterbeats(part: Part, placed: list[Placed]) -> list[Placed]:
    out = []
    for prev, cur in zip(placed, placed[1:]):
        if isinstance(cur.event, Rest) or not isinstance(prev.event, Rest):
            continue
        if cur.event.duration.tuplet is not None:
            continue
        if metric_level_at(part, cur.onset) == 3 and metric_level_at(part, prev.onset) <= 2:
            out.append(cur)
    return out


def _pattern_in(seq: list[tuple[Fraction, bool]], pattern: tuple[tuple[Fraction, bool], ...]) -> bool:
    n = len(pattern)
    return any(tuple(seq[i : i + n]) == pattern for i in range(len(seq) - n + 1))


def validate_rhythm(comp: Composition, rules: RhythmConstraints) -> ValidationReport:
    report = ValidationReport()
    if rules.is_empty:
        return report
    add = report.violations.append
    seen_note_figs: set[Fraction] = set()
    seen_rest_figs: set[Fraction] = set()

    for part in comp.parts:
        voices = sorted({v for m in part.measures for v in m.voices})
        for voice in voices:
            placed = place_events(part, voice)

            # -- reglas por evento -------------------------------------------------
            for p in placed:
                e, base = p.event, p.event.duration.base
                is_rest = isinstance(e, Rest)
                kind = "silencio" if is_rest else "nota"
                allowed = rules.allowed_rest_figures if is_rest else rules.allowed_note_figures
                forbidden = rules.forbidden_rest_figures if is_rest else rules.forbidden_note_figures
                (seen_rest_figs if is_rest else seen_note_figs).add(base)
                loc = dict(part_id=part.id, measure=p.measure_number, voice=voice, offset=p.local_offset)
                name = figure_name_es(base)

                if allowed is not None and base not in allowed:
                    add(Violation("FIGURE_NOT_ALLOWED", f"{kind.capitalize()} de {name} no permitida.", **loc))
                if base in forbidden:
                    add(Violation("FIGURE_FORBIDDEN", f"{kind.capitalize()} de {name} prohibida.", **loc))
                if rules.max_dots is not None and e.duration.dots > rules.max_dots:
                    add(Violation("DOTS_EXCEEDED", f"{kind.capitalize()} de {name} con {e.duration.dots} puntillo(s); máximo {rules.max_dots}.", **loc))
                if rules.allow_tuplets is False and e.duration.tuplet is not None:
                    t = e.duration.tuplet
                    add(Violation("TUPLET_NOT_ALLOWED", f"Grupo de valoración especial {t.actual}:{t.normal} no permitido.", **loc))
                if rules.allow_ties is False and getattr(e, "tie_start", False):
                    add(Violation("TIE_NOT_ALLOWED", "Ligadura no permitida.", **loc))

            # -- síncopas, contratiempos, anacrusa --------------------------------
            if rules.allow_syncopation is False:
                for s in find_syncopations(part, sounding_spans(placed)):
                    first = s.pieces[0]
                    add(Violation("SYNCOPATION_NOT_ALLOWED", "Síncopa no permitida.", part.id, first.measure_number, voice, first.local_offset))
            if rules.allow_counterbeats is False:
                for p in find_counterbeats(part, placed):
                    add(Violation("COUNTERBEAT_NOT_ALLOWED", "Contratiempo no permitido.", part.id, p.measure_number, voice, p.local_offset))

            # -- patrones -----------------------------------------------------------
            for pat in (x for x in rules.patterns if x.voice == voice):
                _check_pattern(part, voice, placed, pat, report)

        if rules.allow_pickup is False and part.measures and part.measures[0].actual_length is not None:
            ts = part.time_signature_at(0)
            if ts is not None and Fraction(part.measures[0].actual_length) < ts.measure_length:
                add(Violation("PICKUP_NOT_ALLOWED", "Anacrusa no permitida.", part.id, part.measures[0].number))

        # patrones exigidos en una voz que la parte no tiene
        for pat in rules.patterns:
            if pat.voice not in voices:
                add(Violation("PATTERN_MISSING", f"Falta la voz {pat.voice}, donde se exige el patrón {pat.describe()}.", part.id, voice=pat.voice))

    # -- figuras exigidas (en toda la composición) ----------------------------------
    for f in sorted(rules.required_note_figures - seen_note_figs):
        add(Violation("REQUIRED_FIGURE_MISSING", f"No aparece ninguna nota de {figure_name_es(f)}, que es obligatoria."))
    for f in sorted(rules.required_rest_figures - seen_rest_figs):
        add(Violation("REQUIRED_FIGURE_MISSING", f"No aparece ningún silencio de {figure_name_es(f)}, que es obligatorio."))
    return report


def _check_pattern(part: Part, voice: int, placed: list[Placed], pat: RhythmPattern, report: ValidationReport) -> None:
    def as_item(p: Placed) -> tuple[Fraction, bool]:
        return (p.event.length, isinstance(p.event, Rest))

    if pat.scope == "anywhere":
        if not _pattern_in([as_item(p) for p in placed], pat.items):
            report.violations.append(Violation("PATTERN_MISSING", f"No aparece el patrón rítmico {pat.describe()}.", part.id, voice=voice))
        return
    by_measure: dict[int, list[Placed]] = {}
    for p in placed:
        by_measure.setdefault(p.measure_index, []).append(p)
    for idx, m in enumerate(part.measures):
        if m.actual_length is not None:
            continue  # los compases incompletos (anacrusa...) no se exigen
        if not _pattern_in([as_item(p) for p in by_measure.get(idx, [])], pat.items):
            report.violations.append(Violation("PATTERN_MISSING", f"El compás no contiene el patrón rítmico {pat.describe()}.", part.id, m.number, voice))
