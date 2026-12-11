"""
Mostra se o gerador está rodando e o que ele já fez.

Não lista processos (isso exigiria pacotes extras): decide pelo próprio
estado que o pai grava a cada 30 s. Se o arquivo de estado envelheceu mais
que alguns minutos, o pai não está vivo.

Uso:  situacao.bat   (ou python gerador\\situacao.py)
"""
import os
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import comum


def main():
    cfg = comum.carrega_config()
    est_dir = os.path.join(cfg["buffer"], "estado")
    pai = comum.le_json(os.path.join(est_dir, "pai.json"))
    print("=" * 70)
    print("GERADOR DE DADOS — situação")
    print("  buffer   %s  (%.0f GB livres)" % (cfg["buffer"], comum.livre_gb(cfg["buffer"])))
    print("  destino  %s  (%.0f GB livres)" % (cfg["destino"], comum.livre_gb(cfg["destino"])))
    if not pai:
        print("\n  Nenhum estado encontrado: o gerador nunca rodou neste buffer.")
        return 0
    idade = time.time() - os.path.getmtime(os.path.join(est_dir, "pai.json"))
    vivo = idade < 180
    horas = (time.time() - pai.get("inicio", time.time())) / 3600.0
    print("\n  %s (estado de %.0f s atrás)"
          % ("RODANDO" if vivo else "PARADO", idade))
    if vivo:
        print("  rodando há %.1f h com %s trabalhadores" % (horas, pai.get("alvo")))
    print("  ritmo medido: %s ensaios/min   (teto atual: %s)"
          % (pai.get("ritmo_medido", "?"), pai.get("teto", "sem teto")))
    print("  movidos para o destino: %d arquivos (%.2f GB)"
          % (pai.get("movidos", 0), pai.get("bytes_movidos", 0) / 1024 ** 3))
    print("  fila no buffer: %.2f GB   |   mudança: %s"
          % (pai.get("fila_gb", 0.0), pai.get("mover", "-")))
    if pai.get("erros_mover"):
        print("  erros ao mover (pulados e retentados): %d" % pai["erros_mover"])
    log = os.path.join(est_dir, "pai.log")
    if os.path.exists(log):
        with open(log, encoding="utf-8", errors="replace") as f:
            linhas = f.readlines()[-12:]
        print("\n  últimas linhas do log:")
        for l in linhas:
            print("    " + l.rstrip())
    print("=" * 70)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
