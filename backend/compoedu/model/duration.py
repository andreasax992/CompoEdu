"""Duraciones musicales exactas.

Unidad: la redonda vale 1. Todo valor es un ``fractions.Fraction``; no se usa
nunca ``float`` para duraciones ni posiciones.

Una ``Duration`` separa dos cosas que el prototipo v0.1 mezclaba:

* la figura escrita (base + puntillos), y
* el grupo de valoración especial (tresillo, quintillo...), que altera el
  valor sonoro sin cambiar la figura escrita.

``Duration.value`` es siempre la duración sonora exacta.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

MAX_DOTS = 3

# base (en redondas) -> nombre MusicXML <type>
_XML_TYPE: dict[Fraction, str] = {
    Fraction(2): "breve",
    Fraction(1): "whole",
    Fraction(1, 2): "half",
    Fraction(1, 4): "quarter",
    Fraction(1, 8): "eighth",
    Fraction(1, 16): "16th",
    Fraction(1, 32): "32nd",
    Fraction(1, 64): "64th",
    Fraction(1, 128): "128th",
}

# nombre -> base. Admite castellano y los nombres de MusicXML.
_NAMES: dict[str, Fraction] = {
    "cuadrada": Fraction(2),
    "redonda": Fraction(1),
    "blanca": Fraction(1, 2),
    "negra": Fraction(1, 4),
    "corchea": Fraction(1, 8),
    "semicorchea": Fraction(1, 16),
    "fusa": Fraction(1, 32),
    "semifusa": Fraction(1, 64),
    "garrapatea": Fraction(1, 128),
}
# base -> nombre en castellano (para mensajes al usuario); se calcula antes de añadir los alias MusicXML
_ES_NAME: dict[Fraction, str] = {base: name for name, base in _NAMES.items()}
_NAMES.update({name: base for base, name in _XML_TYPE.items()})


def figure_name_es(base: Fraction | int | str) -> str:
    """Nombre en castellano de la figura de valor ``base`` (1/4 -> 'negra')."""
    return _ES_NAME[Fraction(base)]


def figure_base_from_name(name: str) -> Fraction:
    """Valor base de una figura por nombre (castellano o MusicXML)."""
    key = name.strip().lower()
    if key not in _NAMES:
        raise ValueError(f"Figura desconocida: {name!r}")
    return _NAMES[key]


@dataclass(frozen=True)
class Tuplet:
    """Grupo de valoración especial: ``actual`` figuras ocupan el tiempo de ``normal``.

    Tresillo = Tuplet(3, 2); quintillo = Tuplet(5, 4); dosillo = Tuplet(2, 3).
    """

    actual: int
    normal: int

    def __post_init__(self) -> None:
        if self.actual < 2 or self.normal < 1:
            raise ValueError(f"Grupo de valoración especial inválido: {self.actual}:{self.normal}")
        if self.actual == self.normal:
            raise ValueError("Un grupo de valoración especial con igual número no modifica nada")

    @property
    def ratio(self) -> Fraction:
        return Fraction(self.normal, self.actual)


# Grupos que Duration.from_fraction intenta reconocer, por orden de preferencia.
TUPLET_CANDIDATES: tuple[Tuplet, ...] = (
    Tuplet(3, 2),
    Tuplet(5, 4),
    Tuplet(6, 4),
    Tuplet(7, 4),
    Tuplet(9, 8),
    Tuplet(2, 3),
    Tuplet(4, 3),
)


def _dot_factor(dots: int) -> Fraction:
    # 1 + 1/2 + ... + 1/2^dots
    return 2 - Fraction(1, 2**dots)


@dataclass(frozen=True)
class Duration:
    base: Fraction
    dots: int = 0
    tuplet: Tuplet | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "base", Fraction(self.base))
        if self.base not in _XML_TYPE:
            raise ValueError(f"Figura no representable: base={self.base}")
        if not 0 <= self.dots <= MAX_DOTS:
            raise ValueError(f"Número de puntillos fuera de rango (0-{MAX_DOTS}): {self.dots}")

    # -- valor ---------------------------------------------------------
    @property
    def value(self) -> Fraction:
        """Duración sonora exacta, en redondas."""
        v = self.base * _dot_factor(self.dots)
        return v * self.tuplet.ratio if self.tuplet else v

    @property
    def xml_type(self) -> str:
        return _XML_TYPE[self.base]

    # -- constructores -------------------------------------------------
    @classmethod
    def from_name(cls, name: str, dots: int = 0, tuplet: Tuplet | None = None) -> "Duration":
        key = name.strip().lower()
        if key not in _NAMES:
            raise ValueError(f"Figura desconocida: {name!r}")
        return cls(_NAMES[key], dots, tuplet)

    @classmethod
    def from_fraction(cls, value: Fraction | int | str, *, allow_tuplets: bool = True) -> "Duration":
        """Representa ``value`` como una sola figura (con puntillos y/o grupo especial).

        Prefiere la representación con menos puntillos y sin grupo especial.
        Lanza ``ValueError`` si ningún valor único lo representa (p. ej. 5/8,
        que exige una ligadura: ver :meth:`decompose`).
        """
        v = Fraction(value)
        if v <= 0:
            raise ValueError("La duración debe ser positiva")
        # Un valor con denominador potencia de 2 se escribe sin grupo especial: si no cabe en una
        # figura (p. ej. 5/8), la solución musical es ligar figuras (ver ``decompose``), no inventar
        # un seisillo con triple puntillo que casualmente sume lo mismo.
        is_binary = v.denominator & (v.denominator - 1) == 0
        options: tuple[Tuplet | None, ...] = (None,)
        if allow_tuplets and not is_binary:
            options += TUPLET_CANDIDATES
        for tup in options:
            target = v / tup.ratio if tup else v
            for dots in range(MAX_DOTS + 1):
                base = target / _dot_factor(dots)
                if base in _XML_TYPE:
                    return cls(base, dots, tup)
        raise ValueError(f"{v} no es representable con una única figura")

    @staticmethod
    def decompose(value: Fraction | int | str) -> list["Duration"]:
        """Descompone un valor diádico en figuras que se unen con ligadura.

        Ejemplo: 5/8 -> [blanca, corchea]. No admite valores con grupo
        especial (no diádicos): lanza ``ValueError``.
        """
        v = Fraction(value)
        if v <= 0:
            raise ValueError("La duración debe ser positiva")
        candidates = sorted(
            ((base * _dot_factor(d), base, d) for base in _XML_TYPE for d in range(MAX_DOTS + 1)),
            key=lambda t: (-t[0], t[2]),
        )
        pieces: list[Duration] = []
        remaining = v
        while remaining > 0:
            for val, base, dots in candidates:
                if val <= remaining:
                    pieces.append(Duration(base, dots))
                    remaining -= val
                    break
            else:
                raise ValueError(f"{v} no es descomponible en figuras ligadas (no es múltiplo de 1/128)")
        return pieces

    def __str__(self) -> str:
        s = self.xml_type + "." * self.dots
        if self.tuplet:
            s += f" ({self.tuplet.actual}:{self.tuplet.normal})"
        return f"{s} = {self.value}"


def total(durations: "list[Duration] | tuple[Duration, ...]") -> Fraction:
    """Suma exacta de duraciones."""
    return sum((d.value for d in durations), Fraction(0))
