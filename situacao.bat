@echo off
REM Mostra se o gerador esta rodando e as ultimas linhas do log do pai.
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set PY=%~dp0portatil\python\python.exe
if not exist "%PY%" set PY=python
set PYTHONHOME=
set PYTHONPATH=
"%PY%" -E -s gerador\situacao.py
pause
