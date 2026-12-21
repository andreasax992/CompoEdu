"""Análisis prosódico (castellano). El gallego está pendiente."""

from .es import ELISION, LineAnalysis, Syllable, Unit, WordAnalysis, analyze_line, analyze_text, analyze_word, syllabify, tokenize

__all__ = ["ELISION", "LineAnalysis", "Syllable", "Unit", "WordAnalysis", "analyze_line", "analyze_text", "analyze_word", "syllabify", "tokenize"]
