"""Restricciones rítmicas: esquema declarativo.

Las restricciones proceden de la consigna de la usuaria o de una plantilla
curricular (nunca de un catálogo cerrado) y son siempre **obligatorias**: el
validador las comprueba una a una y el generador no puede incumplirlas.

Convenciones:
* ``None`` = sin restricción. ``frozenset()`` en ``forbidden_*``/``required_*`` = vacío.
* Las figuras se identifican por su valor base exacto (1/4 = negra), no por nombre.
* Una figura *escrita* es la base de la ``Duration``; los puntillos y los grupos
  especiales se restringen aparte.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from ..model.duration import figure_name_es

FigureSet = frozenset[Fraction]

_BOOL_FIELDS = ("allow_tuplets", "allow_ties", "allow_syncopation", "allow_counterbeats", "allow_pickup")
_SET_FIELDS_OPTIONAL = ("allowed_note_figures", "allowed_rest_figures")
_SET_FIELDS = ("forbidden_note_figures", "forbidden_rest_figures", "required_note_figures", "required_rest_figures")


@dataclass(frozen=True)
class RhythmPattern:
    """Secuencia rítmica que debe aparecer, como valores sonoros exactos.

    ``items``: pares (duración sonora, es_silencio). ``scope``: ``'each_measure'`` (en cada compás
    completo) o ``'anywhere'`` (al menos una vez en la voz). ``voice``: voz donde se exige.
    """

    items: tuple[tuple[Fraction, bool], ...]
    scope: str = "each_measure"
    voice: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "items", tuple((Fraction(v), bool(r)) for v, r in self.items))
        if not self.items:
            raise ValueError("Un patrón rítmico necesita al menos un elemento")
        if any(v <= 0 for v, _ in self.items):
            raise ValueError("Las duraciones del patrón deben ser positivas")
        if self.scope not in ("each_measure", "anywhere"):
            raise ValueError("scope debe ser 'each_measure' o 'anywhere'")

    def describe(self) -> str:
        return " ".join(("s" if r else "n") + f"{v.numerator}/{v.denominator}" for v, r in self.items)


def _fs(values: Any) -> FigureSet:
    return frozenset(Fraction(v) for v in values)


@dataclass(frozen=True)
class RhythmConstraints:
    allowed_note_figures: FigureSet | None = None
    allowed_rest_figures: FigureSet | None = None
    forbidden_note_figures: FigureSet = frozenset()
    forbidden_rest_figures: FigureSet = frozenset()
    required_note_figures: FigureSet = frozenset()
    required_rest_figures: FigureSet = frozenset()
    max_dots: int | None = None
    allow_tuplets: bool | None = None
    allow_ties: bool | None = None
    allow_syncopation: bool | None = None
    allow_counterbeats: bool | None = None
    allow_pickup: bool | None = None
    patterns: tuple[RhythmPattern, ...] = ()

    def __post_init__(self) -> None:
        for name in _SET_FIELDS:
            object.__setattr__(self, name, _fs(getattr(self, name)))
        for name in _SET_FIELDS_OPTIONAL:
            v = getattr(self, name)
            object.__setattr__(self, name, None if v is None else _fs(v))
        object.__setattr__(self, "patterns", tuple(self.patterns))
        if self.max_dots is not None and self.max_dots < 0:
            raise ValueError("max_dots no puede ser negativo")

    # -- ¿hay algo que comprobar? -------------------------------------
    @property
    def is_empty(self) -> bool:
        return self == RhythmConstraints()

    # -- fusión (plantilla curricular + consigna de la usuaria) --------
    def merge(self, other: "RhythmConstraints") -> "RhythmConstraints":
        """Combina dos conjuntos de restricciones; el resultado es siempre tan estricto como ambos.

        Permitidas: intersección. Prohibidas y requeridas: unión. ``allow_*``: un ``False`` gana.
        ``max_dots``: el menor. Patrones: se acumulan.
        """

        def inter(a: FigureSet | None, b: FigureSet | None) -> FigureSet | None:
            return b if a is None else a if b is None else a & b

        def tri(a: bool | None, b: bool | None) -> bool | None:
            if a is False or b is False:
                return False
            return True if (a or b) else None

        dots = [d for d in (self.max_dots, other.max_dots) if d is not None]
        return RhythmConstraints(
            allowed_note_figures=inter(self.allowed_note_figures, other.allowed_note_figures),
            allowed_rest_figures=inter(self.allowed_rest_figures, other.allowed_rest_figures),
            forbidden_note_figures=self.forbidden_note_figures | other.forbidden_note_figures,
            forbidden_rest_figures=self.forbidden_rest_figures | other.forbidden_rest_figures,
            required_note_figures=self.required_note_figures | other.required_note_figures,
            required_rest_figures=self.required_rest_figures | other.required_rest_figures,
            max_dots=min(dots) if dots else None,
            patterns=self.patterns + tuple(p for p in other.patterns if p not in self.patterns),
            **{f: tri(getattr(self, f), getattr(other, f)) for f in _BOOL_FIELDS},
        )

    # -- conflictos internos -------------------------------------------
    def conflicts(self) -> list[str]:
        """Contradicciones que hacen la composición imposible (conviene avisar antes de generar)."""
        out: list[str] = []
        for kind, allowed, forbidden, required in (
            ("notas", self.allowed_note_figures, self.forbidden_note_figures, self.required_note_figures),
            ("silencios", self.allowed_rest_figures, self.forbidden_rest_figures, self.required_rest_figures),
        ):
            for f in sorted(required & forbidden):
                out.append(f"Se exige y se prohíbe a la vez la figura «{figure_name_es(f)}» ({kind}).")
            if allowed is not None:
                for f in sorted(required - allowed):
                    out.append(f"Se exige la figura «{figure_name_es(f)}» ({kind}) pero no está entre las permitidas.")
            if allowed is not None and not (allowed - forbidden):
                out.append(f"No queda ninguna figura permitida para {kind}.")
        return out

    # -- JSON ----------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        def fs(v: FigureSet | None) -> list[str] | None:
            return None if v is None else [f"{x.numerator}/{x.denominator}" for x in sorted(v)]

        d: dict[str, Any] = {name: fs(getattr(self, name)) for name in _SET_FIELDS_OPTIONAL + _SET_FIELDS}
        d["max_dots"] = self.max_dots
        for f in _BOOL_FIELDS:
            d[f] = getattr(self, f)
        d["patterns"] = [
            {"items": [[f"{v.numerator}/{v.denominator}", r] for v, r in p.items], "scope": p.scope, "voice": p.voice}
            for p in self.patterns
        ]
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "RhythmConstraints":
        kwargs: dict[str, Any] = {}
        for name in _SET_FIELDS_OPTIONAL + _SET_FIELDS:
            if d.get(name) is not None:
                kwargs[name] = _fs(d[name])
        kwargs["max_dots"] = d.get("max_dots")
        for f in _BOOL_FIELDS:
            kwargs[f] = d.get(f)
        kwargs["patterns"] = tuple(
            RhythmPattern(tuple((Fraction(v), r) for v, r in p["items"]), p.get("scope", "each_measure"), p.get("voice", 1))
            for p in d.get("patterns", [])
        )
        return cls(**kwargs)
