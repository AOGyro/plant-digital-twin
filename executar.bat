@echo off
REM Roda o gemeo digital. Aceita os mesmos argumentos do app.py, por exemplo:
REM    executar.bat --qualidade baixa
REM    executar.bat --largura 1920 --altura 1080
setlocal
cd /d "%~dp0"
if exist portatil\python\python.exe (
    set PYTHONHOME=
    set PYTHONPATH=
    portatil\python\python.exe -E -s app.py %*
) else if exist .venv\Scripts\python.exe (
    call .venv\Scripts\python app.py %*
) else (
    echo Ambiente virtual nao encontrado: rode instalar.bat antes.
    pause
    exit /b 1
)
