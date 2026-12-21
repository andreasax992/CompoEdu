"""Comprobación de integridad estructural del modelo.

Esto NO es el motor de validación pedagógica (restricciones rítmicas,
melódicas, armónicas, prosódicas): eso llegará en módulos aparte. Aquí solo
se verifica que la partitura es internamente coherente, que es la condición
mínima para exportarla a MusicXML sin generar compases corruptos.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from .events import Chord, Event, Note, tie_key
from .score import Composition


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    part_id: str | None = None
    measure: int | None = None
    voice: int | None = None

    def __str__(self) -> str:
        where = "".join(
            f" {label}={val}"
            for label, val in (("parte", self.part_id), ("compás", self.measure), ("voz", self.voice))
            if val is not None
        )
        return f"[{self.code}]{where}: {self.message}"


def _frac(f: Fraction) -> str:
    return f"{f.numerator}/{f.denominator}"


def check_integrity(comp: Composition) -> list[Issue]:
    issues: list[Issue] = []
    if not comp.parts:
        issues.append(Issue("NO_PARTS", "La composición no tiene partes"))

    for part in comp.parts:
        if not part.measures:
            issues.append(Issue("NO_MEASURES", "La parte no tiene compases", part.id))
            continue

        if part.time_signature_at(0) is None:
            issues.append(Issue("MISSING_TIME_SIGNATURE", "El primer compás no define compás (indicación de compás)", part.id, part.measures[0].number))
        if part.key_signature_at(0) is None:
            issues.append(Issue("MISSING_KEY_SIGNATURE", "El primer compás no define armadura", part.id, part.measures[0].number))

        for i, m in enumerate(part.measures):
            if i > 0 and m.number != part.measures[i - 1].number + 1:
                issues.append(Issue("MEASURE_NUMBERING", f"Numeración no consecutiva: {part.measures[i - 1].number} -> {m.number}", part.id, m.number))

            ts = part.time_signature_at(i)
            if m.actual_length is not None and ts is not None and Fraction(m.actual_length) > ts.measure_length:
                issues.append(Issue("ACTUAL_LENGTH_EXCEEDS", f"actual_length {_frac(Fraction(m.actual_length))} supera la capacidad {_frac(ts.measure_length)} de {ts}", part.id, m.number))

            expected = part.expected_length(i)
            if not m.voices:
                issues.append(Issue("EMPTY_MEASURE", "El compás no tiene ninguna voz", part.id, m.number))
                continue
            if expected is None:
                continue  # ya reportado como MISSING_TIME_SIGNATURE
            for voice, events in m.voices.items():
                got = m.voice_length(voice)
                if got > expected:
                    issues.append(Issue("MEASURE_OVERFULL", f"Duración {_frac(got)} > capacidad {_frac(expected)}", part.id, m.number, voice))
                elif got < expected:
                    issues.append(Issue("MEASURE_UNDERFULL", f"Duración {_frac(got)} < capacidad {_frac(expected)}", part.id, m.number, voice))
            for cs in m.harmony:
                if expected is not None and cs.offset >= expected:
                    issues.append(Issue("HARMONY_OUT_OF_MEASURE", f"Cifrado en {_frac(cs.offset)} fuera del compás ({_frac(expected)})", part.id, m.number))

        issues.extend(_check_ties(part))
    return issues


def _check_ties(part) -> list[Issue]:
    issues: list[Issue] = []
    voice_ids = sorted({v for m in part.measures for v in m.voices})
    for voice in voice_ids:
        pending: tuple[Event, int] | None = None  # (evento con tie_start, nº compás)
        for m in part.measures:
            for event in m.voices.get(voice, []):
                stop = bool(getattr(event, "tie_stop", False))
                start = bool(getattr(event, "tie_start", False))
                if pending is not None:
                    prev_event, prev_measure = pending
                    key_prev, key_now = tie_key(prev_event), tie_key(event)
                    if not stop or key_now is None:
                        issues.append(Issue("TIE_TARGET_MISSING", f"La ligadura del compás {prev_measure} no continúa en una nota con tie_stop", part.id, m.number, voice))
                    elif key_prev != key_now:
                        issues.append(Issue("TIE_PITCH_MISMATCH", f"La ligadura une alturas distintas ({_names(prev_event)} -> {_names(event)})", part.id, m.number, voice))
                    pending = None
                elif stop:
                    issues.append(Issue("TIE_ORPHAN_STOP", "tie_stop sin ligadura de origen", part.id, m.number, voice))
                if start:
                    if tie_key(event) is None:
                        issues.append(Issue("TIE_ON_REST", "Un silencio no puede ligarse", part.id, m.number, voice))
                    else:
                        pending = (event, m.number)
        if pending is not None:
            issues.append(Issue("TIE_DANGLING", f"La ligadura del compás {pending[1]} no tiene destino", part.id, pending[1], voice))
    return issues


def _names(event: Event) -> str:
    if isinstance(event, Note):
        return str(event.pitch)
    if isinstance(event, Chord):
        return "+".join(str(p) for p in event.pitches)
    return "silencio"
