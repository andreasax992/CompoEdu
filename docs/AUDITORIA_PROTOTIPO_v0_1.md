# Auditoría de `compoedu_v0_1.html`

Fecha: 2026-12-19. Archivo: 24 420 bytes, 185 líneas, un único HTML con CSS y JavaScript embebidos.

**Convención.** **[E]** = verificado ejecutando el código del prototipo (`tools/audit_prototype_v0_1.js`, reproducible).
**[L]** = detectado leyendo el código, sin ejecutarlo en un navegador.

## 1. Qué es realmente

Una interfaz de formulario con cuatro pestañas (composición, biblioteca, configuración curricular, ajustes) y un generador **de demostración**:
una melodía de negras que recorre los grados de una escala. No es composición asistida ni validada. El propio prototipo se declara demostrativo y no
finge lo contrario, lo cual es honesto y se conserva en el diseño.

### Qué lee el generador (de 16 campos del formulario) [E]

| Campo | Generador | Validador |
|---|---|---|
| compás, tonalidad, nº de compases, dirección, letra | sí | no |
| tempo, nivel, consigna, figuraciones | no | sí (solo avisos) |
| **temporalización, idioma, voces, ámbito, estructura, intervalos, otras restricciones, modalidad** | **no** | **no** |

Es decir: ámbito, intervalos, estructura, texturas, idioma y las tres modalidades de composición **se aceptan en el formulario y se ignoran**.

## 2. Errores verificados [E]

1. **Compases compuestos corruptos.** En 6/8, 9/8 y 12/8 cada compás contiene 6, 9 y 12 negras: 6 negras suman 3/2 de redonda y la capacidad es 3/4
   (el doble). Previsiblemente Sibelius lo mostrará como compases desbordados; **no probado en Sibelius**.
2. **El ámbito se ignora.** Pedido Do4–Sol4 (MIDI 60–67): se generan notas 62–71 en Do mayor y 72–81 en Sib mayor (casi una octava fuera).
3. **Ortografía incorrecta.** Todas las alteraciones se escriben con sostenidos: en Sib mayor (armadura de 2 bemoles) el Mib sale como `D#`.
4. **Tonalidad «Personalizada» y compás «Personalizado»** se convierten en silencio en Do mayor y 4/4, sin avisar.
5. **La melodía no resuelve.** En Do mayor, 8 compases, la última nota es Si (71), no la tónica.
6. **«Solo ascendente» repite la misma altura** 4–5 veces seguidas (60,60,60,60,60,62,62…); no es una melodía.
7. **Límite silencioso de 32 compases** aunque el campo admite 128 (pedidos 64, generados 32).
8. **Las tres modalidades producen exactamente la misma salida.**
9. **Letra:** se parte por espacios; no hay silabificación, no se asigna a notas y el MusicXML no incluye `<lyric>`.
10. **Validación tautológica:** `notes.length !== bars*beats` es falso por construcción. Solo avisa si el campo de figuraciones no está vacío.
11. MusicXML **bien formado** (lo parsea un parser XML), lo cual **no** equivale a que sea MusicXML válido ni abra bien en Sibelius.

## 3. Defectos detectados por lectura [L]

- Partitura dibujada: la altura es lineal en semitonos (4 px/semitono), no diatónica; Mi–Fa y Si–Do se ven como un tono entero. Sin clave. Máx. 24 notas.
- Las etiquetas `name` (`C D E…`) son el **grado** de la escala, no el nombre de la nota: erróneas en toda tonalidad distinta de Do mayor. La etiqueta en solfeo
  devuelve «Do» para cualquier altura con alteración.
- Audio: asume que toda nota es una negra (`i*60/tempo`); sin parar ni pausar; pulsar dos veces superpone reproducciones.
- MusicXML: `divisions=1` (no puede expresar corcheas ni tresillos), sin `<voice>`, sin ligaduras, sin DOCTYPE, versión 4.0 declarada (compatibilidad con la
  versión de Sibelius de la usuaria **sin comprobar**).
- «Nueva» asigna `''` a los `<select>`, que pueden quedar sin opción seleccionada.
- Las plantillas curriculares se guardan en `localStorage` pero **nada las lee**: no afectan a la composición.
- Proyectos sin identificador: cada «Guardar» duplica. Variable `saved` y clase `.card` sin uso.

## 4. Qué se conserva y qué se descarta

**Se conserva (se portará a React):** el diseño visual y sus variables CSS; la lista de niveles y trimestres; la distribución en paneles
(modalidad, parámetros, letra y consigna, vista previa, validación, exportación); los textos de estado que avisan de lo que *no* está certificado; el patrón de
descarga de archivos.

**Se descarta (se reescribe):** `scaleFor`, `makeComposition`, `renderScore`, `validate`, `musicXML`, la persistencia en `localStorage` y el planificador de audio.
Ninguna de esas funciones es reutilizable: parten de una representación (`midi`, `dur:1`) que no puede expresar lo que pide la especificación.

El archivo original queda intacto en `legacy/compoedu_v0_1.html`.

## 5. Migración ordenada

| # | Etapa | Estado |
|---|---|---|
| 0 | Repositorio, auditoría, prototipo archivado | **hecho** |
| 1 | Modelo musical interno (`backend/compoedu/model`) | **hecho y probado (69 pruebas)** |
| 2 | Sistema de restricciones (esquema declarativo; origen: consigna o plantilla) | pendiente |
| 3 | Validadores rítmico, melódico, armónico | pendiente |
| 4 | Exportación MusicXML + comprobación de ida y vuelta (la parte de Sibelius la debe probar la usuaria) | pendiente |
| 5 | Generador determinista de línea base (restricciones → solución) antes de integrar IA | pendiente |
| 6 | Motor vocal y prosodia (silabificación castellano/gallego por reglas, no por IA) | pendiente |
| 7 | API FastAPI | pendiente |
| 8 | Frontend React + TypeScript + Tailwind (portando el diseño del prototipo; OpenSheetMusicDisplay) | pendiente |
| 9 | Integración de IA como motor generativo, siempre detrás de los validadores | pendiente |
| 10 | Edición, historial, reproducción | pendiente |

El orden pone la exportación y los validadores **antes** que el frontend: sin un modelo y unos validadores fiables, una interfaz bonita solo oculta el problema que
tenía el prototipo.

## 6. Decisiones de diseño del modelo (etapa 1)

- **Unidad: la redonda = 1**, siempre `fractions.Fraction`. `divisions` de MusicXML se calculará al exportar (mínimo común múltiplo), no formará parte del modelo.
- **Figura escrita ≠ valor sonoro.** `Duration(base, puntillos, grupo)` separa ambas; `Duration.value` es exacto. Un tresillo es `Tuplet(3, 2)`, no un decimal.
- **Altura con ortografía** (`Pitch(step, alter, octave)`): Mib4 ≠ Re#4 aunque suenen igual; una ligadura entre ambas se rechaza (MusicXML lo exige).
- **Compás compuesto** (6/8, 9/8, 12/8) tiene pulso de negra con puntillo; 3/8 se trata como simple de 3 pulsos (decisión documentada, ajustable con `groups=(3,)`).
- **Inmutabilidad de los eventos**: editar es sustituir, lo que simplifica deshacer/rehacer.
- **Integridad ≠ validación pedagógica.** `check_integrity` solo garantiza que la partitura es coherente (compases completos, ligaduras, numeración).

## 7. Límites conocidos del modelo actual

- Los grupos de valoración especial se comprueban por el valor exacto de cada figura; **no se verifica que un grupo esté completo** (p. ej. tres notas de tresillo seguidas).
  Se resolverá con el validador rítmico.
- Solo hay escalas diatónicas por modo; **menor armónica y melódica** (sensible alterada) quedan para el motor melódico/armónico.
- Alteraciones limitadas a doble sostenido/doble bemol; sin cuartos de tono.
- No hay todavía importación ni exportación MusicXML, ni verificación en Sibelius.
