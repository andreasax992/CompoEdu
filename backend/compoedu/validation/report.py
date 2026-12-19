"""Informe de validación común a todos los validadores."""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction


@dataclass(frozen=True)
class Violation:
    code: str
    message: str
    part_id: str | None = None
    measure: int | None = None
    voice: int | None = None
    offset: Fraction | None = None  # posición dentro del compás, en redondas
    severity: str = "error"  # 'error' = restricción obligatoria incumplida

    def __str__(self) -> str:
        where = []
        if self.part_id is not None:
            where.append(f"parte {self.part_id}")
        if self.measure is not None:
            where.append(f"compás {self.measure}")
        if self.voice is not None:
            where.append(f"voz {self.voice}")
        if self.offset is not None:
            where.append(f"pos. {self.offset.numerator}/{self.offset.denominator}")
        return f"[{self.code}] {', '.join(where)}: {self.message}" if where else f"[{self.code}] {self.message}"


@dataclass
class ValidationReport:
    violations: list[Violation] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True si no hay ninguna restricción obligatoria incumplida."""
        return not any(v.severity == "error" for v in self.violations)

    def codes(self) -> list[str]:
        return sorted({v.code for v in self.violations})

    def by_code(self, code: str) -> list[Violation]:
        return [v for v in self.violations if v.code == code]

    def extend(self, other: "ValidationReport") -> None:
        self.violations.extend(other.violations)

    def __str__(self) -> str:
        if self.ok:
            return "Sin incumplimientos."
        return "\n".join(str(v) for v in self.violations)
