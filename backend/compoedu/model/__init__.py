"""Modelo musical interno de CompoEdu (independiente de MusicXML, de la IA y de la web)."""

from .duration import MAX_DOTS, TUPLET_CANDIDATES, Duration, Tuplet, figure_base_from_name, figure_name_es, total
from .events import Chord, Event, Lyric, Note, Rest, tie_key
from .integrity import Issue, check_integrity
from .interval import Interval
from .key import KeySignature
from .meter import TimeSignature
from .pitch import Pitch, PitchClass
from .score import ChordSymbol, Composition, Instrument, Measure, Part, Tempo
from .timeline import Placed, Span, beat_positions_between, metric_level_at, place_events, sounding_spans
from .serialization import composition_from_dict, composition_to_dict, frac_from_str, frac_to_str

__all__ = [
    "MAX_DOTS", "TUPLET_CANDIDATES", "Duration", "Tuplet", "total", "figure_base_from_name", "figure_name_es",
    "Placed", "Span", "beat_positions_between", "metric_level_at", "place_events", "sounding_spans",
    "Chord", "Event", "Lyric", "Note", "Rest", "tie_key",
    "Issue", "check_integrity",
    "Interval", "KeySignature", "TimeSignature", "Pitch", "PitchClass",
    "ChordSymbol", "Composition", "Instrument", "Measure", "Part", "Tempo",
    "composition_from_dict", "composition_to_dict", "frac_from_str", "frac_to_str",
]
