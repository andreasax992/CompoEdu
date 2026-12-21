"""Generador determinista de ritmo, melodía y música a partir de letra."""

from .engine import FORMS, GenerationResult, GenerationSpec, generate, plan_sections
from .rhythm import GenerationImpossible

__all__ = ["FORMS", "GenerationImpossible", "GenerationResult", "GenerationSpec", "generate", "plan_sections"]
