# Cómo poner en marcha CompoEdu

CompoEdu funciona **en tu ordenador** (no sube nada a internet) y se usa desde el navegador.

## Qué necesitas (una sola vez)
- **Python 3.11 o superior**: <https://www.python.org/downloads/>. En Windows, marca «Add python.exe to PATH» al instalar.
- Conexión a internet **solo la primera vez** (descarga unos paquetes pequeños).

## Arranque
- **Windows:** doble clic en `iniciar_windows.bat`.
- **macOS / Linux:** en una terminal, `./iniciar_mac_linux.sh` (si no te deja, `chmod +x iniciar_mac_linux.sh`).

La primera vez tarda uno o dos minutos. Después se abre el navegador en <http://127.0.0.1:8000>. Para cerrar CompoEdu, cierra la ventana negra (o pulsa Ctrl+C).

## Primer uso (2 minutos)
1. En **Nivel y curso** elige, por ejemplo, «1.º de Grado Elemental · Primer trimestre»: se rellenan los parámetros (puedes cambiar lo que quieras).
2. Pulsa **Generar**. Verás la partitura, **qué ha entendido** de tus consignas y la **validación independiente**.
3. **Reproducir** (con metrónomo y tempo ajustable), **Edición manual** (con deshacer/rehacer) y **Exportar ▸ MusicXML** para abrirlo en Sibelius.
4. **Guardar proyecto**: queda en este ordenador, con historial de versiones (pestaña Biblioteca).

Dónde se guardan tus datos: carpeta `.compoedu` dentro de tu carpeta de usuario (se puede cambiar con la variable `COMPOEDU_DATA`).

## Letra con IA (opcional)
Sin IA todo funciona igual: la letra la escribes tú siguiendo la plantilla de sílabas. Para activar las sugerencias, define la variable de entorno `ANTHROPIC_API_KEY` antes de arrancar. Toda letra propuesta se revalida (sílabas y acentos). Esta vía **no se ha probado todavía con la API real**.

## Si algo falla
- «No encuentro Python»: instálalo y vuelve a abrir el archivo.
- El navegador no se abre: entra a mano en <http://127.0.0.1:8000>.
- El puerto está ocupado: arranca con otro puerto, p. ej. `iniciar_mac_linux.sh --port 8010`.
- Para empezar de cero la instalación, borra la carpeta `.venv`.
