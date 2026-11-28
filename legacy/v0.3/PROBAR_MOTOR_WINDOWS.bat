@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Primero ejecuta INICIAR_MONITOR_WINDOWS.bat para instalar el entorno.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe tests\test_agente.py
echo.
 echo Las pruebas utilizan datos sinteticos: NO demuestran rentabilidad real.
pause
