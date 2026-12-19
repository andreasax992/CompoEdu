"""Constructores de partituras de prueba con una notación mínima.

Token: ``n4:Do4`` nota negra Do4; ``r8`` silencio de corchea; ``n2.:Mi4`` blanca con puntillo;
``n8t:Re4`` corchea de tresillo; prefijo ``<`` = fin de ligadura; sufijo ``>`` = inicio de ligadura.
"""

from fractions import Fraction as F

from compoedu.model import (
    Composition, Duration, Instrument, KeySignature, Measure, Note, Part, Pitch, Rest, Tempo,
    TimeSignature, Tuplet, check_integrity,
)


def ev(token: str):
    tie_stop = token.startswith("<")
    token = token.lstrip("<")
    tie_start = token.endswith(">")
    token = token.rstrip(">")
    head, _, pitch = token.partition(":")
    kind, spec = head[0], head[1:]
    tup = None
    if spec.endswith("t"):
        tup, spec = Tuplet(3, 2), spec[:-1]
    dots = spec.count(".")
    d = Duration(F(1, int(spec.replace(".", ""))), dots, tup)
    if kind == "r":
        return Rest(d)
    return Note(d, Pitch.parse(pitch or "Do4"), tie_start, tie_stop)


def build(measures, ts=(4, 4), key="Do mayor", pickup=None, voices=None, check=True):
    """``measures``: lista de listas de tokens (voz 1). ``voices``: {nº voz: lista de compases} para más voces."""
    voice_map = {1: measures}
    if voices:
        voice_map.update(voices)
    n = max(len(v) for v in voice_map.values())
    ms = []
    for i in range(n):
        m = Measure(i, {v: [ev(t) for t in bars[i]] for v, bars in voice_map.items() if i < len(bars)})
        m.number = i if pickup is not None else i + 1
        if i == 0:
            m.time_signature = TimeSignature(*ts)
            m.key_signature = KeySignature.from_name(key)
            if pickup is not None:
                m.actual_length = F(pickup)
        ms.append(m)
    comp = Composition("test", Tempo(Duration.from_name("negra"), 100),
                       [Part("P1", "Melodía", Instrument("Voz", 52), ms)])
    if check:
        assert check_integrity(comp) == [], [str(i) for i in check_integrity(comp)]
    return comp
