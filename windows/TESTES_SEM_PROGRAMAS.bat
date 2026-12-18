@echo off
rem Testa o fluxo completo dos dois programas com PLAXIS e Slide falsos (numeros inventados).
cd /d "%~dp0.."
set PY=python
where python >nul 2>nul || set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
set PYTHONIOENCODING=utf-8
%PY% testes\teste_plaxis_falso.py
%PY% testes\teste_slide_falso.py
%PY% testes\teste_barra_falso.py
%PY% testes\teste_memoria_alternativas.py
%PY% testes\teste_solucao_propria.py
pause
