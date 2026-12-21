"""Tonalidades y modos.

La tonalidad se define por su armadura (``fifths``: -7..7) y su modo. La
ortografía de cada grado sale de la armadura, de modo que Sib mayor da
Sib-Do-Re-Mib-Fa-Sol-La (y nunca Re# en lugar de Mib, como hacía el
prototipo v0.1).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .pitch import STEPS, Pitch, PitchClass, accidental_symbol, _ACCIDENTALS, _SOLFEGE_TO_STEP, _STEP_TO_SOLFEGE

_SHARP_ORDER = "FCGDAEB"
_FLAT_ORDER = "BEADGCF"

# Posición de la tónica del modo respecto a la tónica mayor con la misma armadura,
# medida en quintas sobre la línea de quintas (Do=0, Sol=1, Re=2, ...).
MODE_OFFSET = {
    "major": 0,
    "dorian": 2,
    "phrygian": 4,
    "lydian": -1,
    "mixolydian": 1,
    "minor": 3,
    "locrian": 5,
}
_MODE_NAMES_ES = {
    "mayor": "major", "menor": "minor", "dorico": "dorian", "frigio": "phrygian",
    "lidio": "lydian", "mixolidio": "mixolydian", "locrio": "locrian",
}
_MODE_TO_ES = {v: k for k, v in _MODE_NAMES_ES.items()}
_MODE_TO_ES["dorian"] = "dórico"


def _line_pitch_class(n: int) -> PitchClass:
    """Nota de la línea de quintas: 0=Do, 1=Sol, -1=Fa, 6=Fa#, -2=Sib..."""
    letter = "FCGDAEB"[(n + 1) % 7]
    alter = (n + 1) // 7
    return PitchClass(letter, alter)


def _strip(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")


@dataclass(frozen=True)
class KeySignature:
    fifths: int
    mode: str = "major"

    def __post_init__(self) -> None:
        if not -7 <= self.fifths <= 7:
            raise ValueError(f"Armadura fuera de rango (-7..7): {self.fifths}")
        if self.mode not in MODE_OFFSET:
            raise ValueError(f"Modo desconocido: {self.mode!r}")

    # -- tónica y armadura --------------------------------------------
    @property
    def tonic(self) -> PitchClass:
        return _line_pitch_class(self.fifths + MODE_OFFSET[self.mode])

    def alter_for_step(self, step: str) -> int:
        if self.fifths > 0 and step in _SHARP_ORDER[: self.fifths]:
            return 1
        if self.fifths < 0 and step in _FLAT_ORDER[: -self.fifths]:
            return -1
        return 0

    # -- escala --------------------------------------------------------
    def scale(self, tonic_octave: int = 4) -> list[Pitch]:
        """Los 7 grados ascendentes desde la tónica, con la ortografía de la armadura."""
        t = self.tonic
        start = STEPS.index(t.step)
        out = []
        for i in range(7):
            idx = start + i
            step = STEPS[idx % 7]
            out.append(Pitch(step, self.alter_for_step(step), tonic_octave + idx // 7))
        return out

    def degree(self, n: int, tonic_octave: int = 4) -> Pitch:
        """Grado n (1 = tónica; admite >7 y <1 para otras octavas)."""
        octave_shift, idx = divmod(n - 1, 7)
        base = self.scale(tonic_octave)[idx]
        return Pitch(base.step, base.alter, base.octave + octave_shift)

    def contains(self, pitch: Pitch) -> bool:
        return pitch.alter == self.alter_for_step(pitch.step)

    def degree_of(self, pitch: Pitch) -> int | None:
        """Grado (1-7) de una altura dentro de la tonalidad, o None si es cromática."""
        if not self.contains(pitch):
            return None
        return (STEPS.index(pitch.step) - STEPS.index(self.tonic.step)) % 7 + 1

    def spell(self, midi: int) -> Pitch:
        """Altura MIDI escrita según esta tonalidad. Las notas cromáticas usan
        sostenidos en armaduras de sostenidos (o Do) y bemoles en las de bemoles."""
        for octave in range(-1, 10):
            for p in self.scale(octave):
                if p.midi == midi:
                    return p
        return Pitch.from_midi(midi, prefer="flat" if self.fifths < 0 else "sharp")

    # -- nombres -------------------------------------------------------
    @property
    def name(self) -> str:
        return f"{self.tonic} {_MODE_TO_ES[self.mode]}"

    @classmethod
    def from_name(cls, text: str) -> "KeySignature":
        """'Sib mayor', 'La menor', 'Do# menor', 'Re dórico', 'Sol mayor'..."""
        parts = _strip(text).split()
        if len(parts) != 2:
            raise ValueError(f"Tonalidad no reconocida: {text!r} (esperado: 'Sib mayor')")
        tonic_txt, mode_txt = parts
        m = re.match(r"^(do|re|mi|fa|sol|la|si)(##|bb|[#b]?)$", tonic_txt)
        if not m or mode_txt not in _MODE_NAMES_ES:
            raise ValueError(f"Tonalidad no reconocida: {text!r}")
        target = PitchClass(_SOLFEGE_TO_STEP[m.group(1)], _ACCIDENTALS[m.group(2)])
        mode = _MODE_NAMES_ES[mode_txt]
        for n in range(-15, 20):  # quintas cuya nota tiene alteración entre -2 y +2
            if _line_pitch_class(n) == target:
                fifths = n - MODE_OFFSET[mode]
                if abs(fifths) > 7:
                    raise ValueError(f"{text!r} exigiría {abs(fifths)} alteraciones (máximo 7)")
                return cls(fifths, mode)
        raise ValueError(f"Tonalidad no representable: {text!r}")

    def __str__(self) -> str:
        return self.name
