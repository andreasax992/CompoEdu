# CompoEdu

Composición musical pedagógica asistida. Objetivo: un sistema musical **fiable y verificable**, no una maqueta.
**Para usarlo, lee [`LEEME_INSTALACION.md`](LEEME_INSTALACION.md)** (dos clics: `iniciar_windows.bat` o `iniciar_mac_linux.sh`).

## Estado (v0.6.1)

| Componente | Estado |
|---|---|
| Modelo musical (fracciones exactas, compases simples/compuestos/aditivos, anacrusa, ortografía correcta) | implementado |
| Restricciones y consignas en castellano de **ritmo** y de **melodía** (lo no entendido se devuelve, nunca se ignora) | implementado; cubre fórmulas limitadas |
| Validadores independientes (rítmico, melódico, prosódico, integridad de compases y ligaduras) | implementado |
| Generador determinista (sin IA): ritmo y melodía por búsqueda con retroceso, formas A / AB / ABA / estrofa-estribillo / pregunta-respuesta, semilla reproducible; verifica con los validadores y, si no cumple, lo dice | implementado |
| Prosodia en castellano (sílabas, hiatos, diptongos, tónicas, átonas, sinalefa) | implementado por reglas |
| Música a partir de letra (las tónicas caen en tiempos fuertes) y plantilla métrica para escribir letra | implementado |
| Encaje de una letra en una melodía existente, con comprobación sílabas = notas | implementado |
| Letra con IA (Anthropic, opcional, siempre revalidada) | implementado; **probado solo con un transporte simulado, no con la API real** |
| Exportación MusicXML 3.1, MXL y MIDI; importación MusicXML/MXL | implementado; MusicXML verificado con music21; **no verificado en Sibelius** |
| Servidor (FastAPI) y proyectos con historial de versiones (SQLite local) | implementado |
| Interfaz web (React + TypeScript + Tailwind + OpenSheetMusicDisplay): formulario, partitura, validación, reproductor con cursor y metrónomo, edición manual con deshacer/rehacer, letra, biblioteca, plantillas curriculares editables, exportación | implementado; probada en Chromium real |
| Plantillas curriculares | **sugerencias editables**, no un currículo oficial |
| PDF (la interfaz abre la impresión del navegador: «Guardar como PDF», solo la partitura) y WAV (sintetizador básico, generado en el navegador) | implementado, con esas limitaciones |
| Gallego (prosodia), MP3, SoundFonts, PDF/WAV de calidad profesional, varias voces, armonía/cifrado, regeneración selectiva de compases | **pendiente** |

## Estructura

```
iniciar_windows.bat · iniciar_mac_linux.sh   arranque de un clic (crean un entorno e instalan lo necesario)
backend/compoedu/model/        modelo musical (solo biblioteca estándar)
backend/compoedu/constraints/  restricciones e intérpretes de consignas
backend/compoedu/validation/   validadores
backend/compoedu/generator/    motor de generación
backend/compoedu/prosody/      prosodia del castellano
backend/compoedu/lyrics/       encaje de letra y proveedor de IA opcional
backend/compoedu/musicxml/ midi/ playback/   exportación y eventos de reproducción
backend/compoedu/api/          servidor FastAPI, almacenamiento y plantillas
backend/compoedu/web/dist/     interfaz ya compilada (la sirve el servidor)
backend/tests/                 pruebas (pytest)
frontend/                      código fuente de la interfaz (solo hace falta Node.js para modificarla)
frontend/e2e/e2e.py            prueba de extremo a extremo con navegador real
tools/mutation_check.py        comprobación de que las pruebas detectan fallos introducidos a propósito
docs/                          API.md, auditoría del prototipo, guía de prueba en Sibelius
legacy/                        prototipo v0.1, intacto
```

## Desarrollo

```bash
cd backend && pip install -r requirements.txt pytest music21 httpx && python -m pytest -q   # 410 pruebas
python tools/mutation_check.py                                                                # 50 fallos deliberados
cd frontend && npm install && npm run build      # compila a backend/compoedu/web/dist
python frontend/e2e/e2e.py                       # servidor real + Chromium (necesita playwright)
```

## Límites que debes conocer

- Los archivos MusicXML no se han abierto en Sibelius: sigue `docs/PRUEBA_SIBELIUS.md` y cuéntanos qué ves. No se genera `.sib`.
- El XML no se ha validado contra el esquema XSD oficial (el entorno de desarrollo no podía descargarlo).
- El intérprete de consignas solo entiende fórmulas concretas; el resto se te devuelve como «no entendido».
- Los lanzadores de Windows (`.bat`) no se han podido probar en Windows; el de macOS/Linux sí se probó desde una copia limpia.
- Los criterios de síncopa y contratiempo y el umbral de «predominio de movimiento conjunto» (2/3) son decisiones documentadas en `docs/AUDITORIA_PROTOTIPO_v0_1.md`; cámbialos si tu criterio pedagógico es otro.
