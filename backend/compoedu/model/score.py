"""Estructura de la partitura: Composition -> Part -> Measure -> voces -> eventos.

Tiempo: todo en redondas (``Fraction``). Los compases pueden ser incompletos
(anacrusa, compás final parcial) declarando ``actual_length`` de forma explícita.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from .duration import Duration
from .events import Event
from .key import KeySignature
from .meter import TimeSignature
from .pitch import PitchClass


@dataclass(frozen=True)
class Instrument:
    name: str
    midi_program: int = 0  # 0-127 (General MIDI, 0 = piano de cola)
    clef: str = "G"  # 'G' | 'F' | 'C'
    transposition: int = 0  # semitonos entre lo escrito y lo que suena

    def __post_init__(self) -> None:
        if not 0 <= self.midi_program <= 127:
            raise ValueError("midi_program debe estar entre 0 y 127")
        if self.clef not in ("G", "F", "C"):
            raise ValueError("clef debe ser 'G', 'F' o 'C'")


@dataclass(frozen=True)
class Tempo:
    """``bpm`` pulsos por minuto, donde cada pulso vale ``beat``."""

    beat: Duration
    bpm: Fraction

    def __post_init__(self) -> None:
        object.__setattr__(self, "bpm", Fraction(self.bpm))
        if self.bpm <= 0:
            raise ValueError("bpm debe ser positivo")

    @property
    def seconds_per_whole(self) -> Fraction:
        """Segundos que dura una redonda, exactos."""
        return Fraction(60) / (self.bpm * self.beat.value)

    def seconds(self, length: Fraction) -> Fraction:
        return Fraction(length) * self.seconds_per_whole


@dataclass(frozen=True)
class ChordSymbol:
    """Cifrado armónico en una posición del compás (la validación armónica es trabajo posterior)."""

    offset: Fraction
    root: PitchClass
    quality: str = "major"  # 'major', 'minor', 'dominant7', 'diminished'...
    bass: PitchClass | None = None  # distinto de root => inversión

    def __post_init__(self) -> None:
        object.__setattr__(self, "offset", Fraction(self.offset))
        if self.offset < 0:
            raise ValueError("offset no puede ser negativo")


@dataclass
class Measure:
    number: int
    voices: dict[int, list[Event]] = field(default_factory=dict)
    time_signature: TimeSignature | None = None  # None = igual que el compás anterior
    key_signature: KeySignature | None = None  # None = igual que el compás anterior
    actual_length: Fraction | None = None  # compás incompleto (anacrusa...)
    harmony: list[ChordSymbol] = field(default_factory=list)

    def voice_length(self, voice: int) -> Fraction:
        return sum((e.length for e in self.voices.get(voice, [])), Fraction(0))

    def events_with_offsets(self, voice: int) -> list[tuple[Fraction, Event]]:
        out, acc = [], Fraction(0)
        for e in self.voices.get(voice, []):
            out.append((acc, e))
            acc += e.length
        return out


@dataclass
class Part:
    id: str
    name: str
    instrument: Instrument
    measures: list[Measure] = field(default_factory=list)

    def time_signature_at(self, index: int) -> TimeSignature | None:
        for m in reversed(self.measures[: index + 1]):
            if m.time_signature is not None:
                return m.time_signature
        return None

    def key_signature_at(self, index: int) -> KeySignature | None:
        for m in reversed(self.measures[: index + 1]):
            if m.key_signature is not None:
                return m.key_signature
        return None

    def expected_length(self, index: int) -> Fraction | None:
        """Duración que debe ocupar cada voz del compás ``index``."""
        m = self.measures[index]
        if m.actual_length is not None:
            return Fraction(m.actual_length)
        ts = self.time_signature_at(index)
        return ts.measure_length if ts else None

    def measure_start_offsets(self) -> list[Fraction]:
        """Posición absoluta (en redondas) del inicio de cada compás."""
        offsets, acc = [], Fraction(0)
        for i in range(len(self.measures)):
            offsets.append(acc)
            acc += self.expected_length(i) or Fraction(0)
        return offsets


@dataclass
class Composition:
    title: str
    tempo: Tempo
    parts: list[Part] = field(default_factory=list)
    composer: str = ""
    language: str | None = None  # 'es', 'gl', 'es+gl'
    metadata: dict[str, Any] = field(default_factory=dict)  # nivel, trimestre, consigna...

    @property
    def total_length(self) -> Fraction:
        """Duración total en redondas (la de la parte más larga)."""
        best = Fraction(0)
        for p in self.parts:
            starts = p.measure_start_offsets()
            if starts:
                best = max(best, starts[-1] + (p.expected_length(len(starts) - 1) or Fraction(0)))
        return best

    @property
    def total_seconds(self) -> Fraction:
        return self.tempo.seconds(self.total_length)
