"""Exportación a MIDI estándar (SMF formato 1), sin dependencias.

* PPQ = 10080 = 2^5·3^2·5·7: tresillos, quintillos, septillos y nonillos caen en ticks enteros.
  Si una duración no cae en tick entero se lanza ``MidiExportError`` (no se redondea en silencio).
* El tempo MIDI son microsegundos por negra (entero): se redondea al microsegundo, el límite del formato.
* Pista 0: nombre, compás, armadura y tempo. Una pista por parte: programa, notas y letra (meta 0x05).
* Canal: una parte por canal (0..8, 10..15; el 9 es percusión y se evita).
"""

from __future__ import annotations

import struct
from fractions import Fraction

from ..model.events import Chord, Note
from ..model.score import Composition
from ..model.timeline import metric_level_at, place_events, sounding_spans

PPQ = 10080
_CHANNELS = [c for c in range(16) if c != 9]


class MidiExportError(ValueError):
    pass


def _vlq(n: int) -> bytes:
    if n < 0:
        raise MidiExportError("Tiempo MIDI negativo")
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def _ticks(t: Fraction) -> int:
    v = Fraction(t) * 4 * PPQ
    if v.denominator != 1:
        raise MidiExportError(f"La duración {t} no cae en un tick MIDI entero")
    return int(v)


def _meta(kind: int, data: bytes) -> bytes:
    return bytes([0xFF, kind]) + _vlq(len(data)) + data


def _track(events: list[tuple[int, int, bytes]]) -> bytes:
    """events: (tick, orden, bytes). A igual tick: primero los apagados (orden 0), luego metas/programa (1) y encendidos (2)."""
    body = bytearray()
    last = 0
    for tick, _, data in sorted(events, key=lambda e: (e[0], e[1])):
        body += _vlq(tick - last) + data
        last = tick
    body += _vlq(0) + _meta(0x2F, b"")
    return b"MTrk" + struct.pack(">I", len(body)) + bytes(body)


def _key_meta(comp: Composition) -> bytes | None:
    key = comp.parts[0].key_signature_at(0) if comp.parts else None
    if key is None or key.mode not in ("major", "minor"):
        return None
    return _meta(0x59, struct.pack(">bB", key.fifths, 0 if key.mode == "major" else 1))


def composition_to_midi(comp: Composition) -> bytes:
    if not comp.parts:
        raise MidiExportError("La composición no tiene partes")
    if len(comp.parts) > len(_CHANNELS):
        raise MidiExportError("Demasiadas partes para los canales MIDI disponibles")
    mpqn = round(60_000_000 / (comp.tempo.bpm * comp.tempo.beat.value * 4))
    if not 1 <= mpqn <= 0xFFFFFF:
        raise MidiExportError("Tempo fuera del rango que admite MIDI")

    conductor: list[tuple[int, int, bytes]] = [(0, 1, _meta(0x03, comp.title.encode("utf-8", "replace")[:200] or b"CompoEdu"))]
    first = comp.parts[0]
    for i, m in enumerate(first.measures):
        ts = first.time_signature_at(i)
        if ts is not None and (m.time_signature is not None or i == 0):
            den = ts.denominator.bit_length() - 1
            conductor.append((_ticks(first.measure_start_offsets()[i]), 1, _meta(0x58, bytes([ts.numerator, den, 24, 8]))))
    k = _key_meta(comp)
    if k:
        conductor.append((0, 1, k))
    conductor.append((0, 1, _meta(0x51, mpqn.to_bytes(3, "big"))))
    tracks = [_track(conductor)]

    for p_index, part in enumerate(comp.parts):
        ch = _CHANNELS[p_index]
        evs: list[tuple[int, int, bytes]] = [(0, 1, _meta(0x03, part.name.encode("utf-8", "replace")[:200])),
                                              (0, 1, bytes([0xC0 | ch, part.instrument.midi_program]))]
        for voice in sorted({v for m in part.measures for v in m.voices}):
            for span in sounding_spans(place_events(part, voice)):
                if span.is_rest:
                    continue
                first_piece = span.pieces[0]
                ev = first_piece.event
                pitches = (ev.pitch.midi,) if isinstance(ev, Note) else tuple(p.midi for p in ev.pitches) if isinstance(ev, Chord) else ()
                on, off = _ticks(span.onset), _ticks(span.end)
                vel = 92 if metric_level_at(part, span.onset) == 0 else 80
                for mid in pitches:
                    if not 0 <= mid <= 127:
                        raise MidiExportError(f"Altura fuera del rango MIDI: {mid}")
                    evs.append((on, 2, bytes([0x90 | ch, mid, vel])))
                    evs.append((off, 0, bytes([0x80 | ch, mid, 0])))
                if isinstance(ev, Note) and ev.lyric:
                    evs.append((on, 1, _meta(0x05, ev.lyric.text.encode("utf-8", "replace"))))
        tracks.append(_track(evs))
    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), PPQ)
    return header + b"".join(tracks)
