"""Validador melódico.

Independiente del generador. Evalúa la línea melódica de una voz:

* Línea = sonidos de la voz en orden; las notas ligadas cuentan como uno y los
  silencios no la interrumpen. De un acorde se toma la nota más aguda.
* Intervalo = entre sonidos consecutivos, calculado sobre la escritura
  (``Interval.between``): Do–Mib es 3m, Do–Re# es 2A.
* Movimiento conjunto = repetición o grado conjunto (hasta 2.ª); salto = 3.ª o más.
* Los grados se miden contra la armadura vigente en el compás de cada nota.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from ..constraints.melody import MelodyConstraints
from ..model.events import Chord, Note
from ..model.interval import Interval
from ..model.pitch import Pitch
from ..model.score import Part
from ..model.timeline import place_events, sounding_spans
from .report import ValidationReport, Violation


@dataclass(frozen=True)
class LineNote:
    pitch: Pitch
    measure_index: int
    measure_number: int
    local_offset: Fraction


def melodic_line(part: Part, voice: int) -> list[LineNote]:
    out: list[LineNote] = []
    for span in sounding_spans(place_events(part, voice)):
        if span.is_rest:
            continue
        first = span.pieces[0]
        ev = first.event
        pitch = ev.pitch if isinstance(ev, Note) else max(ev.pitches, key=lambda p: p.midi) if isinstance(ev, Chord) else None
        if pitch is not None:
            out.append(LineNote(pitch, first.measure_index, first.measure_number, first.local_offset))
    return out


def validate_melody(comp, rules: MelodyConstraints) -> ValidationReport:
    report = ValidationReport()
    if rules.is_empty:
        return report
    add = report.violations.append

    for part in comp.parts:
        voices = {v for m in part.measures for v in m.voices}
        if rules.voice not in voices:
            add(Violation("VOICE_MISSING", f"La parte no tiene la voz {rules.voice}, que es la que se valida.", part.id, voice=rules.voice))
            continue
        line = melodic_line(part, rules.voice)
        if not line:
            continue

        def at(n: LineNote) -> dict:
            return dict(part_id=part.id, measure=n.measure_number, voice=rules.voice, offset=n.local_offset)

        # -- por nota ---------------------------------------------------------
        for n in line:
            p = n.pitch
            if rules.range_low is not None and p.midi < rules.range_low.midi:
                add(Violation("RANGE_EXCEEDED", f"{p} está por debajo del ámbito ({rules.range_low}–{rules.range_high or '…'}).", **at(n)))
            if rules.range_high is not None and p.midi > rules.range_high.midi:
                add(Violation("RANGE_EXCEEDED", f"{p} está por encima del ámbito ({rules.range_low or '…'}–{rules.range_high}).", **at(n)))
            key = part.key_signature_at(n.measure_index)
            if key is None:
                continue
            degree = key.degree_of(p)
            if degree is None and rules.allow_chromatic is False:
                add(Violation("CHROMATIC_NOT_ALLOWED", f"{p} no pertenece a la escala de {key}.", **at(n)))
            if rules.allowed_degrees is not None and degree not in rules.allowed_degrees:
                why = "es cromática" if degree is None else f"es el grado {degree}"
                add(Violation("DEGREE_NOT_ALLOWED", f"{p} {why} de {key}; grados permitidos: {sorted(rules.allowed_degrees)}.", **at(n)))

        # -- nota inicial y final ----------------------------------------------
        for label, note, degrees, classes, code in (
            ("inicial", line[0], rules.first_degrees, rules.first_pitch_classes, "FIRST_NOTE_NOT_ALLOWED"),
            ("final", line[-1], rules.last_degrees, rules.last_pitch_classes, "LAST_NOTE_NOT_ALLOWED"),
        ):
            key = part.key_signature_at(note.measure_index)
            ok_degree = degrees is None or (key is not None and key.degree_of(note.pitch) in degrees)
            ok_class = classes is None or note.pitch.pitch_class in classes
            if not (ok_degree and ok_class):
                add(Violation(code, f"La nota {label} es {note.pitch}"
                              + (f" (grado {key.degree_of(note.pitch)} de {key})" if key and degrees is not None else "")
                              + " y no cumple lo exigido.", **at(note)))

        # -- entre notas consecutivas ------------------------------------------
        conjunct = total = 0
        for prev, cur in zip(line, line[1:]):
            iv = Interval.between(prev.pitch, cur.pitch)
            total += 1
            conjunct += iv.is_conjunct
            desc = f"{prev.pitch}→{cur.pitch}"
            if rules.allowed_intervals is not None and iv.name not in rules.allowed_intervals:
                add(Violation("INTERVAL_NOT_ALLOWED", f"Intervalo {iv.name} ({desc}) no permitido.", **at(cur)))
            if rules.max_generic_interval is not None and iv.generic > rules.max_generic_interval:
                add(Violation("LEAP_TOO_LARGE", f"Salto de {iv.generic}.ª ({desc}); máximo {rules.max_generic_interval}.ª.", **at(cur)))
            if rules.direction == "up" and iv.direction < 0:
                add(Violation("DIRECTION_VIOLATED", f"Movimiento descendente ({desc}) donde solo se permite ascendente.", **at(cur)))
            if rules.direction == "down" and iv.direction > 0:
                add(Violation("DIRECTION_VIOLATED", f"Movimiento ascendente ({desc}) donde solo se permite descendente.", **at(cur)))
            if rules.allow_repeated_notes is False and iv.direction == 0:
                add(Violation("REPEATED_NOTE_NOT_ALLOWED", f"Nota repetida ({prev.pitch}).", **at(cur)))

        if rules.min_stepwise_ratio is not None and total:
            ratio = Fraction(conjunct, total)
            if ratio < rules.min_stepwise_ratio:
                add(Violation("STEPWISE_RATIO_TOO_LOW",
                              f"Movimiento conjunto en {conjunct} de {total} intervalos ({ratio}); se exige al menos {rules.min_stepwise_ratio}.",
                              part_id=part.id, voice=rules.voice))
    return report
