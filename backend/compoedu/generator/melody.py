"""Generador melódico determinista (con semilla): búsqueda con retroceso iterativa.

Solo se usan notas de la escala de la tonalidad (nunca cromáticas), dentro del ámbito. Los filtros
duros son las restricciones obligatorias (ámbito, grados, intervalos, salto máximo, dirección,
repeticiones, nota inicial y final); los pesos solo dan carácter melódico. La proporción mínima de
movimiento conjunto se favorece con pesos (o se impone si es del 100 %) y la comprueba después el
validador independiente.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from ..constraints.melody import MelodyConstraints
from ..model.interval import Interval
from ..model.key import KeySignature
from ..model.pitch import Pitch
from .rhythm import GenerationImpossible, _wshuffle

_STEP_WEIGHT = {1: 0.7, 2: 5.0, 3: 2.5, 4: 1.2, 5: 0.9, 6: 0.25, 7: 0.15, 8: 0.3}
NODE_BUDGET = 250_000


@dataclass
class MelodyPlan:
    """Estructura melódica sobre las notas sonoras (índices 0..n-1)."""

    n: int
    copy_pitch_of: dict[int, int] = field(default_factory=dict)  # índice destino -> índice origen
    preferred_end_degrees: dict[int, frozenset[int]] = field(default_factory=dict)  # final de frase deseado (blando)


def universe(key: KeySignature, rules: MelodyConstraints) -> list[Pitch]:
    lo, hi = rules.range_low, rules.range_high
    if lo is None and hi is None:
        lo, hi = key.degree(1, 4), key.degree(1, 5)
    elif lo is None:
        lo = Pitch.from_midi(hi.midi - 12)
    elif hi is None:
        hi = Pitch.from_midi(lo.midi + 12)
    pool = [p for octave in range(0, 9) for p in key.scale(octave) if lo.midi <= p.midi <= hi.midi]
    pool.sort(key=lambda p: p.diatonic_index)
    if rules.allowed_degrees is not None:
        pool = [p for p in pool if key.degree_of(p) in rules.allowed_degrees]
    return pool


def _end_ok(p: Pitch, key: KeySignature, degrees: frozenset[int] | None, classes) -> bool:
    if degrees is not None and key.degree_of(p) not in degrees:
        return False
    return classes is None or p.pitch_class in classes


def _hard_step_ok(prev: Pitch, cur: Pitch, rules: MelodyConstraints) -> bool:
    iv = Interval.between(prev, cur)
    if rules.allowed_intervals is not None and iv.name not in rules.allowed_intervals:
        return False
    if rules.max_generic_interval is not None and iv.generic > rules.max_generic_interval:
        return False
    if rules.direction == "up" and iv.direction < 0:
        return False
    if rules.direction == "down" and iv.direction > 0:
        return False
    if rules.allow_repeated_notes is False and iv.direction == 0:
        return False
    if rules.min_stepwise_ratio == 1 and not iv.is_conjunct:
        return False
    return True


def generate_pitches(key: KeySignature, rules: MelodyConstraints, plan: MelodyPlan, rng: random.Random) -> list[Pitch]:
    n = plan.n
    pool = universe(key, rules)
    if not pool:
        raise GenerationImpossible("No hay ninguna nota de la escala dentro del ámbito y los grados permitidos.", definitive=True)
    mid = (pool[0].diatonic_index + pool[-1].diatonic_index) / 2
    span = max(1, pool[-1].diatonic_index - pool[0].diatonic_index)

    explicit_first = rules.first_degrees is not None or rules.first_pitch_classes is not None
    explicit_last = rules.last_degrees is not None or rules.last_pitch_classes is not None
    fd, fc = (rules.first_degrees, rules.first_pitch_classes) if explicit_first else (frozenset({1, 3, 5}), None)
    ld, lc = (rules.last_degrees, rules.last_pitch_classes) if explicit_last else (frozenset({1}), None)
    first_pool = [p for p in pool if _end_ok(p, key, fd, fc)]
    last_pool = [p for p in pool if _end_ok(p, key, ld, lc)]
    if not first_pool:
        if explicit_first:
            raise GenerationImpossible("Ninguna nota del ámbito cumple la nota inicial exigida.", definitive=True)
        first_pool = pool
    if not last_pool:
        if explicit_last:
            raise GenerationImpossible("Ninguna nota del ámbito cumple la nota final exigida.", definitive=True)
        last_pool = pool

    # filtros estáticos por índice; un índice origen de copias hereda los filtros de sus copias
    def static_pool(i: int) -> set[Pitch] | None:
        out: set[Pitch] | None = None
        if i == 0:
            out = set(first_pool)
        if i == n - 1:
            out = set(last_pool) if out is None else out & set(last_pool)
        return out

    copies_of: dict[int, list[int]] = {}
    for dst, src in plan.copy_pitch_of.items():
        copies_of.setdefault(src, []).append(dst)

    def allowed_set(i: int) -> set[Pitch] | None:
        out = static_pool(i)
        for j in copies_of.get(i, []):
            sj = allowed_set(j)
            if sj is not None:
                out = sj if out is None else out & sj
        return out

    static = [allowed_set(i) for i in range(n)]
    seq: list[Pitch] = []

    def candidates(i: int):
        prev = seq[-1] if seq else None
        prev2 = seq[-2] if len(seq) > 1 else None
        if i in plan.copy_pitch_of:
            forced = seq[plan.copy_pitch_of[i]]
            ok = (static[i] is None or forced in static[i]) and (prev is None or _hard_step_ok(prev, forced, rules))
            return iter([forced] if ok else [])
        options = []
        pref = plan.preferred_end_degrees.get(i)
        for p in pool:
            if static[i] is not None and p not in static[i]:
                continue
            if prev is not None and not _hard_step_ok(prev, p, rules):
                continue
            w = 1.0
            if prev is not None:
                g = abs(p.diatonic_index - prev.diatonic_index) + 1
                w = _STEP_WEIGHT.get(g, 0.1)
                if rules.min_stepwise_ratio is not None and g <= 2:
                    w *= 3
                if prev2 is not None and abs(prev.diatonic_index - prev2.diatonic_index) >= 3:  # recuperar un salto
                    went_up = prev.diatonic_index > prev2.diatonic_index
                    if g == 2 and (p.diatonic_index < prev.diatonic_index) == went_up:
                        w *= 2.5
                if prev2 is not None and p == prev == prev2:
                    w *= 0.05
                if abs(prev.diatonic_index - mid) > span / 3 and abs(p.diatonic_index - mid) < abs(prev.diatonic_index - mid):
                    w *= 1.5
            if i == n - 2 and key.degree_of(p) in (2, 7):
                w *= 3
            if pref and key.degree_of(p) in pref:
                w *= 40  # preferencia blanda de final de frase: se prueba antes, pero no se impone
            options.append((p, w))
        return iter(_wshuffle(rng, options))

    stack = [candidates(0)]
    nodes = 0
    while stack:
        nodes += 1
        if nodes > NODE_BUDGET:
            raise GenerationImpossible("No se ha encontrado una melodía que cumpla todas las restricciones (búsqueda agotada).")
        try:
            p = next(stack[-1])
        except StopIteration:
            stack.pop()
            if seq:
                seq.pop()
            continue
        seq.append(p)
        if len(seq) == n:
            return seq
        stack.append(candidates(len(seq)))
    raise GenerationImpossible("Las restricciones melódicas son incompatibles entre sí: no existe ninguna melodía posible.", definitive=True)
