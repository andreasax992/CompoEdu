"""Intervalos melódicos con número genérico y calidad.

Con solo semitonos no se distingue una 3.ª menor (Do-Mib) de una 2.ª aumentada
(Do-Re#). Aquí el intervalo se calcula sobre la escritura (``Pitch``): número
genérico por grados de la escala, calidad por semitonos.

Calidades: J justa, M mayor, m menor, A aumentada, AA doblemente aumentada,
d disminuida, dd doblemente disminuida. Nombre: «3M», «5J», «4A», «9M»...
"""

from __future__ import annotations

from dataclasses import dataclass

from .pitch import Pitch

_REF_SEMITONES = {1: 0, 2: 2, 3: 4, 4: 5, 5: 7, 6: 9, 7: 11, 8: 12}  # mayor o justo
_PERFECT = {1, 4, 5, 8}
_Q_PERFECT = {0: "J", 1: "A", 2: "AA", -1: "d", -2: "dd"}
_Q_IMPERFECT = {0: "M", -1: "m", 1: "A", 2: "AA", -2: "d", -3: "dd"}


@dataclass(frozen=True)
class Interval:
    generic: int  # 1 = unísono, 2 = segunda, ..., 8 = octava, 9 = novena...
    quality: str
    direction: int  # +1 ascendente, -1 descendente, 0 unísono exacto
    semitones: int  # valor absoluto

    @property
    def name(self) -> str:
        return f"{self.generic}{self.quality}"

    @property
    def is_conjunct(self) -> bool:
        """Movimiento conjunto: repetición de nota o grado conjunto (hasta una 2.ª). Salto: 3.ª o más."""
        return self.generic <= 2

    @classmethod
    def between(cls, a: Pitch, b: Pitch) -> "Interval":
        steps = b.diatonic_index - a.diatonic_index
        semis = b.midi - a.midi
        sign = 1 if (steps > 0 or (steps == 0 and semis >= 0)) else -1
        ast, asm = abs(steps), sign * semis
        octaves, rem = divmod(ast, 7)
        simple = rem + 1  # Do–Do5: octaves=1 y simple=1; la tabla de calidades de 1 y 8 es la misma, no hace falta distinguirlas
        diff = (asm - 12 * octaves) - _REF_SEMITONES[simple]
        table = _Q_PERFECT if simple in _PERFECT else _Q_IMPERFECT
        quality = table.get(diff, f"{diff:+d}")
        direction = 0 if steps == 0 and semis == 0 else sign
        return cls(ast + 1, quality, direction, abs(semis))

    def __str__(self) -> str:
        arrow = {1: "↑", -1: "↓", 0: ""}[self.direction]
        return f"{self.name}{arrow}"
