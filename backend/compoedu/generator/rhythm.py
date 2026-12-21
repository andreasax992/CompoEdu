"""Generador rítmico determinista (con semilla).

Construye cada compás por búsqueda con retroceso, de modo que las restricciones obligatorias se
cumplen por construcción: figuras permitidas/prohibidas, puntillos, grupos de valoración especial,
síncopas, contratiempos, figuras exigidas. El resultado se comprueba después con el validador
independiente; este módulo nunca relaja una restricción obligatoria.

Valores por defecto cuando la consigna no dice nada (pedagógicos, no impuestos): figuras desde la
redonda hasta la corchea, un puntillo, sin síncopas, sin ligaduras, sin grupos especiales y sin silencios.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from fractions import Fraction

from ..constraints.rhythm import RhythmConstraints
from ..model.duration import Duration, Tuplet, figure_name_es
from ..model.meter import TimeSignature

Token = tuple[str, Duration]  # ('n' | 'r', duración)

DEFAULT_FIGURES = frozenset({Fraction(1), Fraction(1, 2), Fraction(1, 4), Fraction(1, 8)})
_BASE_WEIGHT = {Fraction(1): 0.5, Fraction(1, 2): 2.0, Fraction(1, 4): 5.0, Fraction(1, 8): 3.0,
                Fraction(1, 16): 1.4, Fraction(1, 32): 0.5, Fraction(2): 0.05, Fraction(1, 64): 0.2, Fraction(1, 128): 0.1}
_DOT_WEIGHT = {0: 1.0, 1: 0.35, 2: 0.05, 3: 0.01}


class GenerationImpossible(ValueError):
    """No se puede generar. ``definitive``: otra semilla no lo arreglaría (la imposibilidad no depende del azar)."""

    def __init__(self, message: str, conflicts: list[str] | tuple[str, ...] = (), definitive: bool = False):
        super().__init__(message)
        self.conflicts = list(conflicts)
        self.definitive = definitive


def crosses_stronger_beat(ts: TimeSignature, t: Fraction, d: Fraction) -> bool:
    """Mismo criterio que el validador: hay un pulso más fuerte que el ataque dentro de (t, t+d)."""
    level = ts.metric_level(t)
    if level == 0:
        return False
    return any(t < b < t + d and ts.metric_level(b) < level for b in ts.beat_offsets)


def _figures(rules: RhythmConstraints, kind: str) -> list[Fraction]:
    allowed = rules.allowed_note_figures if kind == "n" else rules.allowed_rest_figures
    forbidden = rules.forbidden_note_figures if kind == "n" else rules.forbidden_rest_figures
    return sorted(((allowed if allowed is not None else DEFAULT_FIGURES) - forbidden), reverse=True)


def note_candidates(rules: RhythmConstraints, *, tuplets: bool = False) -> list[tuple[Duration, float]]:
    max_dots = 1 if rules.max_dots is None else rules.max_dots
    out = []
    for base in _figures(rules, "n"):
        for dots in range(0, min(max_dots, 3) + 1):
            out.append((Duration(base, dots), _BASE_WEIGHT.get(base, 0.1) * _DOT_WEIGHT[dots]))
    return out


def explain_unfillable(ts: TimeSignature, rules: RhythmConstraints) -> str:
    figs = ", ".join(figure_name_es(f) for f in _figures(rules, "n")) or "ninguna"
    dots = "sin puntillos" if rules.max_dots == 0 else "con puntillos" if rules.max_dots else "con un puntillo como máximo"
    return f"Con las figuras permitidas ({figs}; {dots}) no se puede llenar exactamente un compás de {ts}."


@dataclass
class _Ctx:
    ts: TimeSignature
    rules: RhythmConstraints
    rng: random.Random
    notes: list[tuple[Duration, float]]
    rest_figs: list[Fraction]
    avoid_sync: bool
    tuplet_bases: list[Fraction]
    last_measure: bool
    budget: int = 6000


def _wshuffle(rng: random.Random, items: list[tuple[object, float]]) -> list[object]:
    keyed = [(rng.random() ** (1.0 / max(w, 1e-9)), it) for it, w in items]
    keyed.sort(key=lambda x: -x[0])
    return [it for _, it in keyed]


def fill_measure(
    ts: TimeSignature, rules: RhythmConstraints, rng: random.Random, *,
    required_notes: frozenset[Fraction] = frozenset(), required_rests: frozenset[Fraction] = frozenset(),
    last_measure: bool = False,
) -> list[Token] | None:
    M = ts.measure_length
    notes = note_candidates(rules, tuplets=rules.allow_tuplets is True)
    rest_figs = [f for f in _figures(rules, "r") if f in required_rests]
    tuplet_bases = [b for b in (Fraction(1, 4), Fraction(1, 8), Fraction(1, 16)) if b in {d.base for d, _ in notes}] \
        if rules.allow_tuplets is True else []
    ctx = _Ctx(ts, rules, rng, notes, rest_figs, rules.allow_syncopation is not True, tuplet_bases, last_measure)
    seq: list[Token] = []
    used_n: set[Fraction] = set()
    used_r: set[Fraction] = set()

    def counterbeat_blocked(t: Fraction) -> bool:
        if rules.allow_counterbeats is not False or not seq or seq[-1][0] != "r":
            return False
        return ts.metric_level(t) == 3

    def rec(t: Fraction) -> bool:
        ctx.budget -= 1
        if ctx.budget < 0:
            return False
        if t == M:
            return required_notes <= used_n and required_rests <= used_r
        options: list[tuple[tuple, float]] = []
        for d, w in ctx.notes:
            v = d.value
            if t + v > M or (ctx.avoid_sync and crosses_stronger_beat(ts, t, v)) or counterbeat_blocked(t):
                continue
            wt = w * (1.5 if ((t + v) % ts.beat_lengths[0] == 0) else 1.0)
            if ctx.last_measure:
                wt *= 1 + 4 * float(v / M)
            if d.base in required_notes and d.base not in used_n:
                wt *= 3
            options.append((("n", d), wt))
        if t > 0:
            for f in ctx.rest_figs:
                if f not in used_r and t + f <= M and not (ctx.avoid_sync and crosses_stronger_beat(ts, t, f)):
                    options.append((("r", Duration(f)), 8.0))
        for b in ctx.tuplet_bases:
            total = 2 * b
            if t + total <= M and t % total == 0 and not crosses_stronger_beat(ts, t, total) and not counterbeat_blocked(t):
                options.append((("t", Duration(b, 0, Tuplet(3, 2))), 1.2))
        for kind, d in _wshuffle(rng, options):  # type: ignore[misc]
            if kind == "t":
                seq.extend([("n", d)] * 3)
                advance = 2 * d.base
                if rec(t + advance):
                    return True
                del seq[-3:]
                continue
            seq.append((kind, d))
            was_n = was_r = False
            if kind == "n" and d.base not in used_n:
                used_n.add(d.base); was_n = True
            if kind == "r" and d.base not in used_r:
                used_r.add(d.base); was_r = True
            if rec(t + d.value):
                return True
            seq.pop()
            if was_n:
                used_n.discard(d.base)
            if was_r:
                used_r.discard(d.base)
        return False

    return list(seq) if rec(Fraction(0)) else None


def generate_bars(
    ts: TimeSignature, rules: RhythmConstraints, bars: int, rng: random.Random,
    copy_rhythm_of: dict[int, int] | None = None,
) -> list[list[Token]]:
    """Ritmo de ``bars`` compases. ``copy_rhythm_of``: {compás destino: compás origen} (formas con repetición)."""
    copy_rhythm_of = copy_rhythm_of or {}
    free = [i for i in range(bars) if i not in copy_rhythm_of]
    req_n, req_r = sorted(rules.required_note_figures), sorted(rules.required_rest_figures)
    designated: dict[int, tuple[set[Fraction], set[Fraction]]] = {i: (set(), set()) for i in free}
    pool = [i for i in free if i != bars - 1] or free
    for k, f in enumerate(req_n):
        designated[pool[(k * 2 + 1) % len(pool) if len(pool) > 1 else 0]][0].add(f)
    for k, f in enumerate(req_r):
        designated[pool[(k * 2 + 2) % len(pool) if len(pool) > 1 else 0]][1].add(f)

    out: list[list[Token] | None] = [None] * bars
    plain = fill_measure(ts, rules, rng)
    if plain is None:
        raise GenerationImpossible(explain_unfillable(ts, rules), definitive=True)
    for i in free:
        rn, rr = frozenset(designated[i][0]), frozenset(designated[i][1])
        measure = None
        for _ in range(6):
            measure = fill_measure(ts, rules, rng, required_notes=rn, required_rests=rr, last_measure=(i == bars - 1))
            if measure is not None:
                break
        if measure is None:
            names = ", ".join(figure_name_es(f) for f in sorted(rn | rr))
            raise GenerationImpossible(f"No se puede incluir en un compás de {ts} lo que se exige ({names}) respetando el resto de restricciones.", definitive=True)
        out[i] = measure
    for dst, src in copy_rhythm_of.items():
        out[dst] = list(out[src])  # type: ignore[arg-type]
    return [m for m in out if m is not None]
