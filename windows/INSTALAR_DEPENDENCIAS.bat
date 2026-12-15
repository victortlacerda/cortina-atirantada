@echo off
rem Instala as bibliotecas usadas pelos dois programas.
cd /d "%~dp0.."
set PY=python
where python >nul 2>nul || set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
set PYTHONIOENCODING=utf-8
%PY% -m pip install -r requirements.txt
pause
