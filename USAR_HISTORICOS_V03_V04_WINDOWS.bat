@echo off
setlocal
cd /d "%~dp0"
call "PREPARAR_DEPENDENCIAS_WINDOWS.bat"
if errorlevel 1 goto fail
.venv\Scripts\python.exe estudio_v04.py --usar-historicos-v03 --intervalo 5m
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo ERROR: No hay par compatible o fallaron dependencias.
echo Si faltan los archivos, copia los dos CSV originales a datos_historicos.
pause
exit /b 1
