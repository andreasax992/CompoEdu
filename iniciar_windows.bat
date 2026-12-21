@echo off
chcp 65001 >nul
rem CompoEdu: instala lo necesario la primera vez y abre la aplicacion en el navegador.
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY ( where python >nul 2>nul && set "PY=python" )
if not defined PY (
  echo No encuentro Python. Instalalo desde https://www.python.org/downloads/ ^(marca "Add python.exe to PATH"^) y vuelve a abrir este archivo.
  pause
  exit /b 1
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 (
  echo Hace falta Python 3.11 o superior.
  pause
  exit /b 1
)

if not exist ".venv\.instalado" (
  echo Primera vez: preparando CompoEdu ^(necesita internet, tarda un minuto^)...
  if exist ".venv" rmdir /s /q ".venv"
  %PY% -m venv .venv || goto :error
  ".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip || goto :error
  ".venv\Scripts\python.exe" -m pip install --quiet -r backend\requirements.txt || goto :error
  echo.> ".venv\.instalado"
)

cd backend
"..\.venv\Scripts\python.exe" -m compoedu %*
if errorlevel 1 goto :error
exit /b 0

:error
echo.
echo Algo ha fallado. Copia el mensaje de arriba y envialo para poder ayudarte.
pause
exit /b 1
