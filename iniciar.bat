@echo off
REM ---------------------------------------------------------------
REM  Inicia o gerador de dados SEM JANELA e independente de qualquer
REM  sessao: fechar terminais ou fazer logoff de programas nao o derruba.
REM  Para acompanhar:  situacao.bat      Para parar:  parar.bat
REM  (gerar.bat continua existindo para rodar numa janela, vendo tudo)
REM ---------------------------------------------------------------
setlocal
cd /d "%~dp0"
set PYW=%~dp0portatil\python\pythonw.exe
if not exist "%PYW%" (
    echo Python portatil nao encontrado em portatil\python.
    echo Monte com:  python portatil\monta_portatil.py
    pause
    exit /b 1
)
REM O processo e criado pelo servico WMI do Windows, nao por este console:
REM por isso sobrevive ao fechamento desta janela.
powershell -NoProfile -Command "$d='%~dp0'.TrimEnd('\'); $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = ('\"' + $d + '\portatil\python\pythonw.exe\" -E -s \"' + $d + '\gerador\pai.py\"'); CurrentDirectory = $d }; if ($r.ReturnValue -eq 0) { 'Gerador iniciado (PID ' + $r.ProcessId + '). Acompanhe com situacao.bat.' } else { 'Falhou ao iniciar: codigo ' + $r.ReturnValue }"
timeout /t 8 >nul
call "%~dp0situacao.bat"
