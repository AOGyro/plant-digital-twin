"""
Figura da monografia: curvas médias real × gêmeo no grupo de teste (Seção 4.13.5).

Roda o último lote de correlacao.py (mesmas sementes, mesmo resultado) e desenha
2 × 3 painéis no tamanho de impressão (16 cm, 300 dpi). Sem título nem notas na
imagem: só o nome da espécie em cada painel, os eixos e a legenda das séries.

Uso:  python validacao/figura_validacao.py <real.csv> <real_tracos.npz> <saida.png>
      [--divisao validacao/calibracao/divisao.json] [--lote 5] [--sementes 3]
"""
import argparse
import csv
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.dirname(AQUI))
import correlacao as C   # noqa: E402

NOMES = {"Ocimum": "Ocimum", "Mentha": "Mentha", "Solanum": "Solanum",
         "Mimosa": "Mimosa", "Drosera": "Drosera"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("real_csv"); ap.add_argument("real_npz"); ap.add_argument("saida")
    ap.add_argument("--divisao", default=os.path.join(AQUI, "calibracao", "divisao.json"))
    ap.add_argument("--lote", type=int, default=5)
    ap.add_argument("--sementes", type=int, default=3)
    ap.add_argument("--redesenha", action="store_true", help="só redesenha do _dados.npz")
    a = ap.parse_args()

    dados = os.path.splitext(a.saida)[0] + "_dados.npz"
    if "--redesenha" in sys.argv[1:] or os.environ.get("REDESENHA"):
        z = np.load(dados)
        curvas = [(e, z[e + "_real"], z[e + "_gemeo"]) for e in NOMES]
        return desenha(curvas, a.saida)
    linhas = list(csv.DictReader(open(a.real_csv, encoding="utf-8")))
    z = np.load(a.real_npz)
    d = json.load(open(a.divisao, encoding="utf-8"))
    usar = {i for v in d.values() for i in v["idx_teste"]}
    reais = {}
    for i, (l, tr) in enumerate(zip(linhas, z["tracos"])):
        if l["especie"] in C.PARES.values() and i in usar:
            reais.setdefault(l["especie"], []).append((l, tr))
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 4) - 2)) as ex:
        gemeo, _ = C.simula_lote(a.lote - 1, a.sementes, None, ex)
    _, curvas = C.avalia(reais, gemeo)
    np.savez_compressed(dados,
                        t=C.T[C.JAN], **{"%s_%s" % (e, k): v for e, mr, mg in curvas
                                         for k, v in (("real", mr), ("gemeo", mg))})
    return desenha(curvas, a.saida)


def desenha(curvas, saida):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 10, "axes.linewidth": 1.0})
    cm = 1 / 2.54
    fig, ax = plt.subplots(2, 3, figsize=(16 * cm, 10 * cm), sharex=True, sharey=True)
    t = C.T[C.JAN]
    por = {e: (mr, mg) for e, mr, mg in curvas}
    ordem = ["Ocimum", "Mentha", "Solanum", "Mimosa", "Drosera"]
    for k, e in enumerate(ordem):
        a_ = ax.flat[k]
        mr, mg = por[e]
        a_.plot(t, mr, color="black", lw=2.0, label="real")
        a_.plot(t, mg, color="#c00000", lw=2.0, label="gêmeo")
        a_.axhline(0, color="0.6", lw=0.8)
        a_.text(0.97, 0.93, NOMES[e], transform=a_.transAxes, ha="right", va="top",
                fontstyle="italic", fontsize=11)
        a_.grid(True, alpha=0.3)
    leg = ax.flat[5]
    leg.axis("off")
    h, l = ax.flat[0].get_legend_handles_labels()
    leg.legend(h, l, loc="center", fontsize=11, frameon=False)
    ax.flat[2].tick_params(labelbottom=True)
    fig.supxlabel("tempo desde o pico (s)", fontsize=10)
    fig.supylabel("amplitude normalizada pelo pico", fontsize=10)
    fig.tight_layout()
    fig.savefig(saida, dpi=300)
    print(saida)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
