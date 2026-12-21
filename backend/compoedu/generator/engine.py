"""Motor de generación: planifica, genera, monta la partitura y la verifica con los validadores.

La generación propone; los validadores (independientes) comprueban. Si tras ``MAX_ATTEMPTS`` semillas
distintas sigue habiendo incumplimientos obligatorios, se devuelve la mejor propuesta con ``ok=False``
y el informe completo: nunca se presenta como correcta una composición que no lo es.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from fractions import Fraction

from ..constraints.melody import MelodyConstraints
from ..constraints.rhythm import RhythmConstraints
from ..model.duration import Duration
from ..model.events import Lyric, Note, Rest
from ..model.integrity import Issue, check_integrity
from ..model.key import KeySignature
from ..model.meter import TimeSignature
from ..model.score import Composition, Instrument, Measure, Part, Tempo
from ..prosody import analyze_text
from ..validation.melody import validate_melody
from ..validation.prosody import validate_prosody
from ..validation.report import ValidationReport
from ..validation.rhythm import validate_rhythm
from .melody import MelodyPlan, generate_pitches
from .rhythm import GenerationImpossible, Token, generate_bars
from .text_rhythm import rhythm_from_units

MAX_ATTEMPTS = 40
FORMS = ("libre", "a", "ab", "aba", "estrofa y estribillo", "pregunta-respuesta")


@dataclass
class GenerationSpec:
    title: str = "Composición"
    time_signature: TimeSignature = field(default_factory=lambda: TimeSignature(4, 4))
    key: KeySignature = field(default_factory=lambda: KeySignature(0))
    tempo_bpm: int = 100
    bars: int = 8
    form: str = "Libre"
    rhythm: RhythmConstraints = field(default_factory=RhythmConstraints)
    melody: MelodyConstraints = field(default_factory=MelodyConstraints)
    seed: int = 0
    lyrics_text: str | None = None
    language: str = "es"
    metadata: dict = field(default_factory=dict)


@dataclass
class GenerationResult:
    composition: Composition
    seed: int
    attempts: int
    rhythm_report: ValidationReport
    melody_report: ValidationReport
    prosody_report: ValidationReport | None
    integrity: list[Issue]
    messages: list[str]

    @property
    def ok(self) -> bool:
        errors = [v for r in (self.rhythm_report, self.melody_report, self.prosody_report) if r for v in r.violations if v.severity == "error"]
        return not errors and not self.integrity


@dataclass(frozen=True)
class Section:
    start: int
    length: int
    copy_rhythm_of: int | None = None
    copy_pitch_of: int | None = None
    end_degrees: frozenset[int] | None = None


def plan_sections(form: str, bars: int) -> tuple[list[Section], list[str]]:
    f, msgs = form.strip().lower(), []
    if f not in FORMS:
        msgs.append(f"Forma «{form}» no reconocida: se genera una forma libre.")
        f = "libre"
    if f in ("libre", "a"):
        return [Section(0, bars)], msgs
    if f in ("ab", "estrofa y estribillo"):
        if bars < 2:
            return [Section(0, bars)], msgs + ["Con un solo compás no cabe una forma de dos secciones."]
        a = bars // 2
        return [Section(0, a, end_degrees=frozenset({5})), Section(a, bars - a)], msgs
    if f == "aba":
        if bars < 3:
            return [Section(0, bars)], msgs + ["ABA necesita al menos 3 compases: se genera una forma libre."]
        a = max(1, bars // 3)
        b = bars - 2 * a
        return [Section(0, a), Section(a, b, end_degrees=frozenset({5})), Section(a + b, a, 0, 0)], msgs
    # pregunta-respuesta
    if bars < 2:
        return [Section(0, bars)], msgs + ["Con un solo compás no cabe pregunta y respuesta."]
    a = bars // 2
    same = (bars - a) == a
    return [Section(0, a, end_degrees=frozenset({5})), Section(a, bars - a, 0 if same else None)], msgs


def _gather(sections: list[Section]) -> dict[int, int]:
    out: dict[int, int] = {}
    for s in sections:
        if s.copy_rhythm_of is not None:
            src = sections[s.copy_rhythm_of]
            out.update({s.start + k: src.start + k for k in range(s.length)})
    return out


def _tempo_for(ts: TimeSignature, bpm: int) -> Tempo:
    return Tempo(Duration.from_fraction(ts.beat_lengths[0]), Fraction(bpm))


def _assemble(spec: GenerationSpec, bars: list[list[Token]], pitches, lyrics_units) -> Composition:
    it = iter(pitches)
    uit = iter(lyrics_units) if lyrics_units else None
    measures = []
    for i, tokens in enumerate(bars):
        events = []
        for kind, d in tokens:
            if kind == "r":
                events.append(Rest(d))
                continue
            lyric = None
            if uit is not None:
                u = next(uit)
                lyric = Lyric(u.text, u.syllabic, 1, False, u.stressed)
            events.append(Note(d, next(it), lyric=lyric))
        m = Measure(i + 1, {1: events})
        if i == 0:
            m.time_signature, m.key_signature = spec.time_signature, spec.key
        measures.append(m)
    part = Part("P1", "Melodía", Instrument("Voz", 52), measures)
    return Composition(spec.title, _tempo_for(spec.time_signature, spec.tempo_bpm), [part], "CompoEdu",
                       spec.language, dict(spec.metadata))


def _count_notes(bars: list[list[Token]]) -> list[int]:
    return [sum(1 for k, _ in b if k == "n") for b in bars]


def _attempt(spec: GenerationSpec, seed: int):
    rng = random.Random(seed)
    ts = spec.time_signature
    units, line_ends = None, set()
    if spec.lyrics_text:
        lines = analyze_text(spec.lyrics_text)
        units = [u for ln in lines for u in ln.units]
        acc = 0
        for ln in lines:
            acc += ln.count
            line_ends.add(acc - 1)
        bars = rhythm_from_units(units, line_ends, ts, spec.rhythm, rng)
        sections = [Section(0, len(bars))]
    else:
        sections, _ = plan_sections(spec.form, spec.bars)
        bars = generate_bars(ts, spec.rhythm, spec.bars, rng, _gather(sections))
    counts = _count_notes(bars)
    starts = [sum(counts[: i]) for i in range(len(counts) + 1)]
    n = starts[-1]
    copy_pitch: dict[int, int] = {}
    prefs: dict[int, frozenset[int]] = {}
    for s in sections:
        if s.copy_pitch_of is not None:
            src = sections[s.copy_pitch_of]
            for k in range(s.length):
                for j in range(counts[s.start + k]):
                    copy_pitch[starts[s.start + k] + j] = starts[src.start + k] + j
        last_idx = starts[s.start + s.length] - 1
        if s.end_degrees and last_idx < n - 1:
            prefs[last_idx] = s.end_degrees
    pitches = generate_pitches(spec.key, spec.melody, MelodyPlan(n, copy_pitch, prefs), rng)
    return _assemble(spec, bars, pitches, units)


def _verify(spec: GenerationSpec, comp: Composition):
    rhythm = validate_rhythm(comp, spec.rhythm)
    melody = validate_melody(comp, spec.melody)
    prosody = validate_prosody(comp) if spec.lyrics_text else None
    return rhythm, melody, prosody, check_integrity(comp)


def _score(reports) -> int:
    rhythm, melody, prosody, integrity = reports
    n = len(integrity) * 5
    for r in (rhythm, melody, prosody):
        if r is not None:
            n += sum(1 for v in r.violations if v.severity == "error")
    return n


def generate(spec: GenerationSpec) -> GenerationResult:
    conflicts = spec.rhythm.conflicts() + spec.melody.conflicts()
    if conflicts:
        raise GenerationImpossible("Las restricciones se contradicen entre sí.", conflicts)
    msgs = [f"Generador determinista (sin IA), semilla {spec.seed}."]
    _, plan_msgs = plan_sections(spec.form, spec.bars)
    msgs += plan_msgs
    if spec.lyrics_text:
        msgs.append("Música a partir de letra: la duración la determina el texto (el número de compases pedido se ignora).")
    best: tuple[int, Composition, tuple] | None = None
    failures = 0
    last_error: GenerationImpossible | None = None
    attempts = 0
    for attempt in range(MAX_ATTEMPTS):
        attempts += 1
        try:
            comp = _attempt(spec, spec.seed + attempt)
        except GenerationImpossible as e:
            if e.definitive:
                raise  # otra semilla no lo arregla
            last_error, failures = e, failures + 1
            if failures >= 3 and best is None:
                raise
            continue
        reports = _verify(spec, comp)
        score = _score(reports)
        if best is None or score < best[0]:
            best = (score, comp, reports)
        if score == 0:
            break
    if best is None:
        raise last_error or GenerationImpossible("No se pudo generar.")
    _, comp, (rhythm, melody, prosody, integrity) = best
    result = GenerationResult(comp, spec.seed, attempts, rhythm, melody, prosody, integrity, msgs)  # misma semilla base + misma petición = misma salida
    if attempts > 1:
        msgs.append(f"Se necesitaron {attempts} intentos con semillas consecutivas hasta cumplir las restricciones." if result.ok
                    else f"Tras {attempts} intentos persisten incumplimientos: se muestra la mejor propuesta.")
    return result
