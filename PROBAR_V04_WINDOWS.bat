@echo off
setlocal
cd /d "%~dp0"
call "PREPARAR_DEPENDENCIAS_WINDOWS.bat"
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
if errorlevel 1 goto failed
.venv\Scripts\python.exe estudio_v04.py --prueba-sintetica --sin-navegador
if errorlevel 1 goto failed
pause
exit /b 0
:failed
echo ATENCION: fallaron pruebas. No operar.
pause
exit /b 1
