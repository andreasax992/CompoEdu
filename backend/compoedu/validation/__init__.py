"""Motor de validación: independiente del generador (la IA propone, los validadores comprueban)."""

from .melody import LineNote, melodic_line, validate_melody
from .report import ValidationReport, Violation
from .rhythm import find_counterbeats, find_syncopations, validate_rhythm

__all__ = [
    "LineNote", "melodic_line", "validate_melody",
    "ValidationReport", "Violation", "find_counterbeats", "find_syncopations", "validate_rhythm",
]
