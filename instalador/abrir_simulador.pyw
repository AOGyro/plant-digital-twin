"""
Abre o simulador 3D (app.py) a partir do atalho, sem janela de console.

Roda com o pythonw.exe portátil. Como não há console, a saída do app vai para
`simulador.log` nesta pasta e, se ele falhar (por exemplo, placa de vídeo sem
OpenGL 3.3), uma caixa de mensagem mostra o motivo em vez de nada acontecer.
Argumentos são repassados ao app.py (ex.: --qualidade baixa).
"""
import ctypes
import os
import runpy
import sys
import traceback

AQUI = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(AQUI, "simulador.log")


def avisa(texto):
    ctypes.windll.user32.MessageBoxW(None, texto, "Gêmeo digital PMI", 0x10)


def main():
    os.chdir(AQUI)
    sys.path.insert(0, AQUI)
    try:
        saida = open(LOG, "w", encoding="utf-8", buffering=1)
    except OSError:
        saida = open(os.devnull, "w")
    sys.stdout = sys.stderr = saida
    args = sys.argv[1:]
    # a qualidade escolhida para esta máquina por adapta_maquina.py, se o atalho
    # não pediu outra
    if "--qualidade" not in args:
        try:
            import json
            with open(os.path.join(AQUI, "maquina.json"), encoding="utf-8") as f:
                m = json.load(f)
            if m.get("qualidade"):
                args = ["--qualidade", m["qualidade"]] + args
            elif m.get("simulador"):
                avisa("Esta máquina não tem OpenGL 3.3:\n\n%s" % m["simulador"])
                return
        except (OSError, ValueError):
            pass
    sys.argv = [os.path.join(AQUI, "app.py")] + args
    try:
        runpy.run_path(sys.argv[0], run_name="__main__")
    except SystemExit as e:
        if e.code not in (None, 0):
            print("saiu: %s" % e.code)
            avisa("O simulador não pôde abrir:\n\n%s\n\nPrecisa de placa de "
                  "vídeo com OpenGL 3.3 e driver atualizado.\nDetalhes em:\n%s"
                  % (e.code, LOG))
    except Exception:
        traceback.print_exc()
        ultimas = traceback.format_exc().strip().splitlines()[-6:]
        avisa("O simulador encontrou um erro:\n\n%s\n\nDetalhes em:\n%s"
              % ("\n".join(ultimas), LOG))
    finally:
        saida.flush()


if __name__ == "__main__":
    main()
