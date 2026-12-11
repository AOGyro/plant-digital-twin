@echo off
REM ---------------------------------------------------------------------
REM  Refaz o instalador de arquivo unico do Gemeo digital PMI.
REM  Resultado em ..\dist\ (instalador .exe, LEIA-ME e zip do codigo-fonte).
REM
REM  Precisa de um Python 3.11 de 64 bits na maquina (o mesmo da versao do
REM  Python portatil em ..\portatil\python). Cria, uma vez, um ambiente
REM  virtual proprio com PyInstaller e Pillow fora do OneDrive, em
REM  %LOCALAPPDATA%\PMI_build\venv, e monta em %LOCALAPPDATA%\PMI_build\trabalho.
REM
REM  Uso:  monta_instalador.bat              (versao 1.0)
REM        monta_instalador.bat --versao 1.1
REM  Variavel opcional PY311 = caminho do python.exe 3.11 a usar.
REM ---------------------------------------------------------------------
setlocal
cd /d "%~dp0"
set "BASE=%LOCALAPPDATA%\PMI_build"
set "VENV=%BASE%\venv"

if not exist "%VENV%\Scripts\python.exe" (
    if "%PY311%"=="" (
        where py >nul 2>nul && (set "PY311=py -3.11") || (set "PY311=python")
    )
    echo Criando o ambiente de montagem em %VENV% ...
    %PY311% -m venv "%VENV%" || (echo Nao consegui criar o venv: instale o Python 3.11. & pause & exit /b 1)
    "%VENV%\Scripts\python.exe" -m pip install --disable-pip-version-check pyinstaller pillow || (echo Falhou o pip. & pause & exit /b 1)
)

"%VENV%\Scripts\python.exe" monta_instalador.py --trabalho "%BASE%\trabalho" %*
if errorlevel 1 (echo FALHOU. & pause & exit /b 1)
echo.
echo Pronto. Veja a pasta ..\dist
pause
