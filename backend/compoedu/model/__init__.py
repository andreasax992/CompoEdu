"""Modelo musical interno de CompoEdu (independiente de MusicXML, de la IA y de la web)."""

from .duration import MAX_DOTS, TUPLET_CANDIDATES, Duration, Tuplet, total
from .events import Chord, Event, Lyric, Note, Rest, tie_key
from .integrity import Issue, check_integrity
from .key import KeySignature
from .meter import TimeSignature
from .pitch import Pitch, PitchClass
from .score import ChordSymbol, Composition, Instrument, Measure, Part, Tempo
from .serialization import composition_from_dict, composition_to_dict, frac_from_str, frac_to_str

__all__ = [
    "MAX_DOTS", "TUPLET_CANDIDATES", "Duration", "Tuplet", "total",
    "Chord", "Event", "Lyric", "Note", "Rest", "tie_key",
    "Issue", "check_integrity",
    "KeySignature", "TimeSignature", "Pitch", "PitchClass",
    "ChordSymbol", "Composition", "Instrument", "Measure", "Part", "Tempo",
    "composition_from_dict", "composition_to_dict", "frac_from_str", "frac_to_str",
]
