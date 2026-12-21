"""Eventos de reproducción: qué suena, cuándo y cuánto, con tiempos derivados de fracciones exactas.

Las notas ligadas se funden en un solo evento. Los silencios no generan evento. Los segundos son
float (es lo único que necesita el reproductor); la posición de origen sigue siendo exacta.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from ..model.events import Chord, Note
from ..model.score import Composition
from ..model.timeline import metric_level_at, place_events, sounding_spans


@dataclass(frozen=True)
class PlayEvent:
    part: str
    voice: int
    measure: int
    start: Fraction  # redondas desde el inicio
    length: Fraction  # redondas
    midi: tuple[int, ...]
    lyric: str | None
    beat_level: int
    start_s: float
    dur_s: float

    def to_dict(self) -> dict:
        return {"part": self.part, "voice": self.voice, "measure": self.measure, "start_s": round(self.start_s, 6),
                "dur_s": round(self.dur_s, 6), "midi": list(self.midi), "lyric": self.lyric, "beat_level": self.beat_level}


def play_events(comp: Composition) -> list[PlayEvent]:
    out: list[PlayEvent] = []
    for part in comp.parts:
        voices = sorted({v for m in part.measures for v in m.voices})
        for voice in voices:
            for span in sounding_spans(place_events(part, voice)):
                if span.is_rest:
                    continue
                first = span.pieces[0]
                ev = first.event
                if isinstance(ev, Note):
                    pitches = (ev.pitch.midi,)
                    lyric = ev.lyric.text if ev.lyric else None
                elif isinstance(ev, Chord):
                    pitches, lyric = tuple(p.midi for p in ev.pitches), None
                else:  # pragma: no cover
                    continue
                length = span.end - span.onset
                out.append(PlayEvent(part.id, voice, first.measure_number, span.onset, length, pitches, lyric,
                                     metric_level_at(part, span.onset), float(comp.tempo.seconds(span.onset)),
                                     float(comp.tempo.seconds(length))))
    out.sort(key=lambda e: (e.start, e.part, e.voice))
    return out


def measure_starts_seconds(comp: Composition) -> dict[str, float]:
    """Inicio (s) de cada compás de la primera parte, indexado por número de compás (como cadena)."""
    if not comp.parts:
        return {}
    part = comp.parts[0]
    return {str(m.number): float(comp.tempo.seconds(off)) for m, off in zip(part.measures, part.measure_start_offsets())}


def render_payload(comp: Composition) -> dict:
    evs = play_events(comp)
    return {"events": [e.to_dict() for e in evs], "total_seconds": float(comp.total_seconds),
            "measure_starts_s": measure_starts_seconds(comp)}
