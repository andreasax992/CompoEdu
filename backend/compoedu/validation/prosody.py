"""Validador de prosodia: correspondencia entre acentos lingüísticos y posiciones métricas.

Solo evalúa notas con letra cuyo ``stress`` ha sido calculado por el analizador (castellano).
Reglas (por nota, sobre la posición de ataque del sonido; las notas ligadas cuentan una vez):

* tónica en una subdivisión (nivel métrico 3)            → error  ``PROSODY_STRESS_ON_WEAK_POSITION``
* tónica en un pulso débil de compás simple (nivel 2)    → aviso  ``PROSODY_STRESS_ON_WEAK_BEAT``
* átona de palabra polisílaba en el primer tiempo        → aviso  ``PROSODY_UNSTRESSED_ON_DOWNBEAT``

Los avisos no impiden aceptar la obra: son criterios musicales discutibles (un compositor puede
elegir cargar una átona), mientras que una tónica en subdivisión suena casi siempre forzada.
"""

from __future__ import annotations

from ..model.events import Note
from ..model.score import Composition
from ..model.timeline import metric_level_at, place_events, sounding_spans
from .report import ValidationReport, Violation


def validate_prosody(comp: Composition, voice: int = 1, verse: int = 1) -> ValidationReport:
    report = ValidationReport()
    for part in comp.parts:
        if voice not in {v for m in part.measures for v in m.voices}:
            continue
        for span in sounding_spans(place_events(part, voice)):
            first = span.pieces[0]
            ev = first.event
            if span.is_rest or not isinstance(ev, Note) or ev.lyric is None or ev.lyric.verse != verse or ev.lyric.stress is None:
                continue
            level = metric_level_at(part, span.onset)
            ts = part.time_signature_at(first.measure_index)
            text = ev.lyric.text.replace("‿", " ")
            where = dict(part_id=part.id, measure=first.measure_number, voice=voice, offset=first.local_offset)
            if ev.lyric.stress and level == 3:
                report.violations.append(Violation("PROSODY_STRESS_ON_WEAK_POSITION", f"La sílaba tónica «{text}» cae en una subdivisión del compás.", **where))
            elif ev.lyric.stress and level == 2 and ts is not None and not ts.is_compound and not ts.is_additive:
                report.violations.append(Violation("PROSODY_STRESS_ON_WEAK_BEAT", f"La sílaba tónica «{text}» cae en un pulso débil.", severity="warning", **where))
            elif not ev.lyric.stress and level == 0 and ev.lyric.syllabic in ("begin", "middle", "end"):
                report.violations.append(Violation("PROSODY_UNSTRESSED_ON_DOWNBEAT", f"La sílaba átona «{text}» cae en el primer tiempo.", severity="warning", **where))
    return report
