@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if %ERRORLEVEL%==0 (set "PY=py -3") else (set "PY=python")
%PY% --version >nul 2>&1
if errorlevel 1 (
  echo ERROR: Instala Python 3.10 o posterior desde python.org y activa 'Add Python to PATH'.
  pause
  exit /b 1
)
if not exist .venv (
  echo Creando entorno local...
  %PY% -m venv .venv
  if errorlevel 1 goto fail
)
echo Instalando/verificando dependencias...
.venv\Scripts\python.exe -m pip install -q -r requirements.txt
if errorlevel 1 goto fail
echo.
echo === AGENTE ORO LAB: ANALISIS HISTORICO, SIN OPERACIONES REALES ===
.venv\Scripts\python.exe agente_oro.py
if errorlevel 1 (
  echo.
  echo No se pudo completar el analisis. Consulta el error anterior y LEEME.txt.
)
echo.
echo Resultados, si los hay, en la carpeta 'salidas'.
pause
exit /b 0
:fail
echo Error instalando Python o las dependencias. Revisa LEEME.txt
pause
exit /b 1
