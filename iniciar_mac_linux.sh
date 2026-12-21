#!/usr/bin/env bash
# CompoEdu: instala lo necesario la primera vez y abre la aplicación en el navegador.
set -e
cd "$(dirname "$0")"

PY="$(command -v python3 || command -v python || true)"
if [ -z "$PY" ]; then
  echo "No encuentro Python. Instala Python 3.11 o superior desde https://www.python.org/downloads/ y vuelve a ejecutar este archivo."
  exit 1
fi
if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
  echo "Hace falta Python 3.11 o superior (tienes $("$PY" -V 2>&1))."
  exit 1
fi

if [ ! -f .venv/.instalado ]; then
  echo "Primera vez: preparando CompoEdu (necesita internet, tarda un minuto)…"
  rm -rf .venv
  "$PY" -m venv .venv
  .venv/bin/python -m pip install --quiet --upgrade pip
  .venv/bin/python -m pip install --quiet -r backend/requirements.txt
  touch .venv/.instalado
fi

cd backend
exec ../.venv/bin/python -m compoedu "$@"
