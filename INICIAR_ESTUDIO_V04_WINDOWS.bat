@echo off
setlocal
cd /d "%~dp0"
call "PREPARAR_DEPENDENCIAS_WINDOWS.bat"
if errorlevel 1 goto fail
.venv\Scripts\python.exe estudio_v04.py --intervalo 5m
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo.
echo ERROR: el estudio no finalizo. Revisa los mensajes de arriba.
echo No se inventaron datos ni se enviaron ordenes.
pause
exit /b 1
