@echo off
setlocal
cd /d "%~dp0"
if exist "salidas\ULTIMO_REPORTE_v04.html" (
 start "" "salidas\ULTIMO_REPORTE_v04.html"
) else (
 echo Aun no existe informe v0.4. Ejecuta primero INICIAR_ESTUDIO_V04_WINDOWS.bat.
 pause
)
