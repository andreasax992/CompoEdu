"""Prosodia del castellano: silabificación, sílaba tónica y sinalefas, por reglas deterministas.

Reglas aplicadas (ortografía académica):
* Vocales abiertas a, e, o; cerradas i, u (ü). Diptongo = abierta+cerrada, cerrada+abierta o
  dos cerradas distintas, siempre que la cerrada no lleve tilde. Hiato = dos abiertas, o una
  cerrada tónica (í, ú) junto a otra vocal. Triptongo = cerrada+abierta+cerrada (buey, estudiáis).
* «y» final de palabra funciona como vocal cerrada (hoy, muy, rey); en otro sitio es consonante.
* «qu», «gu» ante e/i: la u es muda (que-so, gui-ta-rra); «gü» sí suena (pin-güi-no).
* ch, ll, rr son una sola consonante. Grupos inseparables: pr pl br bl fr fl tr dr cr cl gr gl kr kl.
* Entre vocales: 1 consonante → pasa a la sílaba siguiente; 2 → se separan salvo grupo inseparable;
  3 → se separa tras la 2.ª salvo que las dos últimas formen grupo inseparable; 4 → 2 + 2.
* Tónica: con tilde, la que la lleva; sin tilde, llana (penúltima) si acaba en vocal, n o s, y
  aguda (última) en los demás casos. Monosílabos: tónicos salvo la lista de palabras átonas.
  Los adverbios en -mente llevan dos acentos (el de la base y «men»).
* Sinalefa: vocal final + vocal inicial (o h + vocal) de palabras contiguas se funden en una sola
  unidad métrica (mi‿al-ma), salvo que medie puntuación fuerte.

Límites conocidos (no se esconden): no distingue prefijos (sub-ra-yar se silabifica su-bra-yar),
no resuelve la dialefa «poética» (hiato forzado por el compositor), no conoce extranjerismos ni
siglas, y la lista de monosílabos átonos y de falsos adverbios en -mente es finita.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

ELISION = "‿"

_OPEN = set("aeoáéó")
_CLOSED_PLAIN = set("iuü")
_CLOSED_ACCENTED = set("íú")
_VOWELS = _OPEN | _CLOSED_PLAIN | _CLOSED_ACCENTED
_INSEPARABLE = {"pr", "pl", "br", "bl", "fr", "fl", "tr", "dr", "cr", "cl", "gr", "gl", "kr", "kl"}
_DIGRAPHS = {"ch", "ll", "rr"}
_ATONIC = {
    "el", "la", "los", "las", "un", "mi", "tu", "su", "mis", "tus", "sus", "me", "te", "se", "lo", "le", "les", "nos", "os",
    "de", "del", "a", "al", "en", "con", "por", "sin", "tras", "que", "y", "e", "o", "u", "ni", "si", "pues", "cual", "cuyo",
}
_NOT_ADVERBS = {"demente", "clemente", "inclemente", "vehemente", "aliemente"}
_STRONG_PUNCT = set(".;:!?¡¿…")
_WORD_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+(?:['’-][A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)*")


@dataclass(frozen=True)
class Syllable:
    text: str
    stressed: bool


@dataclass(frozen=True)
class WordAnalysis:
    text: str
    syllables: tuple[Syllable, ...]
    tonic_word: bool  # False = palabra átona (artículo, preposición...): no pide acento métrico


@dataclass(frozen=True)
class Unit:
    """Unidad métrica: una sílaba, o varias fundidas por sinalefa."""

    text: str
    stressed: bool
    syllabic: str  # single | begin | middle | end
    word_index: int
    atonic: bool  # toda la unidad pertenece a palabras átonas
    elided: bool  # resultado de una sinalefa


@dataclass(frozen=True)
class LineAnalysis:
    text: str
    words: tuple[WordAnalysis, ...]
    units: tuple[Unit, ...]

    @property
    def count(self) -> int:
        return len(self.units)

    @property
    def pattern(self) -> str:
        """Acentos de la línea: «x X x X» (X = tónica)."""
        return " ".join("X" if u.stressed else "x" for u in self.units)


# ---------------------------------------------------------------------------
def _lower(s: str) -> str:
    return s.lower()


def _units_of(word: str) -> list[tuple[str, str]]:
    """Divide la palabra en unidades ('V', texto) / ('C', texto) aplicando los digrafos y la u muda."""
    w = _lower(word)
    out: list[tuple[str, str]] = []
    i, n = 0, len(word)
    while i < n:
        c = w[i]
        nxt = w[i + 1] if i + 1 < n else ""
        if c in "qg" and nxt == "u" and i + 2 < n and w[i + 2] in "eéií" and not (c == "g" and False):
            out.append(("C", word[i : i + 2]))  # que, qui, gue, gui: la u es muda
            i += 2
            continue
        if c + nxt in _DIGRAPHS:
            out.append(("C", word[i : i + 2]))
            i += 2
            continue
        if c in _VOWELS or (c == "y" and i == n - 1):
            out.append(("V", word[i]))
        else:
            out.append(("C", word[i]))
        i += 1
    return out


def _hiatus(a: str, b: str) -> bool:
    a, b = _lower(a), _lower(b)
    if a in _OPEN and b in _OPEN:
        return True
    if (a in _CLOSED_ACCENTED and b in _VOWELS) or (b in _CLOSED_ACCENTED and a in _VOWELS):
        return True
    return a == b  # vocales cerradas iguales (chiita)


def _split_cluster(cons: list[str]) -> int:
    """Cuántas consonantes del grupo se quedan en la sílaba anterior (coda)."""
    n = len(cons)
    if n <= 1:
        return 0
    if n == 2:
        return 0 if (cons[0].lower() + cons[1].lower()) in _INSEPARABLE else 1
    if (cons[-2].lower() + cons[-1].lower()) in _INSEPARABLE:
        return n - 2
    return n - 1


def syllabify(word: str) -> list[str]:
    units = _units_of(word)
    nuclei: list[list[int]] = []  # índices de unidades que forman cada núcleo vocálico
    for idx, (kind, ch) in enumerate(units):
        if kind != "V":
            continue
        if nuclei and nuclei[-1][-1] == idx - 1 and not _hiatus(units[nuclei[-1][-1]][1], ch):
            nuclei[-1].append(idx)
        else:
            nuclei.append([idx])
    if not nuclei:
        return [word]
    cuts: list[int] = []  # posiciones (índice de unidad) donde empieza cada sílaba tras la primera
    for prev, cur in zip(nuclei, nuclei[1:]):
        between = list(range(prev[-1] + 1, cur[0]))
        cons = [units[i][1] for i in between]
        cuts.append(cur[0] if not between else between[_split_cluster(cons)] if _split_cluster(cons) < len(between) else cur[0])
    bounds = [0] + cuts + [len(units)]
    return ["".join(u[1] for u in units[a:b]) for a, b in zip(bounds, bounds[1:])]


def _stress_index(word: str, syls: list[str]) -> int:
    for i, s in enumerate(syls):
        if any(c in "áéíóúÁÉÍÓÚ" for c in s):
            return i
    if len(syls) == 1:
        return 0
    last = _lower(word)[-1]
    return len(syls) - 2 if last in "aeiouns" else len(syls) - 1


def analyze_word(word: str) -> WordAnalysis:
    syls = syllabify(word)
    low = _lower(word)
    stressed = {_stress_index(word, syls)}
    if low.endswith("mente") and len(low) > 5 and low not in _NOT_ADVERBS and len(syls) >= 3:
        base_syls = syllabify(word[:-5])
        base_idx = _stress_index(word[:-5], base_syls)
        if base_idx < len(syls):
            stressed = {base_idx, len(syls) - 2}
    tonic = not (len(syls) == 1 and low in _ATONIC and not any(c in "áéíóú" for c in low))
    if not tonic:
        stressed = set()
    return WordAnalysis(word, tuple(Syllable(s, i in stressed) for i, s in enumerate(syls)), tonic)


def tokenize(text: str) -> list[str]:
    return _WORD_RE.findall(text)


def _ends_in_vowel(s: str) -> bool:
    return _lower(s)[-1] in _VOWELS or _lower(s)[-1] == "y"


def _starts_with_vowel(s: str) -> bool:
    low = _lower(s)
    if low[0] in _VOWELS:
        return True
    return low[0] == "h" and len(low) > 1 and low[1] in _VOWELS


def analyze_line(line: str, sinalefas: bool = True) -> LineAnalysis:
    matches = list(_WORD_RE.finditer(line))
    words = tuple(analyze_word(m.group(0)) for m in matches)
    # unidades base (sílabas) con sus marcas de principio/fin de palabra
    base: list[dict] = []
    for wi, w in enumerate(words):
        for si, s in enumerate(w.syllables):
            base.append(dict(text=s.text, stressed=s.stressed, first=si == 0, last=si == len(w.syllables) - 1,
                             wi=wi, atonic=not w.tonic_word, elided=False))
    merged: list[dict] = []
    for b in base:
        prev = merged[-1] if merged else None
        if sinalefas and prev is not None and prev["last"] and b["first"] and prev["wi"] != b["wi"]:
            gap = line[matches[prev["wi_end"]].end() : matches[b["wi"]].start()] if "wi_end" in prev else \
                line[matches[prev["wi"]].end() : matches[b["wi"]].start()]
            if not any(c in _STRONG_PUNCT for c in gap) and _ends_in_vowel(prev["text"]) and _starts_with_vowel(b["text"]):
                prev.update(text=prev["text"] + ELISION + b["text"], stressed=prev["stressed"] or b["stressed"],
                            last=b["last"], atonic=prev["atonic"] and b["atonic"], elided=True, wi_end=b["wi"])
                continue
        merged.append(dict(b))
    units = []
    for m in merged:
        syllabic = "single" if m["first"] and m["last"] else "begin" if m["first"] else "end" if m["last"] else "middle"
        units.append(Unit(m["text"], m["stressed"], syllabic, m["wi"], m["atonic"], m["elided"]))
    return LineAnalysis(line.strip(), words, tuple(units))


def analyze_text(text: str, sinalefas: bool = True) -> list[LineAnalysis]:
    return [analyze_line(ln, sinalefas) for ln in text.splitlines() if tokenize(ln)]
