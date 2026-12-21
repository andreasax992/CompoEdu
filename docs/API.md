# Contrato de la API de CompoEdu (v1)

Servidor: FastAPI en `http://127.0.0.1:8000`. Todo bajo `/api`. JSON UTF-8. Las fracciones viajan SIEMPRE como cadenas `"n/d"`
(`"1/4"`), nunca como decimales. Excepción: tiempos de reproducción (`start_s`, `dur_s`) que son segundos en coma flotante.
Errores: HTTP 4xx/5xx con `{"detail": "mensaje legible en castellano"}` (o `{"detail": {"message": "...", "conflicts": ["..."]}}` en 422 de generación imposible).

## Tipos compartidos

### Composition (el modelo interno, serializado; `schema_version: 1`)
```json
{
  "schema_version": 1, "title": "…", "composer": "", "language": "es", "metadata": {},
  "tempo": {"beat": {"base": "1/4", "dots": 0}, "bpm": "100/1"},
  "parts": [{
    "id": "P1", "name": "Melodía",
    "instrument": {"name": "Voz", "midi_program": 52, "clef": "G", "transposition": 0},
    "measures": [{
      "number": 1,
      "time_signature": {"numerator": 4, "denominator": 4},          // solo si cambia / en el 1.º
      "key_signature": {"fifths": 0, "mode": "major"},               // solo si cambia / en el 1.º
      "actual_length": "1/4",                                          // solo compases incompletos (anacrusa)
      "voices": {"1": [
        {"type": "note", "duration": {"base": "1/4", "dots": 0, "tuplet": {"actual": 3, "normal": 2}},
         "pitch": {"step": "C", "alter": 0, "octave": 4}, "tie_start": false, "tie_stop": false,
         "lyric": {"text": "Can", "syllabic": "begin", "verse": 1, "extend": false, "stress": true}},
        {"type": "rest", "duration": {"base": "1/8", "dots": 0}, "measure_rest": false},
        {"type": "chord", "duration": {...}, "pitches": [{"step":"C","alter":0,"octave":4}, ...], "tie_start": false, "tie_stop": false}
      ]}
    }]
  }]
}
```
`base` ∈ {"2","1","1/2","1/4","1/8","1/16","1/32","1/64","1/128"} (cuadrada…garrapatea). `dots` 0-3. `syllabic` ∈ single|begin|middle|end.
`step` ∈ C D E F G A B (Do Re Mi Fa Sol La Si). `alter` -2..2. `stress` es `true|false|null` (sílaba tónica según el analizador).
Un compás es íntegro si cada voz suma exactamente la capacidad del compás (o `actual_length`).

### Violation / ValidationOut
```json
{"ok": false,
 "violations": [{"code": "FIGURE_FORBIDDEN", "message": "…", "severity": "error|warning",
                 "part_id": "P1", "measure": 3, "voice": 1, "offset": "3/4"}],
 "integrity": [{"code": "MEASURE_OVERFULL", "message": "…", "part_id": "P1", "measure": 2, "voice": 1}]}
```
`ok` = no hay `error` ni problemas de integridad. `offset` = posición dentro del compás, en redondas (`"n/d"`) o `null`.

### Interpretation (qué entendió el intérprete de consignas)
```json
{"rhythm": {"unrecognized": [{"clause": "Que suene alegre", "reason": "…"}], "assumptions": ["…"]},
 "melody": {"unrecognized": [], "assumptions": []},
 "conflicts": ["Se exige y se prohíbe a la vez la figura «corchea» (notas)."]}
```
La interfaz debe MOSTRAR siempre `unrecognized`, `assumptions` y `conflicts` (nada se descarta en silencio).

### PlayEvent (para el reproductor)
```json
{"part": "P1", "voice": 1, "measure": 2, "start_s": 1.2, "dur_s": 0.6, "midi": [60], "lyric": "Can", "beat_level": 0}
```
Ordenados por `start_s`. `midi` vacío = silencio (se omiten en la lista; los silencios no aparecen). `measure` es el número de compás.
Las notas ligadas llegan ya fundidas en un único evento. `beat_level` 0 = tiempo fuerte … 3 = subdivisión.
`GET`/`POST` que devuelven eventos también devuelven `total_seconds` (float) y `measure_starts_s`: `{"1": 0.0, "2": 2.4, …}`.

## Endpoints

### `GET /api/health` → `{"ok": true, "version": "0.6.0", "ai_available": false}`

### `POST /api/generate`
Petición:
```json
{"mode": "both | music_from_lyrics | lyrics_from_music",
 "title": "Canción", "level": "1.º de Grado Elemental", "term": "Primer trimestre", "language": "es",
 "meter": "4/4", "key": "Do mayor", "tempo_bpm": 100, "bars": 8, "form": "Libre",
 "voices": "Una voz", "range_low": "Do4", "range_high": "Sol4",
 "rhythm_directive": "Utilizar exclusivamente negras, blancas y corcheas.",
 "melody_directive": "Empezar y terminar en la tónica.",
 "lyrics": "", "prompt": "", "seed": null,
 "composition": null}
```
- `form` ∈ "Libre", "A", "AB", "ABA", "Estrofa y estribillo", "Pregunta-respuesta".
- `voices` solo "Una voz" está soportado; otros valores devuelven un mensaje en `messages` y se genera una voz.
- `range_low/high` (opcionales, `"Do4"`/`"Sib3"`) se fusionan con lo que diga `melody_directive`.
- `mode = lyrics_from_music` usa `composition` (importada) como música dada.
- `seed` null → el servidor elige uno y lo devuelve (mismo seed + misma petición = misma salida).
Respuesta 200 (siempre, aunque `ok=false`; los incumplimientos van en `validation`):
```json
{"ok": true, "seed": 12345, "composition": {…}, "musicxml": "<?xml …", "events": [PlayEvent…],
 "total_seconds": 19.2, "measure_starts_s": {"1": 0.0},
 "validation": ValidationOut, "interpretation": Interpretation,
 "lyrics": {"syllable_template": [{"measure": 1, "text_pattern": "x X x X", "count": 4}] | null,
            "prosody": ValidationOut | null, "ai_used": false, "messages": ["…"]},
 "messages": ["Texto informativo para la usuaria"]}
```
422 si las restricciones son imposibles (`detail.conflicts`). `ok` = la composición cumple TODAS las restricciones obligatorias.

### `POST /api/validate`
`{"composition": {…}, "rhythm_directive": "", "melody_directive": "", "range_low": null, "range_high": null, "language": "es"}`
→ `{"validation": ValidationOut, "interpretation": Interpretation, "prosody": ValidationOut | null}`

### `POST /api/render`
`{"composition": {…}}` → `{"musicxml": "…", "events": [...], "total_seconds": 0, "measure_starts_s": {}, "integrity": [...]}`
(409 con `detail.message` si la composición no es íntegra: no se puede dibujar ni exportar.)

### `POST /api/export/{fmt}`  con `fmt` ∈ `musicxml | mxl | midi`
Cuerpo `{"composition": {…}}` → archivo (`Content-Disposition: attachment; filename="titulo.musicxml"`). 409 si no es íntegra.
(El servidor no genera PDF, WAV ni MP3. La interfaz produce el WAV en el navegador y el PDF con la impresión del navegador; MP3 se muestra como «pendiente».)

### `POST /api/import` (multipart, campo `file`: .musicxml / .xml / .mxl)
→ `{"composition": {…}, "warnings": ["Ignorado …"]}`; 422 si no es soportable.

### `POST /api/prosody/analyze`
`{"text": "Cantemos todos juntos\nhoy", "language": "es"}` →
`{"lines": [{"text": "…", "syllables": [{"text": "Can", "stressed": false, "word": "Cantemos", "syllabic": "begin"}], "count": 7}], "total_syllables": 12}`

### `POST /api/lyrics/fit`
`{"composition": {…}, "text": "…", "language": "es", "verse": 1}` → `{"composition": {…con letra…}, "prosody": ValidationOut, "messages": ["…"]}`
(El texto se silabifica y se asigna nota a nota; si el número de sílabas no coincide con el de notas se devuelve 422 con el recuento.)

### `POST /api/lyrics/suggest`   (requiere IA configurada en el servidor)
`{"composition": {…}, "prompt": "…", "language": "es", "rhyme": "consonante|asonante|libre", "stanza_lines": 4}` →
`{"text": "…", "composition": {…con letra…}, "prosody": ValidationOut, "attempts": 2}`; 503 `{"detail": "IA no configurada…"}` si no hay clave.

### Proyectos (SQLite local, con historial de versiones)
- `GET /api/projects` → `[{"id": 1, "name": "…", "updated_at": "2026-12-20T10:00:00", "level": "…", "language": "es", "versions": 3}]`
- `POST /api/projects` `{"name": "…", "state": {…opaco…}}` → `{"id": 1, "version": 1}`
- `GET /api/projects/{id}` → `{"id": 1, "name": "…", "state": {…}, "versions": [{"version": 1, "saved_at": "…", "label": "…"}]}`
- `PUT /api/projects/{id}` `{"name": "…"?, "state": {…}, "label": "…"?}` → `{"id": 1, "version": 2}` (cada PUT crea una versión)
- `GET /api/projects/{id}/versions/{n}` → `{"version": n, "saved_at": "…", "label": "…", "state": {…}}`
- `DELETE /api/projects/{id}` → `{"ok": true}`
`state` es opaco para el servidor: la interfaz guarda en él la petición de generación y la composición actual.

### Plantillas curriculares (editables)
- `GET /api/curriculum` → `{"levels": ["1.º de Grado Elemental", …, "Personalizado"], "terms": ["Primer trimestre", "Segundo trimestre", "Tercer trimestre", "Curso completo"],
   "templates": {"1.º de Grado Elemental|Primer trimestre": {"meter": "2/4", "key": "Do mayor", "tempo_bpm": 90, "bars": 8, "range_low": "Do4", "range_high": "Sol4",
   "rhythm_directive": "…", "melody_directive": "…", "objectives": "texto libre", "source": "sugerencia_editable | usuaria"}}}`
- `PUT /api/curriculum` `{"key": "nivel|trimestre", "template": {…}}` → `{"ok": true}`;  `DELETE /api/curriculum?key=…` restaura la sugerencia (o la borra).
Las plantillas son un punto de partida editable, no un currículo oficial; la interfaz debe rellenar el formulario con ellas, no imponerlas.

## Valores de formulario válidos
- `meter`: "2/4","3/4","4/4","2/2","3/8","6/8","9/8","12/8" o "n/d" con d ∈ 1,2,4,8,16.
- `key`: "Do mayor","Sol mayor","Re mayor","La mayor","Mi mayor","Si mayor","Fa mayor","Sib mayor","Mib mayor","Lab mayor",
  "La menor","Mi menor","Si menor","Re menor","Sol menor","Do menor","Fa# menor","Do# menor" (cualquier «Nota modo» que `KeySignature.from_name` entienda).
- `language`: "es" (soportado), "gl" y "es+gl" (la letra se acepta; el análisis prosódico del gallego está PENDIENTE: la API lo avisa en `messages`).
