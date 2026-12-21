"""Alturas con ortografía.

Una altura no es solo un número MIDI: Mib4 y Re#4 suenan igual pero se
escriben distinto, y MusicXML/Sibelius necesitan la escritura correcta.
El prototipo v0.1 perdía esa información (escribía siempre con sostenidos).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

STEPS = "CDEFGAB"
_STEP_SEMITONES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_SOLFEGE_TO_STEP = {"do": "C", "re": "D", "mi": "E", "fa": "F", "sol": "G", "la": "A", "si": "B"}
_STEP_TO_SOLFEGE = {v: k.capitalize() for k, v in _SOLFEGE_TO_STEP.items()}
_ACCIDENTALS = {"": 0, "#": 1, "♯": 1, "##": 2, "x": 2, "b": -1, "♭": -1, "bb": -2}

_SHARP_SPELLING = {0: ("C", 0), 1: ("C", 1), 2: ("D", 0), 3: ("D", 1), 4: ("E", 0), 5: ("F", 0),
                   6: ("F", 1), 7: ("G", 0), 8: ("G", 1), 9: ("A", 0), 10: ("A", 1), 11: ("B", 0)}
_FLAT_SPELLING = {0: ("C", 0), 1: ("D", -1), 2: ("D", 0), 3: ("E", -1), 4: ("E", 0), 5: ("F", 0),
                  6: ("G", -1), 7: ("G", 0), 8: ("A", -1), 9: ("A", 0), 10: ("B", -1), 11: ("B", 0)}

_RE_SOLFEGE = re.compile(r"^(do|re|mi|fa|sol|la|si)(##|bb|[#b♯♭x]?)(-?\d+)$", re.IGNORECASE)
_RE_LETTER = re.compile(r"^([A-G])(##|bb|[#b♯♭x]?)(-?\d+)$")


def accidental_symbol(alter: int) -> str:
    return {0: "", 1: "#", 2: "##", -1: "b", -2: "bb"}[alter]


@dataclass(frozen=True)
class PitchClass:
    """Nombre de nota sin octava (para fundamentales de acorde, tónicas...)."""

    step: str
    alter: int = 0

    def __post_init__(self) -> None:
        if self.step not in STEPS:
            raise ValueError(f"Nota inválida: {self.step!r}")
        if not -2 <= self.alter <= 2:
            raise ValueError(f"Alteración fuera de rango (-2..2): {self.alter}")

    def __str__(self) -> str:
        return _STEP_TO_SOLFEGE[self.step] + accidental_symbol(self.alter)


@dataclass(frozen=True)
class Pitch:
    step: str
    alter: int = 0
    octave: int = 4  # notación científica: Do4 = 60

    def __post_init__(self) -> None:
        if self.step not in STEPS:
            raise ValueError(f"Nota inválida: {self.step!r}")
        if not -2 <= self.alter <= 2:
            raise ValueError(f"Alteración fuera de rango (-2..2): {self.alter}")
        if not -1 <= self.octave <= 9:
            raise ValueError(f"Octava fuera de rango (-1..9): {self.octave}")

    @property
    def midi(self) -> int:
        return 12 * (self.octave + 1) + _STEP_SEMITONES[self.step] + self.alter

    @property
    def frequency(self) -> float:
        """Frecuencia en Hz (A4 = 440). Es el único valor en coma flotante del modelo;
        no interviene en duraciones ni en validación."""
        return 440.0 * 2.0 ** ((self.midi - 69) / 12)

    @property
    def diatonic_index(self) -> int:
        """Posición en la escala de notas naturales (Do4 = 28). Permite contar intervalos genéricos."""
        return self.octave * 7 + STEPS.index(self.step)

    @property
    def pitch_class(self) -> PitchClass:
        return PitchClass(self.step, self.alter)

    def semitones_to(self, other: "Pitch") -> int:
        return other.midi - self.midi

    def steps_to(self, other: "Pitch") -> int:
        """Distancia diatónica (grados): Do4->Mi4 = 2, Do4->Do5 = 7."""
        return other.diatonic_index - self.diatonic_index

    @classmethod
    def from_midi(cls, midi: int, prefer: str = "sharp") -> "Pitch":
        """Altura desde MIDI. ``prefer`` ('sharp'|'flat') decide la ortografía de las teclas negras.
        Para ortografía según tonalidad, usar ``KeySignature.spell``."""
        if prefer not in ("sharp", "flat"):
            raise ValueError("prefer debe ser 'sharp' o 'flat'")
        table = _SHARP_SPELLING if prefer == "sharp" else _FLAT_SPELLING
        step, alter = table[midi % 12]
        return cls(step, alter, midi // 12 - 1)

    @classmethod
    def parse(cls, text: str) -> "Pitch":
        """Interpreta 'Do4', 'Sib3', 'Fa#5', 'Sol4', 'C4', 'Bb3', 'Eb4'..."""
        t = text.strip()
        m = _RE_SOLFEGE.match(t)
        if m:
            step = _SOLFEGE_TO_STEP[m.group(1).lower()]
        else:
            m = _RE_LETTER.match(t)
            if not m:
                raise ValueError(f"No se reconoce la altura: {text!r}")
            step = m.group(1)
        return cls(step, _ACCIDENTALS[m.group(2).lower()], int(m.group(3)))

    def __str__(self) -> str:
        return f"{_STEP_TO_SOLFEGE[self.step]}{accidental_symbol(self.alter)}{self.octave}"
