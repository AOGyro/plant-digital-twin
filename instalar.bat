@echo off
REM ---------------------------------------------------------------
REM  Gemeo digital da interface planta-maquina
REM  Instalador para a maquina da apresentacao (Windows + Python 3.10+)
REM ---------------------------------------------------------------
setlocal
cd /d "%~dp0"

echo.
echo === 1/4  Procurando o Python ===
set PY=
where py >nul 2>nul && set PY=py -3
if "%PY%"=="" (where python >nul 2>nul && set PY=python)
if "%PY%"=="" (
    echo Python nao encontrado. Instale o Python 3.10 ou superior de
    echo https://www.python.org/downloads/windows/ marcando "Add python.exe to PATH".
    pause
    exit /b 1
)
%PY% --version

echo.
echo === 2/4  Criando o ambiente virtual em .venv ===
if not exist .venv (
    %PY% -m venv .venv || (echo Falhou ao criar o ambiente virtual. & pause & exit /b 1)
)

echo.
echo === 3/4  Instalando as dependencias ===
call .venv\Scripts\python -m pip install --upgrade pip
call .venv\Scripts\python -m pip install -r requisitos.txt || (
    echo Falhou a instalacao das dependencias. & pause & exit /b 1)

echo.
echo === 4/4  Conferindo a maquina ===
call .venv\Scripts\python verifica_maquina.py

echo.
echo Pronto. Para rodar:   executar.bat
echo.
pause
