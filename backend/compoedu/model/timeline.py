"""Línea temporal: posición absoluta de cada evento y contexto métrico.

Es la base común de los validadores (rítmico, melódico, armónico, prosódico):
todos necesitan saber *dónde* está cada evento y *qué peso métrico* tiene.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from fractions import Fraction

from .events import Event, Rest
from .meter import TimeSignature
from .score import Part


@dataclass(frozen=True)
class Placed:
    onset: Fraction  # posición absoluta (redondas desde el inicio de la parte)
    end: Fraction
    event: Event
    measure_index: int
    measure_number: int
    voice: int
    local_offset: Fraction  # posición dentro del compás, tal como está escrito


@dataclass
class Span:
    """Un sonido (o silencio) completo: varias notas ligadas forman un único ``Span``."""

    pieces: list[Placed] = field(default_factory=list)

    @property
    def onset(self) -> Fraction:
        return self.pieces[0].onset

    @property
    def end(self) -> Fraction:
        return self.pieces[-1].end

    @property
    def is_rest(self) -> bool:
        return isinstance(self.pieces[0].event, Rest)

    @property
    def has_tuplet(self) -> bool:
        return any(p.event.duration.tuplet is not None for p in self.pieces)


def place_events(part: Part, voice: int) -> list[Placed]:
    starts = part.measure_start_offsets()
    out: list[Placed] = []
    for i, m in enumerate(part.measures):
        acc = Fraction(0)
        for e in m.voices.get(voice, []):
            out.append(Placed(starts[i] + acc, starts[i] + acc + e.length, e, i, m.number, voice, acc))
            acc += e.length
    return out


def sounding_spans(placed: list[Placed]) -> list[Span]:
    spans: list[Span] = []
    open_span: Span | None = None
    for p in placed:
        ev = p.event
        if isinstance(ev, Rest):
            spans.append(Span([p]))
            open_span = None
            continue
        if open_span is not None and getattr(ev, "tie_stop", False):
            open_span.pieces.append(p)
        else:
            open_span = Span([p])
            spans.append(open_span)
        if not getattr(ev, "tie_start", False):
            open_span = None
    return spans


def _measure_shift(part: Part, index: int, ts: TimeSignature) -> Fraction:
    """Anacrusa: el primer compás, si es incompleto, ocupa el final del compás métrico."""
    m = part.measures[index]
    if index == 0 and m.actual_length is not None:
        return ts.measure_length - Fraction(m.actual_length)
    return Fraction(0)


def metric_level_at(part: Part, t: Fraction) -> int:
    """Nivel métrico (0-3, ver ``TimeSignature.metric_level``) de una posición absoluta.

    Posiciones que no caen en ningún pulso (subdivisiones, grupos especiales) valen 3.
    """
    starts = part.measure_start_offsets()
    i = bisect_right(starts, t) - 1
    if i < 0:
        return 3
    ts = part.time_signature_at(i)
    if ts is None:
        return 3
    local = t - starts[i] + _measure_shift(part, i, ts)
    if not 0 <= local < ts.measure_length:
        return 3
    return ts.metric_level(local)


def beat_positions_between(part: Part, onset: Fraction, end: Fraction) -> list[tuple[Fraction, int]]:
    """Pulsos (posición absoluta, nivel métrico) estrictamente dentro de (onset, end).

    Incluye las barras de compás, que son el primer pulso (nivel 0) del compás siguiente.
    """
    starts = part.measure_start_offsets()
    out: list[tuple[Fraction, int]] = []
    first = max(0, bisect_right(starts, onset) - 1)
    for i in range(first, len(part.measures)):
        if starts[i] >= end:
            break
        ts = part.time_signature_at(i)
        if ts is None:
            continue
        shift = _measure_shift(part, i, ts)
        for b in ts.beat_offsets:
            g = starts[i] + b - shift
            if onset < g < end:
                out.append((g, ts.metric_level(b)))
    return out
