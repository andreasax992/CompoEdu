"""Restricciones melódicas: esquema declarativo (siempre obligatorias).

Convenciones: ``None`` = sin restricción. Los grados son los de la tonalidad vigente
(1 = tónica ... 7). La línea melódica es la de una voz (``voice``, por defecto la 1);
las notas ligadas cuentan como un solo sonido y los silencios no interrumpen la línea.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from ..model.pitch import Pitch, PitchClass

DIRECTIONS = (None, "up", "down")


def _opt_set(v: Any) -> frozenset | None:
    return None if v is None else frozenset(v)


@dataclass(frozen=True)
class MelodyConstraints:
    range_low: Pitch | None = None
    range_high: Pitch | None = None
    first_degrees: frozenset[int] | None = None
    last_degrees: frozenset[int] | None = None
    first_pitch_classes: frozenset[PitchClass] | None = None
    last_pitch_classes: frozenset[PitchClass] | None = None
    allowed_degrees: frozenset[int] | None = None
    allow_chromatic: bool | None = None
    allowed_intervals: frozenset[str] | None = None  # nombres exactos: '2M', '3m', '5J'...
    max_generic_interval: int | None = None  # salto máximo en grados: 5 = quinta
    direction: str | None = None  # 'up' = solo ascendente, 'down' = solo descendente
    allow_repeated_notes: bool | None = None
    min_stepwise_ratio: Fraction | None = None  # proporción mínima de movimiento conjunto (0..1)
    voice: int = 1

    def __post_init__(self) -> None:
        for name in ("first_degrees", "last_degrees", "allowed_degrees", "first_pitch_classes", "last_pitch_classes", "allowed_intervals"):
            object.__setattr__(self, name, _opt_set(getattr(self, name)))
        for name in ("first_degrees", "last_degrees", "allowed_degrees"):
            v = getattr(self, name)
            if v is not None and not all(isinstance(d, int) and 1 <= d <= 7 for d in v):
                raise ValueError(f"{name}: los grados deben estar entre 1 y 7")
        if self.direction not in DIRECTIONS:
            raise ValueError("direction debe ser None, 'up' o 'down'")
        if self.min_stepwise_ratio is not None:
            object.__setattr__(self, "min_stepwise_ratio", Fraction(self.min_stepwise_ratio))
            if not 0 <= self.min_stepwise_ratio <= 1:
                raise ValueError("min_stepwise_ratio debe estar entre 0 y 1")
        if self.max_generic_interval is not None and self.max_generic_interval < 1:
            raise ValueError("max_generic_interval debe ser >= 1")
        if self.voice < 1:
            raise ValueError("voice debe ser >= 1")

    @property
    def is_empty(self) -> bool:
        return self == MelodyConstraints(voice=self.voice)

    # -- fusión ---------------------------------------------------------
    def merge(self, other: "MelodyConstraints") -> "MelodyConstraints":
        """Combina dos conjuntos; el resultado es tan estricto como ambos.

        Ámbito: intersección. Conjuntos permitidos: intersección. Salto máximo: el menor.
        Proporción de movimiento conjunto: la mayor. ``allow_*``: un ``False`` gana.
        Lanza ``ValueError`` si las voces o las direcciones se contradicen.
        """
        if self.voice != other.voice:
            raise ValueError("No se pueden fusionar restricciones de voces distintas")
        if self.direction and other.direction and self.direction != other.direction:
            raise ValueError("Direcciones contradictorias: una exige solo ascendente y la otra solo descendente")

        def inter(a, b):
            return b if a is None else a if b is None else a & b

        def tri(a, b):
            return False if (a is False or b is False) else (True if (a or b) else None)

        def pick(vals, fn):
            vals = [v for v in vals if v is not None]
            return fn(vals) if vals else None

        return MelodyConstraints(
            range_low=pick([self.range_low, other.range_low], lambda v: max(v, key=lambda p: p.midi)),
            range_high=pick([self.range_high, other.range_high], lambda v: min(v, key=lambda p: p.midi)),
            first_degrees=inter(self.first_degrees, other.first_degrees),
            last_degrees=inter(self.last_degrees, other.last_degrees),
            first_pitch_classes=inter(self.first_pitch_classes, other.first_pitch_classes),
            last_pitch_classes=inter(self.last_pitch_classes, other.last_pitch_classes),
            allowed_degrees=inter(self.allowed_degrees, other.allowed_degrees),
            allow_chromatic=tri(self.allow_chromatic, other.allow_chromatic),
            allowed_intervals=inter(self.allowed_intervals, other.allowed_intervals),
            max_generic_interval=pick([self.max_generic_interval, other.max_generic_interval], min),
            direction=self.direction or other.direction,
            allow_repeated_notes=tri(self.allow_repeated_notes, other.allow_repeated_notes),
            min_stepwise_ratio=pick([self.min_stepwise_ratio, other.min_stepwise_ratio], max),
            voice=self.voice,
        )

    # -- conflictos ------------------------------------------------------
    def conflicts(self) -> list[str]:
        out: list[str] = []
        if self.range_low and self.range_high and self.range_low.midi > self.range_high.midi:
            out.append(f"Ámbito imposible: el límite grave ({self.range_low}) está por encima del agudo ({self.range_high}).")
        for label, deg in (("empezar", self.first_degrees), ("terminar", self.last_degrees)):
            if deg is not None and not deg:
                out.append(f"No queda ningún grado posible para {label}.")
            elif deg is not None and self.allowed_degrees is not None and not (deg & self.allowed_degrees):
                out.append(f"Se exige {label} en un grado que no está entre los permitidos.")
        if self.allowed_degrees is not None and not self.allowed_degrees:
            out.append("No queda ningún grado permitido.")
        if self.allowed_intervals is not None and not self.allowed_intervals:
            out.append("No queda ningún intervalo permitido.")
        if self.allow_repeated_notes and self.allowed_intervals is not None and "1J" not in self.allowed_intervals:
            out.append("Se admiten notas repetidas, pero el unísono (1J) no está entre los intervalos permitidos.")
        return out

    # -- JSON ------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        def pc(v):
            return None if v is None else sorted(({"step": p.step, "alter": p.alter} for p in v), key=lambda d: (d["step"], d["alter"]))

        return {
            "range_low": str(self.range_low) if self.range_low else None,
            "range_high": str(self.range_high) if self.range_high else None,
            "first_degrees": None if self.first_degrees is None else sorted(self.first_degrees),
            "last_degrees": None if self.last_degrees is None else sorted(self.last_degrees),
            "first_pitch_classes": pc(self.first_pitch_classes),
            "last_pitch_classes": pc(self.last_pitch_classes),
            "allowed_degrees": None if self.allowed_degrees is None else sorted(self.allowed_degrees),
            "allow_chromatic": self.allow_chromatic,
            "allowed_intervals": None if self.allowed_intervals is None else sorted(self.allowed_intervals),
            "max_generic_interval": self.max_generic_interval,
            "direction": self.direction,
            "allow_repeated_notes": self.allow_repeated_notes,
            "min_stepwise_ratio": None if self.min_stepwise_ratio is None else f"{self.min_stepwise_ratio.numerator}/{self.min_stepwise_ratio.denominator}",
            "voice": self.voice,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "MelodyConstraints":
        def pcs(v):
            return None if v is None else frozenset(PitchClass(x["step"], x["alter"]) for x in v)

        return cls(
            range_low=Pitch.parse(d["range_low"]) if d.get("range_low") else None,
            range_high=Pitch.parse(d["range_high"]) if d.get("range_high") else None,
            first_degrees=d.get("first_degrees"),
            last_degrees=d.get("last_degrees"),
            first_pitch_classes=pcs(d.get("first_pitch_classes")),
            last_pitch_classes=pcs(d.get("last_pitch_classes")),
            allowed_degrees=d.get("allowed_degrees"),
            allow_chromatic=d.get("allow_chromatic"),
            allowed_intervals=d.get("allowed_intervals"),
            max_generic_interval=d.get("max_generic_interval"),
            direction=d.get("direction"),
            allow_repeated_notes=d.get("allow_repeated_notes"),
            min_stepwise_ratio=Fraction(d["min_stepwise_ratio"]) if d.get("min_stepwise_ratio") else None,
            voice=d.get("voice", 1),
        )
