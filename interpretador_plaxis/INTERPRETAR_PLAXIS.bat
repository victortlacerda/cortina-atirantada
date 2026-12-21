@echo off
rem Interpretador rapido do PLAXIS 2D: le uma analise ja calculada e gera os resultados para dimensionamento
rem (empuxos, momento, cortante/forca horizontal na estaca, tirantes e deslocamentos, com graficos).
rem Uso: de dois cliques (usa o projeto aberto no PLAXIS) ou arraste o arquivo .p2dx sobre este .bat.
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
set PYTHONIOENCODING=utf-8
title Interpretador PLAXIS 2D
%PY% interpretar_plaxis.py %*
echo.
pause
