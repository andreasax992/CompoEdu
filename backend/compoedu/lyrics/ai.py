"""Letra con IA (opcional). La IA solo PROPONE: todo texto pasa por el encaje sílaba-nota y la validación prosódica.

Requiere la variable de entorno ``ANTHROPIC_API_KEY``. Sin clave, el resto de la aplicación funciona igual.
El modelo se elige con ``COMPOEDU_MODEL`` (por defecto ``claude-sonnet-5-5``).
Esta ruta está probada solo con un transporte simulado; no se ha probado contra la API real.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Callable

from ..model.score import Composition
from ..validation.prosody import validate_prosody
from .fit import LyricsFitError, fit_lyrics, syllable_template

API_URL = "https://api.anthropic.com/v1/messages"
MAX_ATTEMPTS = 3

Transport = Callable[[str, str], str]  # (system, user) -> texto


class AIUnavailable(RuntimeError):
    pass


class AIFailed(RuntimeError):
    def __init__(self, message: str, attempts: int, last_text: str = ""):
        super().__init__(message)
        self.attempts, self.last_text = attempts, last_text


def available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def _default_transport(system: str, user: str) -> str:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise AIUnavailable("IA no configurada: define la variable de entorno ANTHROPIC_API_KEY y reinicia CompoEdu.")
    body = json.dumps({"model": os.environ.get("COMPOEDU_MODEL", "claude-sonnet-5-5"), "max_tokens": 1024,
                       "system": system, "messages": [{"role": "user", "content": user}]}).encode("utf-8")
    req = urllib.request.Request(API_URL, data=body, method="POST", headers={
        "content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise AIFailed(f"La API de IA respondió con error {e.code}.", 0) from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise AIFailed(f"No se pudo contactar con la API de IA: {e}", 0) from e
    return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()


SYSTEM = ("Eres un letrista para canciones escolares de conservatorio. Escribes SOLO la letra, un verso por línea, "
          "sin título, sin numeración y sin comentarios. Respetas EXACTAMENTE el número de sílabas métricas pedido en cada verso "
          "(la sinalefa une la vocal final de una palabra con la inicial de la siguiente en una sola sílaba) y haces coincidir "
          "las sílabas tónicas con las posiciones marcadas con X.")


def _prompt(template: list[dict], prompt: str, language: str, rhyme: str, feedback: str) -> str:
    lines = "\n".join(f"Verso {i + 1}: {t['count']} sílabas, patrón {t['text_pattern']}" for i, t in enumerate(template))
    rhyme_txt = {"consonante": "rima consonante entre versos pares", "asonante": "rima asonante entre versos pares"}.get(rhyme, "sin rima obligatoria")
    lang = {"gl": "gallego", "es+gl": "castellano y gallego"}.get(language, "castellano")
    out = f"Idioma: {lang}. Tema: {prompt or 'libre, adecuado para niñas y niños'}. {rhyme_txt}.\n{lines}"
    if feedback:
        out += f"\nEl intento anterior falló: {feedback} Corrígelo."
    return out


def suggest_lyrics(comp: Composition, prompt: str = "", language: str = "es", rhyme: str = "libre", stanza_lines: int | None = None,
                   transport: Transport | None = None) -> tuple[str, Composition, int]:
    """Pide una letra, la encaja y la valida. Reintenta hasta ``MAX_ATTEMPTS`` con la causa del fallo."""
    send = transport or _default_transport
    template = syllable_template(comp)
    if not template:
        raise AIFailed("La melodía no tiene notas a las que poner letra.", 0)
    feedback, text = "", ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        text = send(SYSTEM, _prompt(template, prompt, language, rhyme, feedback))
        try:
            fitted, _ = fit_lyrics(comp, text)
        except LyricsFitError as e:
            feedback = f"{e} Recuentos por verso: {e.line_counts}; se piden {[t['count'] for t in template]}."
            continue
        errors = [v for v in validate_prosody(fitted).violations if v.severity == "error"]
        if errors:
            feedback = "Sílabas tónicas en posición débil: " + "; ".join(v.message for v in errors[:3])
            continue
        return text, fitted, attempt
    raise AIFailed(f"La IA no produjo una letra válida en {MAX_ATTEMPTS} intentos: {feedback}", MAX_ATTEMPTS, text)
