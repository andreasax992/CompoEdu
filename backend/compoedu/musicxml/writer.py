"""Exportador MusicXML 3.1 (partwise) y MXL.

Principios:

* **Se niega a exportar** una composición con la integridad rota (compases desbordados,
  ligaduras sin destino...). Exportar «lo que haya» era el fallo del prototipo v0.1.
* **Nada se pierde en silencio**: lo que el exportador aún no soporta (cifrado armónico,
  instrumentos transpositores) provoca un ``ExportError`` explícito.
* ``divisions`` se calcula como el mínimo común múltiplo necesario para que *todas* las
  duraciones sean enteras (tresillos incluidos); no hay redondeos.

No se escribe ``<accidental>``: los programas lo derivan de ``<alter>`` y la armadura.
No se escriben barras de corchea (``<beam>``): cada programa agrupa a su manera.
La compatibilidad con una versión concreta de Sibelius **no está verificada** aquí.
"""

from __future__ import annotations

import io
import math
import re
import zipfile
from datetime import date
from fractions import Fraction
from xml.etree import ElementTree as ET

from .. import __version__
from ..model.events import Chord, Event, Note, Rest
from ..model.integrity import Issue, check_integrity
from ..model.score import Composition, Part

MUSICXML_VERSION = "3.1"
_DOCTYPE = ('<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 3.1 Partwise//EN" '
            '"http://www.musicxml.org/dtds/partwise.dtd">')
_ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")
_MODE_XML = {"major": "major", "minor": "minor", "dorian": "dorian", "phrygian": "phrygian",
             "lydian": "lydian", "mixolydian": "mixolydian", "locrian": "locrian"}
_CLEF = {"G": ("G", 2), "F": ("F", 4), "C": ("C", 3)}


class ExportError(ValueError):
    def __init__(self, message: str, issues: list[Issue] | None = None):
        super().__init__(message)
        self.issues = issues or []


# ---------------------------------------------------------------------------
def compute_divisions(comp: Composition) -> int:
    """Divisiones por negra necesarias para que toda duración sea un entero."""
    d = 1
    for part in comp.parts:
        for i, m in enumerate(part.measures):
            for events in m.voices.values():
                for e in events:
                    d = math.lcm(d, (e.length * 4).denominator)
            exp = part.expected_length(i)
            if exp is not None:
                d = math.lcm(d, (exp * 4).denominator)
    return d


def _units(length: Fraction, divisions: int) -> int:
    v = length * 4 * divisions
    if v.denominator != 1:  # no debería ocurrir: compute_divisions lo garantiza
        raise ExportError(f"Duración {length} no representable con divisions={divisions}")
    return int(v)


def _sub(parent: ET.Element, tag: str, text: str | int | None = None, **attrs: str) -> ET.Element:
    el = ET.SubElement(parent, tag, {k: str(v) for k, v in attrs.items()})
    if text is not None:
        el.text = str(text)
    return el


def _tuplet_marks(events: list[Event]) -> list[set[str]]:
    """Dónde empieza y acaba el corchete de cada grupo de valoración especial (por voz y compás)."""
    marks: list[set[str]] = [set() for _ in events]
    ratio: tuple[int, int] | None = None
    count = 0
    for i, e in enumerate(events):
        t = e.duration.tuplet
        key = (t.actual, t.normal) if t else None
        if ratio is not None and key != ratio:
            marks[i - 1].add("stop")
            ratio, count = None, 0
        if t is None:
            continue
        if ratio is None:
            ratio, count = key, 0
            marks[i].add("start")
        count += 1
        if count == t.actual:
            marks[i].add("stop")
            ratio, count = None, 0
    if ratio is not None and events:
        marks[-1].add("stop")
    return marks


def _fmt_number(f: Fraction) -> str:
    if f.denominator == 1:
        return str(f.numerator)
    return format(float(f), ".10g")  # MusicXML admite decimales en tempo; es lo único no exacto


# ---------------------------------------------------------------------------
def _write_event(measure_el: ET.Element, e: Event, voice: int, divisions: int, marks: set[str]) -> int:
    units = _units(e.length, divisions)
    pitches = e.pitches if isinstance(e, Chord) else (e.pitch,) if isinstance(e, Note) else (None,)
    for idx, pitch in enumerate(pitches):
        n = _sub(measure_el, "note")
        if idx > 0:
            _sub(n, "chord")
        if pitch is None:
            _sub(n, "rest", measure="yes") if getattr(e, "measure_rest", False) else _sub(n, "rest")
        else:
            p = _sub(n, "pitch")
            _sub(p, "step", pitch.step)
            if pitch.alter:
                _sub(p, "alter", pitch.alter)
            _sub(p, "octave", pitch.octave)
        _sub(n, "duration", units)
        tie_stop = bool(getattr(e, "tie_stop", False))
        tie_start = bool(getattr(e, "tie_start", False))
        if tie_stop:
            _sub(n, "tie", type="stop")
        if tie_start:
            _sub(n, "tie", type="start")
        _sub(n, "voice", voice)
        if not getattr(e, "measure_rest", False):
            _sub(n, "type", e.duration.xml_type)
            for _ in range(e.duration.dots):
                _sub(n, "dot")
        t = e.duration.tuplet
        if t is not None:
            tm = _sub(n, "time-modification")
            _sub(tm, "actual-notes", t.actual)
            _sub(tm, "normal-notes", t.normal)
        if tie_stop or tie_start or (t is not None and idx == 0 and marks):
            nots = _sub(n, "notations")
            if tie_stop:
                _sub(nots, "tied", type="stop")
            if tie_start:
                _sub(nots, "tied", type="start")
            if idx == 0:
                if "start" in marks:
                    _sub(nots, "tuplet", type="start", bracket="yes")
                if "stop" in marks:
                    _sub(nots, "tuplet", type="stop")
            if len(nots) == 0:
                n.remove(nots)
        if isinstance(e, Note) and e.lyric is not None:
            ly = _sub(n, "lyric", number=e.lyric.verse)
            _sub(ly, "syllabic", e.lyric.syllabic)
            _sub(ly, "text", e.lyric.text)
            if e.lyric.extend:
                _sub(ly, "extend")
    return units


def _write_tempo(measure_el: ET.Element, comp: Composition) -> None:
    d = _sub(measure_el, "direction", placement="above")
    dt = _sub(d, "direction-type")
    met = _sub(dt, "metronome")
    _sub(met, "beat-unit", comp.tempo.beat.xml_type)
    for _ in range(comp.tempo.beat.dots):
        _sub(met, "beat-unit-dot")
    _sub(met, "per-minute", _fmt_number(comp.tempo.bpm))
    quarter_bpm = comp.tempo.bpm * comp.tempo.beat.value * 4  # el atributo sound/@tempo va siempre en negras por minuto
    _sub(d, "sound", tempo=_fmt_number(quarter_bpm))


def _write_part(root: ET.Element, part: Part, comp: Composition, divisions: int, first_part: bool) -> None:
    part_el = _sub(root, "part", id=part.id)
    prev_ts = prev_key = None
    for idx, m in enumerate(part.measures):
        me = _sub(part_el, "measure", number=m.number)
        if m.actual_length is not None:
            me.set("implicit", "yes")
        ts, key = part.time_signature_at(idx), part.key_signature_at(idx)
        if idx == 0 or ts != prev_ts or key != prev_key:
            at = _sub(me, "attributes")
            if idx == 0:
                _sub(at, "divisions", divisions)
            if idx == 0 or key != prev_key:
                k = _sub(at, "key")
                _sub(k, "fifths", key.fifths)
                _sub(k, "mode", _MODE_XML[key.mode])
            if idx == 0 or ts != prev_ts:
                t = _sub(at, "time")
                _sub(t, "beats", "+".join(map(str, ts.groups)) if ts.groups else ts.numerator)
                _sub(t, "beat-type", ts.denominator)
            if idx == 0:
                sign, line = _CLEF[part.instrument.clef]
                c = _sub(at, "clef")
                _sub(c, "sign", sign)
                _sub(c, "line", line)
        prev_ts, prev_key = ts, key
        if idx == 0 and first_part:
            _write_tempo(me, comp)
        voices = [v for v in sorted(m.voices) if m.voices[v]]
        for n, v in enumerate(voices):
            events = m.voices[v]
            marks = _tuplet_marks(events)
            total = sum(_write_event(me, e, v, divisions, mk) for e, mk in zip(events, marks))
            if n < len(voices) - 1:
                bk = _sub(me, "backup")
                _sub(bk, "duration", total)


def _preflight(comp: Composition) -> None:
    issues = check_integrity(comp)
    if issues:
        shown = "; ".join(str(i) for i in issues[:5]) + (f" (+{len(issues) - 5} más)" if len(issues) > 5 else "")
        raise ExportError(f"La composición no es íntegra y no se exporta: {shown}", issues)
    seen_ids: set[str] = set()
    for part in comp.parts:
        if not _ID_RE.match(part.id):
            raise ExportError(f"Identificador de parte no válido para MusicXML: {part.id!r}")
        if part.id in seen_ids:
            raise ExportError(f"Identificador de parte repetido: {part.id!r}")
        seen_ids.add(part.id)
        if part.instrument.transposition != 0:
            raise ExportError(f"La parte {part.id} usa un instrumento transpositor: exportación pendiente de implementar.")
        if any(m.harmony for m in part.measures):
            raise ExportError(f"La parte {part.id} contiene cifrado armónico: su exportación está pendiente de implementar.")


def composition_to_musicxml(comp: Composition) -> str:
    """Devuelve el documento MusicXML 3.1 (texto) de la composición."""
    _preflight(comp)
    divisions = compute_divisions(comp)
    root = ET.Element("score-partwise", version=MUSICXML_VERSION)
    work = _sub(root, "work")
    _sub(work, "work-title", comp.title)
    ident = _sub(root, "identification")
    if comp.composer:
        _sub(ident, "creator", comp.composer, type="composer")
    enc = _sub(ident, "encoding")
    _sub(enc, "software", f"CompoEdu {__version__}")
    _sub(enc, "encoding-date", date.today().isoformat())
    plist = _sub(root, "part-list")
    for part in comp.parts:
        sp = _sub(plist, "score-part", id=part.id)
        _sub(sp, "part-name", part.name)
        si = _sub(sp, "score-instrument", id=f"{part.id}-I1")
        _sub(si, "instrument-name", part.instrument.name)
        mi = _sub(sp, "midi-instrument", id=f"{part.id}-I1")
        _sub(mi, "midi-channel", 1)
        _sub(mi, "midi-program", part.instrument.midi_program + 1)  # MusicXML cuenta de 1 a 128
    for i, part in enumerate(comp.parts):
        _write_part(root, part, comp, divisions, first_part=(i == 0))
    ET.indent(root, space="  ")
    body = ET.tostring(root, encoding="unicode")
    return f'<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n{_DOCTYPE}\n{body}\n'


def musicxml_to_mxl(xml: str, inner_name: str = "score.xml") -> bytes:
    """Empaqueta MusicXML como MXL (zip con ``META-INF/container.xml``)."""
    container = ('<?xml version="1.0" encoding="UTF-8"?>\n<container>\n  <rootfiles>\n'
                 f'    <rootfile full-path="{inner_name}" media-type="application/vnd.recordare.musicxml+xml"/>\n'
                 '  </rootfiles>\n</container>\n')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("META-INF/container.xml", container)
        z.writestr(inner_name, xml.encode("utf-8"))
    return buf.getvalue()
