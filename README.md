# CompoEdu

Composición musical pedagógica asistida por IA. Objetivo: un sistema musical **fiable y verificable**, no una maqueta.

## Estado (v0.2.0)

| Componente | Estado |
|---|---|
| Modelo musical interno (`backend/compoedu/model`) | implementado, 69 pruebas |
| Verificación de integridad de compases y ligaduras | implementado |
| Serialización JSON sin pérdida (fracciones `"n/d"`) | implementado |
| Sistema de restricciones, validadores, generador, prosodia | **pendiente** |
| Exportación MusicXML / MIDI / PDF / audio | **pendiente** |
| API FastAPI, frontend React, edición, reproducción, IA | **pendiente** |

Nada de lo marcado como pendiente existe todavía. El prototipo `legacy/compoedu_v0_1.html` es solo una demostración; ver
[`docs/AUDITORIA_PROTOTIPO_v0_1.md`](docs/AUDITORIA_PROTOTIPO_v0_1.md).

## Estructura

```
backend/compoedu/model/   modelo musical (solo biblioteca estándar de Python)
backend/tests/            pruebas (pytest)
legacy/                   prototipo v0.1, intacto
tools/                    script que reproduce los hallazgos de la auditoría
docs/                     auditoría y plan de migración
```

## Probar

```bash
cd backend
pip install -e ".[dev]"
python -m pytest -q

# reproducir la auditoría del prototipo (requiere Node)
cd .. && node tools/audit_prototype_v0_1.js legacy/compoedu_v0_1.html
```

## Ejemplo

```python
from fractions import Fraction as F
from compoedu.model import *

ts = TimeSignature(6, 8)                      # capacidad exacta: 3/4 de redonda
corchea = Duration.from_name("corchea")
compas = Measure(1, {1: [Note(corchea, Pitch.parse("Sib4"))] * 6},
                 time_signature=ts, key_signature=KeySignature.from_name("Sib mayor"))
obra = Composition("Prueba", Tempo(Duration.from_name("negra", dots=1), 60),
                   [Part("P1", "Melodía", Instrument("Voz", 52), [compas])])
assert check_integrity(obra) == []
```
