"""Aplicación FastAPI: une generador, validadores, exportadores, prosodia, letra, proyectos y plantillas."""

from __future__ import annotations

import os
import random
import re
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import Body, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .. import __version__
from ..constraints import MelodyConstraints, parse_melody_directive, parse_rhythm_directive
from ..generator import GenerationImpossible, GenerationSpec, generate
from ..lyrics import LyricsFitError, ai, fit_lyrics, syllable_template
from ..midi.writer import MidiExportError, composition_to_midi
from ..model import (KeySignature, Pitch, TimeSignature, check_integrity, composition_from_dict, composition_to_dict, frac_to_str)
from ..model.score import Composition
from ..musicxml.reader import MusicXMLImportError, extract_mxl, import_musicxml
from ..musicxml.writer import ExportError, composition_to_musicxml, musicxml_to_mxl
from ..playback import render_payload
from ..prosody import analyze_text
from ..validation import validate_melody, validate_prosody, validate_rhythm
from ..validation.report import ValidationReport
from .curriculum import LEVELS, TERMS, default_templates
from .storage import Storage

GALICIAN_WARNING = ("El análisis prosódico del gallego NO está implementado: la letra se analiza con reglas del castellano "
                    "y la comprobación de acentos no es fiable para el gallego.")
MAX_UPLOAD = 10 * 1024 * 1024


# --------------------------------------------------------------------------- esquemas
class GenerateIn(BaseModel):
    mode: str = "both"
    title: str = "Composición"
    level: str = "Personalizado"
    term: str = "Curso completo"
    language: str = "es"
    meter: str = "4/4"
    key: str = "Do mayor"
    tempo_bpm: int = 100
    bars: int = 8
    form: str = "Libre"
    voices: str = "Una voz"
    range_low: str | None = None
    range_high: str | None = None
    rhythm_directive: str = ""
    melody_directive: str = ""
    lyrics: str = ""
    prompt: str = ""
    seed: int | None = None
    composition: dict | None = None


class ValidateIn(BaseModel):
    composition: dict
    rhythm_directive: str = ""
    melody_directive: str = ""
    range_low: str | None = None
    range_high: str | None = None
    language: str = "es"


class CompIn(BaseModel):
    composition: dict


class ProsodyIn(BaseModel):
    text: str
    language: str = "es"


class FitIn(BaseModel):
    composition: dict
    text: str
    language: str = "es"
    verse: int = 1


class SuggestIn(BaseModel):
    composition: dict
    prompt: str = ""
    language: str = "es"
    rhyme: str = "libre"
    stanza_lines: int = 4


class ProjectIn(BaseModel):
    name: str | None = None
    state: dict
    label: str | None = None


class TemplatePut(BaseModel):
    key: str
    template: dict


# --------------------------------------------------------------------------- utilidades
def _err(status: int, message: str, **extra) -> HTTPException:
    return HTTPException(status, {"message": message, **extra} if extra else message)


def _comp(d: dict) -> Composition:
    try:
        return composition_from_dict(d)
    except (KeyError, ValueError, TypeError, AttributeError, ZeroDivisionError) as e:
        raise _err(422, f"La composición no es válida: {type(e).__name__}: {e}") from e


def _parse_meter(text: str) -> TimeSignature:
    m = re.fullmatch(r"\s*(\d{1,2})\s*/\s*(\d{1,2})\s*", text or "")
    if not m:
        raise _err(422, f"Compás no válido: «{text}». Usa por ejemplo 4/4 o 6/8.")
    try:
        return TimeSignature(int(m.group(1)), int(m.group(2)))
    except ValueError as e:
        raise _err(422, f"Compás no válido: {e}") from e


def _parse_key(text: str) -> KeySignature:
    try:
        return KeySignature.from_name(text)
    except ValueError as e:
        raise _err(422, str(e)) from e


def _violation(v) -> dict:
    return {"code": v.code, "message": v.message, "severity": v.severity, "part_id": v.part_id,
            "measure": v.measure, "voice": v.voice, "offset": frac_to_str(v.offset) if v.offset is not None else None}


def _issue(i) -> dict:
    return {"code": i.code, "message": i.message, "part_id": i.part_id, "measure": i.measure, "voice": i.voice}


def validation_out(reports: list[ValidationReport | None], integrity) -> dict:
    vs = [_violation(v) for r in reports if r for v in r.violations]
    ints = [_issue(i) for i in integrity]
    return {"ok": not ints and not any(v["severity"] == "error" for v in vs), "violations": vs, "integrity": ints}


def _has_lyrics(comp: Composition) -> bool:
    return any(getattr(e, "lyric", None) for p in comp.parts for m in p.measures for evs in m.voices.values() for e in evs)


def _range(low: str | None, high: str | None) -> MelodyConstraints:
    try:
        return MelodyConstraints(range_low=Pitch.parse(low) if low else None, range_high=Pitch.parse(high) if high else None)
    except ValueError as e:
        raise _err(422, f"Ámbito no válido: {e}") from e


def _constraints(rhythm_text: str, melody_text: str, low: str | None, high: str | None):
    r = parse_rhythm_directive(rhythm_text or "")
    m = parse_melody_directive(melody_text or "")
    conflicts: list[str] = []
    try:
        melody = m.constraints.merge(_range(low, high))
    except ValueError as e:
        conflicts.append(str(e))
        melody = m.constraints
    conflicts += r.constraints.conflicts() + melody.conflicts()
    interp = {
        "rhythm": {"unrecognized": [{"clause": u.clause, "reason": u.reason} for u in r.unrecognized], "assumptions": list(r.assumptions)},
        "melody": {"unrecognized": [{"clause": u.clause, "reason": u.reason} for u in m.unrecognized], "assumptions": list(m.assumptions)},
        "conflicts": list(dict.fromkeys(conflicts)),
    }
    return r.constraints, melody, interp


def _render(comp: Composition) -> dict:
    return render_payload(comp)


def _musicxml_or_none(comp: Composition, messages: list[str]) -> str | None:
    try:
        return composition_to_musicxml(comp)
    except ExportError as e:
        messages.append(f"No se pudo generar MusicXML: {e}")
        return None


def _lang_messages(language: str) -> list[str]:
    return [GALICIAN_WARNING] if language in ("gl", "es+gl") else []


def _filename(title: str, ext: str) -> str:
    base = re.sub(r"[^\w\- ]+", "", title or "composicion", flags=re.UNICODE).strip().replace(" ", "_") or "composicion"
    return f"{base}.{ext}"


def _ascii(name: str, ext: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return plain if plain.endswith("." + ext) and len(plain) > len(ext) + 1 else f"composicion.{ext}"


def _attachment(data: bytes | str, title: str, ext: str, media: str) -> Response:
    name = _filename(title, ext)
    body = data.encode("utf-8") if isinstance(data, str) else data
    return Response(body, media_type=media, headers={
        "Content-Disposition": f"attachment; filename=\"{_ascii(name, ext)}\"; filename*=UTF-8''{quote(name)}"})


# --------------------------------------------------------------------------- aplicación
def create_app(storage: Storage | None = None, web_dir: Path | None = None) -> FastAPI:
    app = FastAPI(title="CompoEdu", version=__version__)
    store = storage or Storage()

    @app.get("/api/health")
    def health():
        return {"ok": True, "version": __version__, "ai_available": ai.available()}

    # -- generación -------------------------------------------------------------------
    @app.post("/api/generate")
    def api_generate(req: GenerateIn):
        messages = _lang_messages(req.language)
        if req.voices != "Una voz":
            messages.append(f"Solo se genera «Una voz»: la opción «{req.voices}» aún no está implementada.")
        ts, key = _parse_meter(req.meter), _parse_key(req.key)
        rhythm, melody, interp = _constraints(req.rhythm_directive, req.melody_directive, req.range_low, req.range_high)
        seed = req.seed if req.seed is not None else random.randrange(1, 10**9)
        lyrics_info: dict[str, Any] = {"syllable_template": None, "prosody": None, "ai_used": False, "messages": []}
        meta = {"level": req.level, "term": req.term, "rhythm_directive": req.rhythm_directive, "melody_directive": req.melody_directive}

        if req.mode == "lyrics_from_music":
            if not req.composition:
                raise _err(422, "Para generar la letra a partir de la música hace falta una composición (impórtala o genérala antes).")
            comp = _comp(req.composition)
            comp.language = req.language
            result = None
        else:
            text = req.lyrics.strip()
            if req.mode == "music_from_lyrics" and not text:
                raise _err(422, "Para generar la música a partir de la letra hace falta escribir la letra.")
            spec = GenerationSpec(title=req.title, time_signature=ts, key=key, tempo_bpm=req.tempo_bpm, bars=req.bars, form=req.form,
                                  rhythm=rhythm, melody=melody, seed=seed, lyrics_text=text or None, language=req.language, metadata=meta)
            try:
                result = generate(spec)
            except GenerationImpossible as e:
                raise _err(422, str(e), conflicts=list(e.conflicts)) from e
            except ValueError as e:
                raise _err(422, str(e)) from e
            comp = result.composition
            messages += result.messages
            comp.language = req.language
            comp.metadata.update(meta)

        if req.mode in ("both", "lyrics_from_music") and not _has_lyrics(comp):
            lyrics_info["syllable_template"] = syllable_template(comp)
            if req.lyrics.strip():
                try:
                    comp, fit_msgs = fit_lyrics(comp, req.lyrics)
                    lyrics_info["messages"] += fit_msgs
                except LyricsFitError as e:
                    raise _err(422, str(e), syllables=e.syllables, notes=e.notes, line_counts=e.line_counts) from e
            elif ai.available():
                try:
                    _, comp, n = ai.suggest_lyrics(comp, req.prompt, req.language)
                    lyrics_info["ai_used"] = True
                    lyrics_info["messages"].append(f"Letra propuesta por IA y validada (intento {n}).")
                except ai.AIFailed as e:
                    lyrics_info["messages"].append(f"La IA no pudo proporcionar una letra válida: {e}")
            else:
                lyrics_info["messages"].append("Sin IA configurada: escribe la letra siguiendo la plantilla de sílabas y pulsa «Encajar letra».")

        integrity = check_integrity(comp)
        r_rep, m_rep = validate_rhythm(comp, rhythm), validate_melody(comp, melody)
        p_rep = validate_prosody(comp) if _has_lyrics(comp) else None
        lyrics_info["prosody"] = validation_out([p_rep], []) if p_rep else None
        val = validation_out([r_rep, m_rep, p_rep], integrity)
        return {"ok": val["ok"], "seed": result.seed if result else seed, "composition": composition_to_dict(comp),
                "musicxml": _musicxml_or_none(comp, messages), **_render(comp), "validation": val,
                "interpretation": interp, "lyrics": lyrics_info, "messages": messages}

    # -- validar / dibujar / exportar -------------------------------------------------------
    @app.post("/api/validate")
    def api_validate(req: ValidateIn):
        comp = _comp(req.composition)
        rhythm, melody, interp = _constraints(req.rhythm_directive, req.melody_directive, req.range_low, req.range_high)
        p_rep = validate_prosody(comp) if _has_lyrics(comp) else None
        return {"validation": validation_out([validate_rhythm(comp, rhythm), validate_melody(comp, melody), p_rep], check_integrity(comp)),
                "interpretation": interp, "prosody": validation_out([p_rep], []) if p_rep else None}

    def _integral(comp: Composition) -> None:
        issues = check_integrity(comp)
        if issues:
            raise _err(409, "La composición no es íntegra: no se puede dibujar ni exportar.", integrity=[_issue(i) for i in issues])

    @app.post("/api/render")
    def api_render(req: CompIn):
        comp = _comp(req.composition)
        _integral(comp)
        msgs: list[str] = []
        return {"musicxml": _musicxml_or_none(comp, msgs), **_render(comp), "integrity": []}

    @app.post("/api/export/{fmt}")
    def api_export(fmt: str, req: CompIn):
        comp = _comp(req.composition)
        _integral(comp)
        try:
            if fmt == "musicxml":
                return _attachment(composition_to_musicxml(comp), comp.title, "musicxml", "application/vnd.recordare.musicxml+xml")
            if fmt == "mxl":
                return _attachment(musicxml_to_mxl(composition_to_musicxml(comp)), comp.title, "mxl", "application/vnd.recordare.musicxml")
            if fmt == "midi":
                return _attachment(composition_to_midi(comp), comp.title, "mid", "audio/midi")
        except (ExportError, MidiExportError) as e:
            raise _err(409, str(e)) from e
        raise _err(404, f"Formato «{fmt}» no disponible. Disponibles: musicxml, mxl, midi (PDF, WAV y MP3 están pendientes).")

    @app.post("/api/import")
    async def api_import(file: UploadFile = File(...)):
        data = await file.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise _err(413, "El archivo supera los 10 MB.")
        try:
            xml = extract_mxl(data) if (file.filename or "").lower().endswith(".mxl") or data[:2] == b"PK" else data
            res = import_musicxml(xml)
        except MusicXMLImportError as e:
            raise _err(422, str(e)) from e
        return {"composition": composition_to_dict(res.composition), "warnings": res.warnings}

    # -- prosodia y letra ---------------------------------------------------------------------
    @app.post("/api/prosody/analyze")
    def api_prosody(req: ProsodyIn):
        lines = analyze_text(req.text)
        out = [{"text": ln.text, "count": ln.count, "pattern": ln.pattern,
                "syllables": [{"text": u.text, "stressed": u.stressed, "word": ln.words[u.word_index].text if u.word_index < len(ln.words) else "",
                               "syllabic": u.syllabic} for u in ln.units]} for ln in lines]
        return {"lines": out, "total_syllables": sum(ln.count for ln in lines), "messages": _lang_messages(req.language)}

    @app.post("/api/lyrics/fit")
    def api_fit(req: FitIn):
        comp = _comp(req.composition)
        try:
            new, msgs = fit_lyrics(comp, req.text, verse=req.verse)
        except LyricsFitError as e:
            raise _err(422, str(e), syllables=e.syllables, notes=e.notes, line_counts=e.line_counts) from e
        return {"composition": composition_to_dict(new), "prosody": validation_out([validate_prosody(new)], []),
                "messages": msgs + _lang_messages(req.language)}

    @app.post("/api/lyrics/suggest")
    def api_suggest(req: SuggestIn):
        if not ai.available():
            raise _err(503, "IA no configurada: define la variable de entorno ANTHROPIC_API_KEY y reinicia CompoEdu.")
        comp = _comp(req.composition)
        try:
            text, fitted, n = ai.suggest_lyrics(comp, req.prompt, req.language, req.rhyme, req.stanza_lines)
        except ai.AIFailed as e:
            raise _err(502, str(e)) from e
        return {"text": text, "composition": composition_to_dict(fitted), "prosody": validation_out([validate_prosody(fitted)], []), "attempts": n}

    # -- proyectos --------------------------------------------------------------------------------
    @app.get("/api/projects")
    def projects_list():
        return store.list_projects()

    @app.post("/api/projects")
    def projects_create(req: ProjectIn):
        return store.create_project((req.name or "Sin título").strip() or "Sin título", req.state, req.label)

    @app.get("/api/projects/{pid}")
    def projects_get(pid: int):
        p = store.get_project(pid)
        if not p:
            raise _err(404, "Proyecto no encontrado.")
        return p

    @app.put("/api/projects/{pid}")
    def projects_put(pid: int, req: ProjectIn):
        r = store.save_version(pid, req.state, req.name, req.label)
        if not r:
            raise _err(404, "Proyecto no encontrado.")
        return r

    @app.get("/api/projects/{pid}/versions/{n}")
    def projects_version(pid: int, n: int):
        v = store.get_version(pid, n)
        if not v:
            raise _err(404, "Versión no encontrada.")
        return v

    @app.delete("/api/projects/{pid}")
    def projects_delete(pid: int):
        if not store.delete_project(pid):
            raise _err(404, "Proyecto no encontrado.")
        return {"ok": True}

    # -- plantillas ------------------------------------------------------------------------------------
    @app.get("/api/curriculum")
    def curriculum_get():
        t = default_templates()
        for k, v in store.user_templates().items():
            t[k] = {**v, "source": "usuaria"}
        return {"levels": LEVELS, "terms": TERMS, "templates": t}

    @app.put("/api/curriculum")
    def curriculum_put(req: TemplatePut):
        level, _, term = req.key.partition("|")
        if level not in LEVELS or term not in TERMS:
            raise _err(422, "Clave no válida: usa «nivel|trimestre» con valores de la lista.")
        store.put_template(req.key, {k: v for k, v in req.template.items() if k != "source"})
        return {"ok": True}

    @app.delete("/api/curriculum")
    def curriculum_delete(key: str):
        store.delete_template(key)
        return {"ok": True}

    # -- interfaz web (si está compilada) --------------------------------------------------------------------------
    dist = web_dir or Path(__file__).resolve().parent.parent / "web" / "dist"
    if (dist / "index.html").exists():
        if (dist / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith("api/"):
                raise _err(404, "Ruta no encontrada.")
            f = (dist / path).resolve()
            if path and f.is_file() and dist.resolve() in f.parents:
                return FileResponse(f)
            return FileResponse(dist / "index.html")
    else:
        @app.get("/", include_in_schema=False)
        def no_web():
            return JSONResponse({"detail": "La interfaz web no está compilada en esta instalación. La API está en /docs."})

    @app.exception_handler(HTTPException)
    async def http_exc(_, exc: HTTPException):
        d = exc.detail
        return JSONResponse({"detail": d}, status_code=exc.status_code)

    return app


def get_app() -> FastAPI:
    return create_app()
