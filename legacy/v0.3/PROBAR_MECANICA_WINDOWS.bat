@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Primero ejecuta INICIAR_WINDOWS.bat para instalar las dependencias.
  pause
  exit /b 1
)
.venv\Scripts\python.exe tests\test_agente.py
pause
