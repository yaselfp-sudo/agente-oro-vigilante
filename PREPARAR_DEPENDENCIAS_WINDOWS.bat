@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if %ERRORLEVEL%==0 (set "PY=py -3") else (set "PY=python")
%PY% --version >nul 2>&1
if errorlevel 1 (
 echo ERROR: Instala Python 3.10 o superior, con Add Python to PATH.
 exit /b 1
)
if not exist .venv (
 echo Creando entorno Python aislado...
 %PY% -m venv .venv
 if errorlevel 1 exit /b 1
)
echo Instalando o verificando dependencias...
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
exit /b 0
