@echo off
setlocal
cd /d "%~dp0"
if not exist .venv (echo Ejecuta primero INICIAR_ESTUDIO_HISTORICO_WINDOWS.bat para instalar Python y dependencias.& pause & exit /b 1)
echo PRUEBA DEL MOTOR CON DATOS FICTICIOS - NO RESULTADOS DEL MERCADO.
.venv\Scripts\python.exe estudio_adelanto.py --prueba-sintetica --intervalo 5m
pause
