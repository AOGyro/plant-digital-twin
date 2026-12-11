@echo off
REM ---------------------------------------------------------------
REM  Gerador de dados do gemeo digital (modo infinito, com vigia)
REM  Usa o Python portatil em portatil\python, se existir.
REM  Exemplos:
REM     gerar.bat                       ate Ctrl+C
REM     gerar.bat --trabalhadores 8
REM     gerar.bat --horas 2
REM ---------------------------------------------------------------
setlocal
title Gerador PMI - Ctrl+C para parar
cd /d "%~dp0"

set PY=%~dp0portatil\python\python.exe
if exist "%PY%" (
    REM -E e -s: ignora PYTHONPATH e pacotes do usuario desta maquina,
    REM para rodar exatamente com o que esta na pasta portatil
    set PYTHONHOME=
    set PYTHONPATH=
    "%PY%" -E -s gerador\pai.py %*
) else (
    echo Python portatil nao encontrado em portatil\python.
    echo Monte com:  python portatil\monta_portatil.py
    echo Tentando o Python do sistema...
    python gerador\pai.py %*
)
