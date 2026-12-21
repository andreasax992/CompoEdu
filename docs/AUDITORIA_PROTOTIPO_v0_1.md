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
| 1 | Modelo musical interno (`backend/compoedu/model`) | **hecho y probado** |
| 2 | Sistema de restricciones (esquema declarativo; origen: consigna o plantilla) | **rítmicas y melódicas hecho**; armónicas pendientes |
| 3 | Validadores rítmico, melódico, armónico | **rítmico y melódico hecho**; armónico pendiente |
| 4 | Exportación MusicXML + comprobación de ida y vuelta (la parte de Sibelius la debe probar la usuaria) | **exportación e importación hechas**; **falta la prueba en Sibelius** (ver `docs/PRUEBA_SIBELIUS.md`) |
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

## 8. Etapa 2-3 (rítmica): decisiones y límites

- **Obligatorias siempre.** Toda restricción rítmica es obligatoria; no hay «preferencias» todavía.
- **Aplicación a notas y silencios.** «Exclusivamente negras, blancas y corcheas» y «no utilizar semicorcheas» se aplican a notas *y* silencios, salvo que la
  consigna diga «silencios de…». El intérprete lo declara en `assumptions` para que la usuaria pueda corregirlo.
- **Síncopa, contratiempo y anacrusa** tienen definición operativa en `validation/rhythm.py`; en teoría musical admiten matices y son ajustables.
  Los grupos de valoración especial no se evalúan como síncopa.
- **El intérprete de consignas es deliberadamente pequeño.** Lo que no entiende (p. ej. «que suene alegre») o es ambiguo («utilizar negras y blancas») se devuelve en
  `unrecognized`; nunca se descarta. La interpretación de consignas libres corresponderá al motor generativo, cuya salida estructurada pasará por estos mismos validadores.
- **Las pruebas se verificaron con mutaciones**: se introdujeron 7 fallos deliberados en el validador; las pruebas iniciales dejaron pasar 2 (un hueco real sobre la
  anacrusa, ya cubierto, y una condición redundante que se eliminó).

## 9. Etapa melódica: decisiones y límites

- **Intervalos sobre la escritura, no sobre semitonos.** Do–Mib es 3.ª menor y Do–Re# es 2.ª aumentada aunque suenen igual; «2.ª y 3.ª mayores y menores» solo
  se puede comprobar así. Nombres: `2M 2m 3M 3m 4J 4A 5d 5J 6M 6m 7M 7m 8J 9M…`.
- **Movimiento conjunto** = repetición de nota o grado conjunto (hasta 2.ª); **salto** = 3.ª o más. Es una definición operativa, ajustable.
- **«Predominio de movimiento conjunto» = al menos 2/3** de los intervalos. Es un umbral que he elegido yo y que el intérprete declara como supuesto.
- **Si se citan intervalos permitidos, los no citados quedan prohibidos**, incluida la repetición de nota (1J); el intérprete lo avisa.
- **Línea melódica**: notas ligadas = un sonido; los silencios no la interrumpen; de un acorde se toma la nota más aguda.
- **Los grados se miden contra la armadura de cada compás**, de modo que un cambio de tonalidad se respeta (y la escritura importa: Re# no es Mib en Sib mayor).
- **Límites:** la sensible alterada de la menor armónica/melódica se contará como cromática hasta que exista el modelo de escalas menores; no hay todavía comprobación
  de tesitura por instrumento ni de frases/cadencias.

### Dos fallos propios encontrados por las pruebas
1. «Terminar en fa#» se leía como Fa natural: sin frontera de palabra tras «#», la expresión regular retrocedía y descartaba la alteración **sin avisar**. Corregido.
2. «En la dominante» se leía como la nota La (el «la» era el artículo). Corregido eligiendo la mención más temprana y excluyendo el artículo.

### Sobre la comprobación por mutaciones
`tools/mutation_check.py` introduce 25 fallos deliberados; las pruebas detectan 25/25. La primera versión del ejecutor daba resultados falsos porque Python reutilizaba
`.pyc` obsoletos cuando un mutante tenía el mismo tamaño que el original: se corrigió (sin bytecode) y los resultados se repitieron. Esto invalida solo las
mutaciones ejecutadas con aquella versión; las anteriores a esta etapa se han vuelto a ejecutar con el ejecutor corregido.

## 10. Exportación MusicXML: decisiones y límites

- **Formato:** MusicXML 3.1 *partwise* (+ MXL). Se eligió la 3.1 por ser la más ampliamente aceptada; si tu versión de Sibelius prefiere otra, es un cambio local.
- **Se niega a exportar** una composición con la integridad rota (compases desbordados, ligaduras sin destino…). Lo comprobamos de verdad: al preparar los archivos de
  prueba me equivoqué sumando un compás (5/4 en un 4/4) y el exportador lo rechazó; el prototipo lo habría escrito igualmente.
- **`divisions` exactas:** mínimo común múltiplo necesario (1 en negras, 2 en corcheas, 3 con tresillos, 12 al mezclar tresillos y semicorcheas). Sin redondeos.
- **No escribe** `<accidental>` (se deriva de `<alter>` y la armadura) ni `<beam>` (cada programa agrupa a su manera). Sí escribe voces con `<backup>`, acordes,
  ligaduras (`<tie>` y `<tied>`), grupos especiales con corchete, letra con silabeo, compás implícito para la anacrusa, metrónomo y tempo.
- **Rechaza explícitamente (no lo omite):** cifrado armónico e instrumentos transpositores (pendientes); en el importador, varios pentagramas, notas de adorno,
  microtonos, `<forward>`, modos desconocidos.
- **El importador es seguro** (`defusedxml`): una entidad XML recursiva se rechaza.

### Cómo se ha verificado, y qué NO se ha verificado
- **Verificado:** integridad, ida y vuelta del modelo, y lectura con **music21** (analizador independiente) de alturas, duraciones exactas (`quarterLength` como fracción),
  compases, ligaduras, letra, armadura, compás, tempo, voces y acordes; 40 mutaciones deliberadas, todas detectadas.
- **Revisado a mano, no validado:** el orden de los elementos frente al esquema MusicXML. **No se ha validado contra el XSD oficial** (el entorno no tiene acceso a
  esa descarga). Un validador XSD es una mejora pendiente.
- **No verificado:** que **Sibelius** abra los archivos como se espera. Hay una guía y tres archivos de prueba en `docs/`.
- Un hueco que las mutaciones destaparon: ninguna prueba comparaba el programa MIDI del instrumento (error de base 0/1 que cambiaría el instrumento al sonar). Cubierto.
