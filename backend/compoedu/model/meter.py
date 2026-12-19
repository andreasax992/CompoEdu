"""Compases.

El prototipo v0.1 trataba 6/8, 9/8 y 12/8 como si cada pulso fuese una negra:
escribía 6 negras en un compás de 6/8 (capacidad real: 6 corcheas). Aquí la
capacidad de un compás es siempre ``numerator/denominator`` de redonda.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

VALID_DENOMINATORS = (1, 2, 4, 8, 16, 32, 64)


@dataclass(frozen=True)
class TimeSignature:
    numerator: int
    denominator: int
    # Compás aditivo (p. ej. 5/8 como 3+2): longitud de cada grupo en unidades 1/denominator.
    groups: tuple[int, ...] | None = None

    def __post_init__(self) -> None:
        if self.numerator < 1:
            raise ValueError("El numerador debe ser >= 1")
        if self.denominator not in VALID_DENOMINATORS:
            raise ValueError(f"Denominador no válido: {self.denominator}")
        if self.groups is not None:
            object.__setattr__(self, "groups", tuple(self.groups))
            if any(g < 1 for g in self.groups) or sum(self.groups) != self.numerator:
                raise ValueError(f"Los grupos {self.groups} deben sumar el numerador {self.numerator}")

    # -- capacidad -----------------------------------------------------
    @property
    def measure_length(self) -> Fraction:
        return Fraction(self.numerator, self.denominator)

    # -- clasificación -------------------------------------------------
    @property
    def is_additive(self) -> bool:
        return self.groups is not None

    @property
    def is_compound(self) -> bool:
        """Compuesto: denominador >= 8, numerador múltiplo de 3 y >= 6 (6/8, 9/8, 12/8).

        3/8 se trata como simple de 3 pulsos; para un solo pulso por compás usar ``groups=(3,)``.
        """
        return (
            self.groups is None
            and self.denominator >= 8
            and self.numerator % 3 == 0
            and self.numerator >= 6
        )

    # -- pulso ---------------------------------------------------------
    @property
    def beat_lengths(self) -> tuple[Fraction, ...]:
        if self.groups is not None:
            return tuple(Fraction(g, self.denominator) for g in self.groups)
        if self.is_compound:
            return (Fraction(3, self.denominator),) * (self.numerator // 3)
        return (Fraction(1, self.denominator),) * self.numerator

    @property
    def beat_offsets(self) -> tuple[Fraction, ...]:
        offsets, acc = [], Fraction(0)
        for length in self.beat_lengths:
            offsets.append(acc)
            acc += length
        return tuple(offsets)

    @property
    def beats_per_measure(self) -> int:
        return len(self.beat_lengths)

    def metric_level(self, offset: Fraction | int | str) -> int:
        """Nivel métrico de una posición dentro del compás.

        0 = primer tiempo; 1 = tiempo fuerte secundario (solo en compases de 4 pulsos,
        p. ej. el 3.er tiempo de 4/4 o de 12/8); 2 = otro pulso; 3 = subdivisión.
        Es una regla genérica; el análisis prosódico podrá refinarla por compás.
        """
        off = Fraction(offset)
        if not 0 <= off < self.measure_length:
            raise ValueError(f"Posición {off} fuera del compás {self}")
        offsets = self.beat_offsets
        if off == 0:
            return 0
        if off in offsets:
            if len(offsets) == 4 and offsets.index(off) == 2:
                return 1
            return 2
        return 3

    def __str__(self) -> str:
        base = f"{self.numerator}/{self.denominator}"
        return base + (f" ({'+'.join(map(str, self.groups))})" if self.groups else "")
