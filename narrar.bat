@echo off
REM Modo narracao do gemeo digital (teleprompter + roteiro automatico).
REM    narrar.bat                      teleprompter na janela do simulador
REM    narrar.bat --ocultar-texto      janela limpa; o texto vai para o navegador
REM    narrar.bat --qualidade alta --largura 1920 --altura 1080
REM Teclas: seta direita avanca (e inicia), seta esquerda volta, espaco pausa,
REM         T mostra/oculta o texto, Shift+Esc sai.
setlocal
cd /d "%~dp0"
if exist portatil\python\python.exe (
    set PYTHONHOME=
    set PYTHONPATH=
    portatil\python\python.exe -E -s narracao.py %*
) else if exist .venv\Scripts\python.exe (
    call .venv\Scripts\python narracao.py %*
) else (
    echo Ambiente virtual nao encontrado: rode instalar.bat antes.
    pause
    exit /b 1
)
