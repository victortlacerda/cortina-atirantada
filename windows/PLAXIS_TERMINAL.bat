@echo off
rem Entrada pelo terminal (sem navegador).
cd /d "%~dp0.."
set PY=python
where python >nul 2>nul || set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
set PYTHONIOENCODING=utf-8
%PY% programa_plaxis.py --terminal
pause
