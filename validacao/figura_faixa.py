"""Figura da validação probabilística: faixa de 5 % a 95 % do gêmeo, mediana do
gêmeo e as gravações reais do grupo de teste, uma coluna por espécie.

Uso: python validacao/figura_faixa.py <pasta_final_teste> <saida.png>
     (lê conjunto.npz e divisao.json da pasta; as gravações vêm de dados_reais)
"""
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import valida_faixa as V  # noqa: E402

NOMES = {"Ocimum": "manjericão", "Mentha": "hortelã", "Solanum": "tomate",
         "Mimosa": "mimosa", "Drosera": "orvalhinha"}


def main(pasta, saida, grade="1x5"):
    z = np.load(os.path.join(pasta, "conjunto.npz"))
    div = json.load(open(os.path.join(pasta, "divisao.json"), encoding="utf-8"))
    tr = np.load(os.path.join(AQUI, "dados_reais", "real_tracos.npz"))["tracos"]
    t = V.T[V.JAN]
    plt.rcParams.update({"font.size": 15, "axes.linewidth": 1.2})
    if grade == "2x3":
        plt.rcParams.update({"font.size": 18})
        fig, ax2 = plt.subplots(2, 3, figsize=(13, 8), sharey=True)
        ax = ax2.ravel()
    else:
        fig, ax = plt.subplots(1, 5, figsize=(17, 4.4), sharey=True)
    for k, e in enumerate(V.ESPECIES):
        E = z[e + "_tracos"]
        q05, q50, q95 = np.quantile(E, [0.05, 0.5, 0.95], axis=0)
        a = ax[k]
        a.fill_between(t, q05, q95, color="#9ecae1", label="gêmeo, 5 % a 95 %")
        a.plot(t, q50, color="#08306b", lw=2.6, label="gêmeo, mediana")
        for j, i in enumerate(div[e]["teste"]):
            a.plot(t, tr[i][V.JAN], color="#d62728", lw=1.1, alpha=0.75,
                   label="gravações reais (teste)" if j == 0 else None)
        a.set_xlabel("tempo (s)\n" + NOMES[e])
        a.set_xlim(t[0], t[-1]); a.grid(alpha=0.3)
    ax[0].set_ylabel("sinal normalizado")
    h, l = ax[0].get_legend_handles_labels()
    if grade == "2x3":
        ax[3].set_ylabel("sinal normalizado")
        ax[5].axis("off")
        ax[5].legend(h, l, loc="center", frameon=False)
        fig.tight_layout()
    else:
        fig.legend(h, l, loc="lower center", ncol=3, frameon=False, bbox_to_anchor=(0.5, -0.02))
        fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(saida, dpi=200, bbox_inches="tight")
    print("salvo:", saida)


if __name__ == "__main__":
    main(*sys.argv[1:4])
