"""Ritmo a partir de una letra: reparte las sílabas en notas alineando tónicas con tiempos fuertes.

Programación dinámica exacta sobre una rejilla de 1/32 de redonda. Una nota por sílaba (silábico),
sin cruzar la barra de compás, sin síncopas salvo que se permitan, usando solo las figuras que
permite la consigna rítmica. Coste (menor es mejor):

* sílaba tónica: nivel métrico 0 → 0, 1 → 0,3, 2 → 0,8, subdivisión → 5;
* sílaba átona de palabra tónica: en el tiempo 1 → 2 (suena a acento falso), en tiempo fuerte
  secundario 0,8, el resto ~0; sílaba de palabra átona (artículo, preposición…): casi indiferente;
* final de verso: debe ser larga y acabar en pulso;
* preferencia de figuras (negra < corchea < blanca…) y un ruido pequeño con la semilla para variar.

Si no existe reparto exacto (las sílabas no llenan compases con las figuras permitidas), lanza
``GenerationImpossible``.
"""

from __future__ import annotations

import random
from fractions import Fraction

from ..constraints.rhythm import RhythmConstraints
from ..model.duration import Duration
from ..model.meter import TimeSignature
from ..prosody.es import Unit
from .rhythm import GenerationImpossible, Token, crosses_stronger_beat, note_candidates

GRID = 32
_FIG_COST = {Fraction(1, 4): 0.0, Fraction(1, 8): 0.3, Fraction(1, 2): 0.5, Fraction(1, 16): 0.8, Fraction(1): 2.0, Fraction(1, 32): 1.5}
_STRESSED = {0: 0.0, 1: 0.3, 2: 0.8, 3: 5.0}
_UNSTRESSED_TONIC = {0: 2.0, 1: 0.8, 2: 0.05, 3: 0.0}
_ATONIC = {0: 0.5, 1: 0.1, 2: 0.0, 3: 0.0}
MAX_BARS = 64


def rhythm_from_units(
    units: list[Unit], line_ends: set[int], ts: TimeSignature, rules: RhythmConstraints, rng: random.Random,
) -> list[list[Token]]:
    """``line_ends``: índices de unidad que cierran un verso. Devuelve los compases como fichas ('n', Duration)."""
    K = len(units)
    if K == 0:
        raise GenerationImpossible("La letra no tiene ninguna sílaba.")
    M = ts.measure_length * GRID
    if M.denominator != 1:
        raise GenerationImpossible(f"El compás {ts} no es compatible con la rejilla de 1/{GRID}.")
    Mu = int(M)
    cands = [(d, w) for d, w in note_candidates(rules) if (d.value * GRID).denominator == 1]
    if not cands:
        raise GenerationImpossible("Las figuras permitidas no se pueden usar para repartir sílabas.")
    avoid_sync = rules.allow_syncopation is not True
    beat_u = int(ts.beat_lengths[0] * GRID)
    tmax = Mu * MAX_BARS

    def level_of(t: int) -> int:
        return ts.metric_level(Fraction(t % Mu, GRID))

    options: dict[int, list[tuple[int, Duration, float]]] = {}  # t_local -> [(unidades, Duration, coste figura)]
    for t_local in range(Mu):
        row = []
        for d, _ in cands:
            du = int(d.value * GRID)
            if t_local + du > Mu:
                continue
            if avoid_sync and crosses_stronger_beat(ts, Fraction(t_local, GRID), d.value):
                continue
            row.append((du, d, _FIG_COST.get(d.base, 1.0) + (0.4 if d.dots else 0.0)))
        options[t_local] = row

    INF = float("inf")
    best: list[dict[int, tuple[float, int, Duration | None]]] = [dict() for _ in range(K + 1)]
    best[0][0] = (0.0, -1, None)
    noise = [[rng.random() * 0.15 for _ in range(32)] for _ in range(K)]
    for i in range(K):
        u = units[i]
        for t, (cost, _, _) in best[i].items():
            for du, d, fig_cost in options[t % Mu]:
                nt = t + du
                if nt > tmax:
                    continue
                lvl = level_of(t)
                if u.atonic:
                    c = _ATONIC[lvl]
                elif u.stressed:
                    c = _STRESSED[lvl]
                else:
                    c = _UNSTRESSED_TONIC[lvl]
                c += fig_cost + noise[i][(du + t) % 32]
                if i in line_ends or i == K - 1:
                    c += 1.5 if du < beat_u else 0.0
                    c += 0.8 if level_of(nt % Mu if nt % Mu else 0) > 2 and nt % Mu else 0.0
                total = cost + c
                if total < best[i + 1].get(nt, (INF,))[0]:
                    best[i + 1][nt] = (total, t, d)
    finals = [(c, t) for t, (c, _, _) in best[K].items() if t % Mu == 0 and t > 0]
    if not finals:
        raise GenerationImpossible("Con las figuras permitidas no se puede repartir esta letra llenando compases completos "
                                   "(prueba a permitir más figuras o a cambiar el compás).", definitive=True)
    _, t_end = min(finals)
    durs: list[Duration] = []
    t = t_end
    for i in range(K, 0, -1):
        _, prev_t, d = best[i][t]
        durs.append(d)  # type: ignore[arg-type]
        t = prev_t
    durs.reverse()
    bars: list[list[Token]] = []
    acc = Fraction(0)
    cur: list[Token] = []
    for d in durs:
        cur.append(("n", d))
        acc += d.value
        if acc == ts.measure_length:
            bars.append(cur)
            cur, acc = [], Fraction(0)
    assert not cur, "la programación dinámica garantiza compases completos"
    return bars

