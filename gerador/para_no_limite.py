"""
Para o gerador quando os dados somam um tamanho-alvo.

Soma, a cada 5 min, o tamanho dos arquivos no buffer e no destino (os da
configuração desta máquina, sem a pasta estado/). Ao chegar ao limite, deixa o
mesmo pedido de parada que parar.bat deixa (<buffer>/estado/PARAR), e o pai
encerra com calma, fechando a hora corrente.

Uso:  portatil\\python\\pythonw.exe -E -s gerador\\para_no_limite.py 20
      (limite em GB, 1 GB = 10^9 bytes). Registro em <buffer>/estado/limite.log.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comum  # noqa: E402


def tamanho(raiz):
    total, n = 0, 0
    for d, subs, arqs in os.walk(raiz):
        if os.path.basename(d) == "estado":
            subs[:] = []
            continue
        for a in arqs:
            try:
                total += os.path.getsize(os.path.join(d, a))
                n += a.endswith(".wav")
            except OSError:
                pass
    return total, n


def main():
    limite = float(sys.argv[1]) * 1e9 if len(sys.argv) > 1 else 20e9
    cfg = comum.carrega_config()
    est = os.path.join(cfg["buffer"], "estado")
    os.makedirs(est, exist_ok=True)
    log = os.path.join(est, "limite.log")

    def reg(msg):
        with open(log, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")

    reg("vigia do limite: %.1f GB em %s + %s" % (limite / 1e9, cfg["buffer"], cfg["destino"]))
    while True:
        b, nb = tamanho(cfg["buffer"])
        d, nd = tamanho(cfg["destino"])
        reg("%.2f GB (%d áudios)" % ((b + d) / 1e9, nb + nd))
        if b + d >= limite:
            with open(os.path.join(est, "PARAR"), "w", encoding="utf-8") as f:
                f.write("limite de %.1f GB atingido" % (limite / 1e9))
            reg("limite atingido: pedido de parada enviado")
            return 0
        time.sleep(300)


if __name__ == "__main__":
    raise SystemExit(main())
