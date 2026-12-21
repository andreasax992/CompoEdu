"""Eventos que pueblan una voz: notas, silencios y acordes.

Son inmutables (``frozen``): editar es sustituir un evento por otro, lo que
simplifica deshacer/rehacer y el historial de versiones.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from .duration import Duration
from .pitch import Pitch

SYLLABIC_VALUES = ("single", "begin", "middle", "end")


@dataclass(frozen=True)
class Lyric:
    """Sílaba asociada a una nota (la silabificación en sí es trabajo del motor de prosodia)."""

    text: str
    syllabic: str = "single"
    verse: int = 1
    extend: bool = False  # melisma: la sílaba continúa en las notas siguientes
    stress: bool | None = None  # sílaba tónica según el analizador de prosodia (None = no analizada)

    def __post_init__(self) -> None:
        if self.syllabic not in SYLLABIC_VALUES:
            raise ValueError(f"syllabic debe ser uno de {SYLLABIC_VALUES}")
        if self.verse < 1:
            raise ValueError("verse debe ser >= 1")


@dataclass(frozen=True)
class Event:
    duration: Duration

    @property
    def length(self) -> Fraction:
        return self.duration.value


@dataclass(frozen=True)
class Rest(Event):
    measure_rest: bool = False  # silencio de compás completo


@dataclass(frozen=True)
class Note(Event):
    pitch: Pitch
    tie_start: bool = False
    tie_stop: bool = False
    lyric: Lyric | None = None


@dataclass(frozen=True)
class Chord(Event):
    pitches: tuple[Pitch, ...]
    tie_start: bool = False
    tie_stop: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "pitches", tuple(sorted(self.pitches, key=lambda p: p.midi)))
        if len(self.pitches) < 2:
            raise ValueError("Un acorde necesita al menos dos alturas")


def tie_key(event: Event) -> tuple[Pitch, ...] | None:
    """Alturas que una ligadura debe conservar, o None si el evento no puede ligarse."""
    if isinstance(event, Note):
        return (event.pitch,)
    if isinstance(event, Chord):
        return event.pitches
    return None
