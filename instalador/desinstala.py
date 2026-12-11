"""
Desinstalador do Gêmeo digital PMI.

Vai junto da instalação e roda com o Python portátil dela:

    portatil\\python\\pythonw.exe -E -s desinstala.py [--silencioso]

Passos: pede ao gerador para parar (e espera), fecha o que ainda estiver
rodando desta pasta, guarda na pasta de dados o que tiver sobrado no buffer,
apaga os atalhos e a entrada em "Aplicativos instalados" e, por fim, apaga a
pasta do programa (por um processo separado, porque este Python mora nela).
A pasta de dados do gerador NÃO é apagada.
"""
import base64
import ctypes
import json
import os
import shutil
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
MARCA = os.path.join(AQUI, ".pmi_gemeo_instalado.json")
CHAVE_REG = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\PMI_GemeoDigital"
TITULO = "Desinstalar o Gêmeo digital PMI"
SEM_JANELA = 0x08000000
SILENCIOSO = "--silencioso" in sys.argv or "/S" in sys.argv


def caixa(texto, tipo=0x40):
    if SILENCIOSO:
        return 6
    return ctypes.windll.user32.MessageBoxW(None, texto, TITULO, tipo)


def powershell(script):
    cod = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive",
                           "-EncodedCommand", cod], capture_output=True,
                          text=True, creationflags=SEM_JANELA, timeout=120).stdout


def le_json(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def para_gerador(buffer):
    est = os.path.join(buffer, "estado")
    pai = os.path.join(est, "pai.json")
    d = le_json(pai)
    if not d or d.get("parado") or time.time() - os.path.getmtime(pai) > 90:
        return
    with open(os.path.join(est, "PARAR"), "w") as f:
        f.write("pedido de parada (desinstalação)")
    for _ in range(120):                 # o pai confere a cada 5 s
        time.sleep(1.0)
        d = le_json(pai) or {}
        if d.get("parado"):
            return


def fecha_processos():
    eu = os.getpid()
    ps = ("$p = '%s'; Get-CimInstance Win32_Process | Where-Object { "
          "$_.ExecutablePath -and $_.ExecutablePath.StartsWith($p + '\\', "
          "[StringComparison]::OrdinalIgnoreCase) -and $_.ProcessId -ne %d } | "
          "ForEach-Object { Stop-Process -Id $_.ProcessId -Force "
          "-ErrorAction SilentlyContinue }" % (AQUI.replace("'", "''"), eu))
    powershell(ps)


def guarda_buffer(buffer, dados):
    """Ensaios que não chegaram ao destino vão para a pasta de dados."""
    if not os.path.isdir(buffer) or not dados:
        return None
    sobras = [n for n in os.listdir(buffer) if n != "estado"]
    if not sobras:
        return None
    alvo = os.path.join(dados, "_pendentes_" + time.strftime("%Y%m%d_%H%M%S"))
    os.makedirs(alvo, exist_ok=True)
    for n in sobras:
        try:
            shutil.move(os.path.join(buffer, n), os.path.join(alvo, n))
        except OSError:
            pass
    return alvo


def main():
    marca = le_json(MARCA) or {}
    dados = marca.get("dados")
    if caixa("Remover o Gêmeo digital PMI de\n%s ?\n\nOs dados do gerador em\n%s\n"
             "NÃO serão apagados." % (AQUI, dados or "(pasta de dados)"),
             0x24) != 6:                 # Sim/Não, pergunta
        return 1

    buffer = os.path.join(AQUI, "buffer")
    para_gerador(buffer)
    fecha_processos()
    time.sleep(1.0)
    guardado = guarda_buffer(buffer, dados)

    for lnk in marca.get("atalhos", []):
        try:
            if lnk.lower().endswith(".lnk") and os.path.isfile(lnk):
                os.remove(lnk)
            elif os.path.isdir(lnk) and not os.listdir(lnk):
                os.rmdir(lnk)
        except OSError:
            pass
    try:
        import winreg
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, CHAVE_REG)
    except OSError:
        pass
    # preferência de placa de vídeo gravada por adapta_maquina.py (notebooks
    # com duas placas): só os valores dos executáveis desta instalação
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\DirectX\UserGpuPreferences", 0,
                            winreg.KEY_SET_VALUE) as k:
            for exe in ("python.exe", "pythonw.exe"):
                try:
                    winreg.DeleteValue(k, os.path.join(AQUI, "portatil", "python", exe))
                except OSError:
                    pass
    except OSError:
        pass

    # este Python roda de dentro da pasta: quem apaga é um cmd separado, depois
    # que este processo sair
    try:
        os.remove(MARCA)
    except OSError:
        pass
    tmp = os.environ.get("TEMP") or os.path.expanduser("~")
    subprocess.Popen('cmd /c "ping -n 4 127.0.0.1 >nul & rd /s /q "%s""' % AQUI,
                     cwd=tmp, creationflags=SEM_JANELA, close_fds=True)
    msg = "O Gêmeo digital PMI foi removido."
    if dados:
        msg += "\n\nOs dados continuam em:\n%s" % dados
    if guardado:
        msg += "\n\nEnsaios que ainda estavam a caminho foram guardados em:\n%s" % guardado
    caixa(msg)
    return 0


if __name__ == "__main__":
    os.chdir(os.environ.get("TEMP") or os.path.expanduser("~"))
    sys.exit(main())
