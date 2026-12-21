# Cómo probar la exportación en Sibelius

Los archivos están en `docs/sibelius_tests/`. Cada caso existe en dos formatos: `.musicxml` (texto) y `.mxl` (comprimido). Pruébalos con **ambos**.
Abre cada uno con *Archivo → Abrir* (o arrastrándolo a Sibelius). Anota la versión de Sibelius que usas y dime qué ves.

## Qué debe verse en cada archivo

### 01 · Básico 4/4 con letra
- Título «Prueba 1 - 4/4 con letra» y compositor «CompoEdu».
- Do mayor, 4/4, indicación ♩ = 100. **4 compases completos**, la melodía Do-Re-Mi-Fa / Sol-Mi-Do / Re-Fa-Mi-Re / Do (redonda).
- Letra bajo las notas: «Can-ta-mos to-dos jun-tos / hoy can-ta-mos / ya», con los guiones de unión entre sílabas de la misma palabra (to-dos cruza la barra).
  Las sílabas están puestas a mano para probar el pintado; no son un análisis prosódico.

### 02 · Compás compuesto 6/8 (el caso que el prototipo rompía)
- Sol mayor, **6/8**, **cuatro compases completos**, sin compases «desbordados» ni rojos.
- Agrupación de corcheas de 3 en 3 y negras con puntillo; el último compás acaba con negra con puntillo + silencio de negra con puntillo.

### 03 · Esfuerzo: anacrusa, tresillos, ligadura, doble puntillo, dos voces, acorde
- Fa mayor, 4/4. Empieza con una **anacrusa** de una negra (Do5): el primer compás debe ser *incompleto* sin tratarse como error, y el siguiente es el compás 1.
- Compás 1: **tresillo de corcheas** con corchete «3», negra y blanca; segunda voz en el mismo pentagrama (blanca con puntillo + negra).
- Compás 2: negra con puntillo + corchea + blanca, **ligada por encima de la barra** al compás 3; la segunda voz es un **acorde** de Fa mayor (Fa-La-Do) en redonda.
- Compás 4: blanca con **doble puntillo** + corchea. Compás 5: redonda.

## Qué anotar si algo falla
1. Archivo y compás exactos.  2. Qué se ve frente a lo esperado (una captura de pantalla vale más que mil palabras).
3. Si hay un mensaje de aviso al abrir.  4. Versión de Sibelius y sistema operativo.
5. Si el problema ocurre con `.musicxml` y con `.mxl`, o solo con uno.

Dos cosas que **no** son fallos: Sibelius puede reagrupar las barras de corchea y reposicionar la letra a su gusto, porque el exportador no impone ni barras ni posiciones.
