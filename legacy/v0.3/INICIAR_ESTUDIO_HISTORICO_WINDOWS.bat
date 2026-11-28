@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if %ERRORLEVEL%==0 (set "PY=py -3") else (set "PY=python")
%PY% --version >nul 2>&1
if errorlevel 1 (
  echo ERROR: Instala Python 3.10 o superior en Windows y marca Add Python to PATH.
  pause
  exit /b 1
)
if not exist .venv (
  echo Creando entorno Python del proyecto...
  %PY% -m venv .venv
  if errorlevel 1 goto fail
)
echo Preparando bibliotecas...
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
echo.
echo ESTUDIO HISTORICO REAL - intentando descargar GC=F y DXY...
.venv\Scripts\python.exe estudio_adelanto.py --intervalo 5m
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo.
echo El estudio no pudo completarse. No se fabricaran resultados.
echo Prueba mas tarde o usa CSV con fechas UTC reales.
pause
exit /b 1
