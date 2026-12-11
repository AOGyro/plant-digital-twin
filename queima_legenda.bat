@echo off
REM Queima a legenda .srt num video, com ffmpeg (no maximo 2 min).
REM    queima_legenda.bat gravacao.mp4 narracao_saida\narracao_XXXX.srt video_final.mp4
REM    queima_legenda.bat gravacao.mp4 legenda.srt video_final.mp4 --inicio 2.5
setlocal
set "AQUI=%~dp0"
if exist "%AQUI%portatil\python\python.exe" (
    set PYTHONHOME=
    set PYTHONPATH=
    "%AQUI%portatil\python\python.exe" -E -s "%AQUI%queima_legenda.py" %*
) else if exist "%AQUI%.venv\Scripts\python.exe" (
    "%AQUI%.venv\Scripts\python.exe" "%AQUI%queima_legenda.py" %*
) else (
    python "%AQUI%queima_legenda.py" %*
)
