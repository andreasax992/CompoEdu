"""Letra: encaje en una melodía, plantilla métrica y proveedor de IA (siempre validado)."""

from . import ai
from .fit import LyricsFitError, fit_lyrics, note_slots, syllable_template

__all__ = ["ai", "LyricsFitError", "fit_lyrics", "note_slots", "syllable_template"]
