"""Importador MusicXML (partwise) al modelo interno.

* Usa ``defusedxml``: un archivo ajeno (p. ej. el que exporte Sibelius) no puede
  atacar el servidor con entidades recursivas.
* Comprueba que ``<duration>`` coincide con la figura declarada (tipo, puntillos y
  grupo especial); si no, lanza ``MusicXMLImportError``.
* Lo que no soporta aún (varios pentagramas, notas de adorno, microtonos) se
  **rechaza** con un error claro; lo que ignora (impresión, barras, dinámicas...)
  se enumera en ``ImportResult.warnings``. Nunca se ignora algo musical en silencio.
"""

from __future__ import annotations

import io
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction
from xml.etree import ElementTree as ET

from defusedxml import ElementTree as SafeET

from ..model.duration import Duration, Tuplet, figure_base_from_name
from ..model.events import Chord, Event, Lyric, Note, Rest
from ..model.key import KeySignature
from ..model.meter import TimeSignature
from ..model.pitch import Pitch
from ..model.score import Composition, Instrument, Measure, Part, Tempo

_MODE_FROM_XML = {"major": "major", "ionian": "major", "minor": "minor", "aeolian": "minor", "dorian": "dorian",
                  "phrygian": "phrygian", "lydian": "lydian", "mixolydian": "mixolydian", "locrian": "locrian"}
_CLEF_FROM_SIGN = {"G": "G", "F": "F", "C": "C"}
_IGNORED_CONTAINERS = {"print", "barline", "direction", "harmony", "figured-bass", "sound", "bookmark", "link", "grouping"}


class MusicXMLImportError(ValueError):
    pass


@dataclass
class ImportResult:
    composition: Composition
    warnings: list[str] = field(default_factory=list)


def _text(el: ET.Element | None, default: str | None = None) -> str | None:
    return el.text.strip() if el is not None and el.text and el.text.strip() else default


def _int(el: ET.Element | None, what: str) -> int:
    t = _text(el)
    if t is None:
        raise MusicXMLImportError(f"Falta {what}")
    try:
        return int(t)
    except ValueError:
        raise MusicXMLImportError(f"{what} no es un entero: {t!r}") from None


def extract_mxl(data: bytes) -> str:
    """Devuelve el XML principal de un archivo MXL."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        container = SafeET.fromstring(z.read("META-INF/container.xml"))
        rootfile = container.find(".//rootfile")
        if rootfile is None or not rootfile.get("full-path"):
            raise MusicXMLImportError("MXL sin rootfile en META-INF/container.xml")
        return z.read(rootfile.get("full-path")).decode("utf-8")


def _tempo(root: ET.Element, warnings: list[str]) -> Tempo:
    met = root.find(".//metronome")
    if met is not None and met.find("per-minute") is not None:
        unit = _text(met.find("beat-unit"), "quarter")
        dots = len(met.findall("beat-unit-dot"))
        try:
            return Tempo(Duration(figure_base_from_name(unit), dots), Fraction(_text(met.find("per-minute"))))
        except (ValueError, ZeroDivisionError):
            warnings.append("Indicación de metrónomo no interpretable: se usa negra = 100.")
            return Tempo(Duration.from_name("negra"), Fraction(100))
    sound = root.find(".//sound[@tempo]")
    if sound is not None:
        return Tempo(Duration.from_name("negra"), Fraction(sound.get("tempo")))
    warnings.append("El archivo no indica tempo: se usa negra = 100.")
    return Tempo(Duration.from_name("negra"), Fraction(100))


def _duration_of(note: ET.Element, units: int, divisions: int, is_measure_rest: bool) -> Duration:
    expected = Fraction(units, 4 * divisions)
    type_el = note.find("type")
    if type_el is None or is_measure_rest:
        try:
            return Duration.from_fraction(expected)
        except ValueError:
            raise MusicXMLImportError(f"Duración {expected} no representable como figura única (nota sin <type>)") from None
    try:
        base = figure_base_from_name(_text(type_el, ""))
    except ValueError:
        raise MusicXMLImportError(f"Figura desconocida: {_text(type_el)!r}") from None
    tm = note.find("time-modification")
    tup = Tuplet(_int(tm.find("actual-notes"), "actual-notes"), _int(tm.find("normal-notes"), "normal-notes")) if tm is not None else None
    d = Duration(base, len(note.findall("dot")), tup)
    if d.value != expected:
        raise MusicXMLImportError(f"Duración incoherente: la figura vale {d.value} pero <duration> equivale a {expected}")
    return d


def _pitch_of(note: ET.Element) -> Pitch:
    p = note.find("pitch")
    alter_txt = _text(p.find("alter"), "0")
    try:
        alter_f = Fraction(alter_txt)
    except ValueError:
        raise MusicXMLImportError(f"Alteración no numérica: {alter_txt!r}") from None
    if alter_f.denominator != 1:
        raise MusicXMLImportError(f"Alteración microtonal no soportada: {alter_txt}")
    return Pitch(_text(p.find("step")), int(alter_f), _int(p.find("octave"), "octave"))


def import_musicxml(xml: str | bytes) -> ImportResult:
    try:
        root = SafeET.fromstring(xml if isinstance(xml, bytes) else xml.encode("utf-8"))
    except ET.ParseError as e:
        raise MusicXMLImportError(f"XML mal formado: {e}") from None
    if root.tag != "score-partwise":
        raise MusicXMLImportError(f"Solo se admite score-partwise, no {root.tag!r}")
    warnings: list[str] = []
    ignored: Counter[str] = Counter()

    title = _text(root.find("work/work-title")) or _text(root.find("movement-title")) or ""
    composer = _text(root.find("identification/creator[@type='composer']"), "") or ""
    tempo = _tempo(root, warnings)

    info: dict[str, dict] = {}
    for sp in root.findall("part-list/score-part"):
        info[sp.get("id")] = {
            "name": _text(sp.find("part-name"), "") or "",
            "instrument": _text(sp.find("score-instrument/instrument-name")),
            "program": _int(sp.find("midi-instrument/midi-program"), "midi-program") - 1 if sp.find("midi-instrument/midi-program") is not None else 0,
        }

    parts: list[Part] = []
    for part_el in root.findall("part"):
        pid = part_el.get("id")
        meta = info.get(pid, {"name": pid, "instrument": None, "program": 0})
        divisions: int | None = None
        clef = "G"
        measures: list[Measure] = []
        for me in part_el.findall("measure"):
            number = int(me.get("number")) if (me.get("number") or "").lstrip("-").isdigit() else len(measures) + 1
            m = Measure(number)
            voices: dict[int, list[Event]] = {}
            now = 0  # posición de lectura dentro del compás; solo se usa para detectar un <backup> imposible
            for child in me:
                tag = child.tag
                if tag == "attributes":
                    if child.find("divisions") is not None:
                        divisions = _int(child.find("divisions"), "divisions")
                    if child.find("key") is not None:
                        k = child.find("key")
                        mode = _MODE_FROM_XML.get(_text(k.find("mode"), "major"))
                        if mode is None:
                            raise MusicXMLImportError(f"Modo no soportado: {_text(k.find('mode'))!r}")
                        try:
                            m.key_signature = KeySignature(_int(k.find("fifths"), "fifths"), mode)
                        except ValueError as e:
                            raise MusicXMLImportError(str(e)) from None
                    if child.find("time") is not None:
                        t = child.find("time")
                        beats = _text(t.find("beats"), "")
                        den = _int(t.find("beat-type"), "beat-type")
                        try:
                            parts_b = [int(x) for x in beats.split("+")]
                            m.time_signature = TimeSignature(sum(parts_b), den, tuple(parts_b) if len(parts_b) > 1 else None)
                        except ValueError:
                            raise MusicXMLImportError(f"Compás no soportado: {beats}/{den}") from None
                    if child.find("clef") is not None:
                        clef = _CLEF_FROM_SIGN.get(_text(child.find("clef/sign"), "G"), "G")
                    if child.find("staves") is not None and _int(child.find("staves"), "staves") > 1:
                        raise MusicXMLImportError("Varios pentagramas por parte: no soportado todavía")
                    if child.find("transpose") is not None:
                        raise MusicXMLImportError("Instrumentos transpositores (<transpose>): no soportado todavía")
                elif tag == "note":
                    if divisions is None:
                        raise MusicXMLImportError("Nota antes de <divisions>")
                    if child.find("grace") is not None:
                        raise MusicXMLImportError("Notas de adorno (<grace>): no soportadas todavía")
                    if child.find("staff") is not None and _int(child.find("staff"), "staff") > 1:
                        raise MusicXMLImportError("Notas en un segundo pentagrama: no soportado todavía")
                    v = _int(child.find("voice"), "voice") if child.find("voice") is not None else 1
                    is_chord = child.find("chord") is not None
                    is_rest = child.find("rest") is not None
                    measure_rest = is_rest and child.find("rest").get("measure") == "yes"
                    units = _int(child.find("duration"), "duration")
                    dur = _duration_of(child, units, divisions, measure_rest)
                    tie_types = {t.get("type") for t in child.findall("tie")}
                    lyric_el = child.find("lyric")
                    for extra in ("beam", "stem", "notehead", "accidental", "dynamics", "articulations"):
                        if child.find(extra) is not None:
                            ignored[extra] += 1
                    events = voices.setdefault(v, [])
                    if is_chord:
                        if not events or isinstance(events[-1], Rest):
                            raise MusicXMLImportError("<chord/> sin una nota previa en la misma voz")
                        prev = events[-1]
                        pitches = (prev.pitch, _pitch_of(child)) if isinstance(prev, Note) else prev.pitches + (_pitch_of(child),)
                        events[-1] = Chord(prev.duration, pitches, prev.tie_start, prev.tie_stop)
                        continue  # un acorde no avanza el tiempo
                    if is_rest:
                        events.append(Rest(dur, measure_rest))
                    else:
                        lyric = None
                        if lyric_el is not None:
                            num = lyric_el.get("number", "1")
                            lyric = Lyric(_text(lyric_el.find("text"), "") or "", _text(lyric_el.find("syllabic"), "single"),
                                          int(num) if num.isdigit() else 1, lyric_el.find("extend") is not None)
                            if not num.isdigit():
                                warnings.append(f"Letra con número no numérico ({num!r}) en el compás {number}: se importa como verso 1.")
                        events.append(Note(dur, _pitch_of(child), "start" in tie_types, "stop" in tie_types, lyric))
                    now += units
                elif tag == "backup":
                    now -= _int(child.find("duration"), "backup/duration")
                    if now < 0:
                        raise MusicXMLImportError(f"<backup> más allá del inicio del compás {number}")
                elif tag == "forward":
                    raise MusicXMLImportError(f"<forward> en el compás {number}: huecos sin silencio no soportados todavía")
                elif tag in _IGNORED_CONTAINERS:
                    if tag == "direction" and child.find(".//metronome") is not None:
                        continue  # el tempo sí se importó
                    ignored[tag] += 1
                else:
                    ignored[tag] += 1
            for v, evs in voices.items():
                m.voices[v] = evs
            # un compás implícito (anacrusa) es incompleto: se declara su longitud real
            if me.get("implicit") == "yes" and voices:
                m.actual_length = max(sum((e.length for e in evs), Fraction(0)) for evs in voices.values())
            measures.append(m)
        parts.append(Part(pid, meta["name"], Instrument(meta["instrument"] or meta["name"] or "Instrumento", meta["program"], clef), measures))

    if not parts:
        raise MusicXMLImportError("El archivo no contiene ninguna parte")
    for tag, n in sorted(ignored.items()):
        warnings.append(f"Ignorado (sin equivalente en el modelo): <{tag}> ×{n}")
    return ImportResult(Composition(title, tempo, parts, composer), warnings)
