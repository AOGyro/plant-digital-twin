@echo off
REM Pede ao gerador para parar com calma: o pai encerra os filhos, faz a
REM ultima mudanca para o destino e sai. Nada e perdido alem do ensaio que
REM cada filho estava no meio.
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set PY=%~dp0portatil\python\python.exe
if not exist "%PY%" set PY=python
set PYTHONHOME=
set PYTHONPATH=
"%PY%" -E -s -c "import sys,os; sys.path.insert(0,'gerador'); import comum; c=comum.carrega_config(); p=os.path.join(c['buffer'],'estado'); os.makedirs(p,exist_ok=True); open(os.path.join(p,'PARAR'),'w').write('pedido de parada'); print('Pedido de parada enviado. O pai encerra em ate um minuto.')"
pause
