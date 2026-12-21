"""Serialización JSON del modelo, sin pérdida.

Las fracciones viajan como cadenas "n/d" (p. ej. "1/4"): jamás como decimales.
Es el formato que usarán la API, IndexedDB, PostgreSQL y el historial de versiones.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Any

from .duration import Duration, Tuplet
from .events import Chord, Event, Lyric, Note, Rest
from .key import KeySignature
from .meter import TimeSignature
from .pitch import Pitch, PitchClass
from .score import ChordSymbol, Composition, Instrument, Measure, Part, Tempo

SCHEMA_VERSION = 1


# -- fracciones --------------------------------------------------------
def frac_to_str(f: Fraction) -> str:
    f = Fraction(f)
    return f"{f.numerator}/{f.denominator}"


def frac_from_str(s: str) -> Fraction:
    if not isinstance(s, str):
        raise TypeError(f"Se esperaba una fracción 'n/d' como cadena, no {type(s).__name__}")
    return Fraction(s)


# -- piezas pequeñas ---------------------------------------------------
def _pitch_to(p: Pitch) -> dict[str, Any]:
    return {"step": p.step, "alter": p.alter, "octave": p.octave}


def _pitch_from(d: dict[str, Any]) -> Pitch:
    return Pitch(d["step"], d["alter"], d["octave"])


def _pc_to(pc: PitchClass) -> dict[str, Any]:
    return {"step": pc.step, "alter": pc.alter}


def _pc_from(d: dict[str, Any]) -> PitchClass:
    return PitchClass(d["step"], d["alter"])


def _duration_to(d: Duration) -> dict[str, Any]:
    out: dict[str, Any] = {"base": frac_to_str(d.base), "dots": d.dots}
    if d.tuplet:
        out["tuplet"] = {"actual": d.tuplet.actual, "normal": d.tuplet.normal}
    return out


def _duration_from(d: dict[str, Any]) -> Duration:
    t = d.get("tuplet")
    return Duration(frac_from_str(d["base"]), d.get("dots", 0), Tuplet(t["actual"], t["normal"]) if t else None)


def _time_to(ts: TimeSignature) -> dict[str, Any]:
    out: dict[str, Any] = {"numerator": ts.numerator, "denominator": ts.denominator}
    if ts.groups:
        out["groups"] = list(ts.groups)
    return out


def _time_from(d: dict[str, Any]) -> TimeSignature:
    g = d.get("groups")
    return TimeSignature(d["numerator"], d["denominator"], tuple(g) if g else None)


# -- eventos -----------------------------------------------------------
def _event_to(e: Event) -> dict[str, Any]:
    base = {"duration": _duration_to(e.duration)}
    if isinstance(e, Note):
        base.update(type="note", pitch=_pitch_to(e.pitch), tie_start=e.tie_start, tie_stop=e.tie_stop)
        if e.lyric:
            base["lyric"] = {"text": e.lyric.text, "syllabic": e.lyric.syllabic, "verse": e.lyric.verse, "extend": e.lyric.extend}
            if e.lyric.stress is not None:
                base["lyric"]["stress"] = e.lyric.stress
    elif isinstance(e, Chord):
        base.update(type="chord", pitches=[_pitch_to(p) for p in e.pitches], tie_start=e.tie_start, tie_stop=e.tie_stop)
    elif isinstance(e, Rest):
        base.update(type="rest", measure_rest=e.measure_rest)
    else:  # pragma: no cover
        raise TypeError(f"Evento no serializable: {type(e).__name__}")
    return base


def _event_from(d: dict[str, Any]) -> Event:
    dur = _duration_from(d["duration"])
    kind = d["type"]
    if kind == "note":
        lyr = d.get("lyric")
        return Note(dur, _pitch_from(d["pitch"]), d.get("tie_start", False), d.get("tie_stop", False),
                    Lyric(lyr["text"], lyr["syllabic"], lyr["verse"], lyr["extend"], lyr.get("stress")) if lyr else None)
    if kind == "chord":
        return Chord(dur, tuple(_pitch_from(p) for p in d["pitches"]), d.get("tie_start", False), d.get("tie_stop", False))
    if kind == "rest":
        return Rest(dur, d.get("measure_rest", False))
    raise ValueError(f"Tipo de evento desconocido: {kind!r}")


# -- composición -------------------------------------------------------
def _measure_to(m: Measure) -> dict[str, Any]:
    out: dict[str, Any] = {
        "number": m.number,
        "voices": {str(v): [_event_to(e) for e in evs] for v, evs in m.voices.items()},
    }
    if m.time_signature:
        out["time_signature"] = _time_to(m.time_signature)
    if m.key_signature:
        out["key_signature"] = {"fifths": m.key_signature.fifths, "mode": m.key_signature.mode}
    if m.actual_length is not None:
        out["actual_length"] = frac_to_str(m.actual_length)
    if m.harmony:
        out["harmony"] = [
            {"offset": frac_to_str(h.offset), "root": _pc_to(h.root), "quality": h.quality,
             **({"bass": _pc_to(h.bass)} if h.bass else {})}
            for h in m.harmony
        ]
    return out


def _measure_from(d: dict[str, Any]) -> Measure:
    ks = d.get("key_signature")
    return Measure(
        number=d["number"],
        voices={int(v): [_event_from(e) for e in evs] for v, evs in d.get("voices", {}).items()},
        time_signature=_time_from(d["time_signature"]) if "time_signature" in d else None,
        key_signature=KeySignature(ks["fifths"], ks["mode"]) if ks else None,
        actual_length=frac_from_str(d["actual_length"]) if "actual_length" in d else None,
        harmony=[
            ChordSymbol(frac_from_str(h["offset"]), _pc_from(h["root"]), h.get("quality", "major"),
                        _pc_from(h["bass"]) if "bass" in h else None)
            for h in d.get("harmony", [])
        ],
    )


def composition_to_dict(c: Composition) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "title": c.title,
        "composer": c.composer,
        "language": c.language,
        "metadata": c.metadata,
        "tempo": {"beat": _duration_to(c.tempo.beat), "bpm": frac_to_str(c.tempo.bpm)},
        "parts": [
            {
                "id": p.id,
                "name": p.name,
                "instrument": {"name": p.instrument.name, "midi_program": p.instrument.midi_program,
                               "clef": p.instrument.clef, "transposition": p.instrument.transposition},
                "measures": [_measure_to(m) for m in p.measures],
            }
            for p in c.parts
        ],
    }


def composition_from_dict(d: dict[str, Any]) -> Composition:
    if d.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"Versión de esquema no soportada: {d.get('schema_version')!r} (esperada {SCHEMA_VERSION})")
    return Composition(
        title=d["title"],
        composer=d.get("composer", ""),
        language=d.get("language"),
        metadata=d.get("metadata", {}),
        tempo=Tempo(_duration_from(d["tempo"]["beat"]), frac_from_str(d["tempo"]["bpm"])),
        parts=[
            Part(
                id=p["id"],
                name=p["name"],
                instrument=Instrument(**p["instrument"]),
                measures=[_measure_from(m) for m in p["measures"]],
            )
            for p in d["parts"]
        ],
    )
