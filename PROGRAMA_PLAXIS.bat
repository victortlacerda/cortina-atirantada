@echo off
rem Abre o programa da cortina atirantada no PLAXIS 2D (interface no navegador).
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
set PYTHONIOENCODING=utf-8
title Cortina atirantada - PLAXIS 2D (deixe esta janela aberta)
%PY% programa_plaxis.py %*
if errorlevel 1 pause
