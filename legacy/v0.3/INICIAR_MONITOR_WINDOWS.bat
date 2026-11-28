@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if %ERRORLEVEL%==0 (set "PY=py -3") else (set "PY=python")
%PY% --version >nul 2>&1
if errorlevel 1 (
  echo ERROR: Instala Python 3.10 o posterior desde python.org y activa Add python.exe to PATH.
  pause
  exit /b 1
)
if not exist .venv (
  echo Creando entorno local...
  %PY% -m venv .venv
  if errorlevel 1 goto fail
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
.venv\Scripts\python.exe monitor_oro.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Error al preparar el entorno.
pause
exit /b 1
