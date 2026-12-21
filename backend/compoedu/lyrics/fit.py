"""Encajar una letra en una melodía existente, y plantilla métrica de una música sin letra."""

from __future__ import annotations

from dataclasses import dataclass

from ..model.events import Lyric, Note
from ..model.score import Composition
from ..model.serialization import composition_from_dict, composition_to_dict
from ..model.timeline import metric_level_at, place_events, sounding_spans
from ..prosody import analyze_text


class LyricsFitError(ValueError):
    def __init__(self, message: str, syllables: int, notes: int, line_counts: list[int]):
        super().__init__(message)
        self.syllables, self.notes, self.line_counts = syllables, notes, line_counts


@dataclass(frozen=True)
class Slot:
    measure: int
    level: int


def note_slots(comp: Composition, voice: int = 1) -> list[tuple[Slot, object]]:
    """Sonidos con nota (no silencios ni acordes) de la voz, en orden, con su posición métrica."""
    part = comp.parts[0]
    out = []
    for span in sounding_spans(place_events(part, voice)):
        first = span.pieces[0]
        if not span.is_rest and isinstance(first.event, Note):
            out.append((Slot(first.measure_number, metric_level_at(part, span.onset)), span))
    return out


def fit_lyrics(comp: Composition, text: str, verse: int = 1, voice: int = 1, sinalefas: bool = True) -> tuple[Composition, list[str]]:
    lines = analyze_text(text, sinalefas)
    units = [u for ln in lines for u in ln.units]
    slots = note_slots(comp, voice)
    if len(units) != len(slots):
        raise LyricsFitError(f"La letra tiene {len(units)} sílabas métricas y la melodía {len(slots)} notas: deben coincidir.",
                             len(units), len(slots), [ln.count for ln in lines])
    new = composition_from_dict(composition_to_dict(comp))
    new_slots = note_slots(new, voice)
    part = new.parts[0]
    for (slot, span), u in zip(new_slots, units):
        first = span.pieces[0]
        measure = part.measures[first.measure_index]
        events = measure.voices[voice]
        pos = first.local_offset
        acc = 0
        for i, e in enumerate(events):
            if acc == pos and e is first.event:
                events[i] = Note(e.duration, e.pitch, e.tie_start, e.tie_stop, Lyric(u.text, u.syllabic, verse, False, u.stressed))
                break
            acc += e.length
    msgs = [f"Verso {i + 1}: {ln.count} sílabas ({ln.pattern})." for i, ln in enumerate(lines)]
    return new, msgs


def syllable_template(comp: Composition, bars_per_line: int = 2, voice: int = 1) -> list[dict]:
    """Plantilla métrica por verso para escribir (o pedir) una letra: nº de sílabas y posiciones fuertes.

    Cada verso agrupa ``bars_per_line`` compases. «X» = nota en tiempo fuerte (nivel 0-1), «x» = el resto.
    """
    slots = [s for s, _ in note_slots(comp, voice)]
    if not slots:
        return []
    numbers = sorted({s.measure for s in slots})
    out = []
    for k in range(0, len(numbers), bars_per_line):
        group = set(numbers[k : k + bars_per_line])
        mine = [s for s in slots if s.measure in group]
        out.append({"measure": numbers[k], "last_measure": numbers[min(k + bars_per_line, len(numbers)) - 1],
                    "text_pattern": " ".join("X" if s.level <= 1 else "x" for s in mine), "count": len(mine)})
    return out
