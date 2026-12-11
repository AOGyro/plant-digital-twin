"""
Cada gravação real tem um "gêmeo" parecido entre os ensaios sintéticos?

Para cada gravação real, procura o ensaio sintético da mesma espécie com maior
ρ de Spearman (e de Pearson) na janela de −1 a +6 s. Para comparar, faz o
mesmo procurando entre as OUTRAS gravações reais da espécie (referência real).
E o caminho inverso (cada sintético tem um real parecido?), para o gerador
não "ganhar" só por produzir de tudo.

Uso:  python validacao/vizinho_mais_proximo.py <real.csv> <real_tracos.npz> <sint.npz> [saida.json]
"""
import csv, json, sys
import numpy as np
from scipy.stats import rankdata

T = np.arange(int((3.0 + 15.0) * 500)) / 500.0 - 3.0
J = (T >= -1.0) & (T <= 6.0)


def norm(X, rank):
    X = np.apply_along_axis(rankdata, 1, X) if rank else X.astype(float)
    X = X - X.mean(1, keepdims=True)
    return X / np.linalg.norm(X, axis=1, keepdims=True)


def main():
    lin = list(csv.DictReader(open(sys.argv[1], encoding="utf-8")))
    R = np.load(sys.argv[2])["tracos"][:, J]
    s = np.load(sys.argv[3])
    S, se = s["tracos"][:, J].astype(float), s["especie"]
    er = np.array([l["especie"] for l in lin])
    okR = np.isfinite(R).all(1); okS = np.isfinite(S).all(1)
    out = {}
    for e in ["Ocimum", "Mentha", "Solanum", "Mimosa", "Drosera"]:
        r = R[(er == e) & okR]; g = S[(se == e) & okS]
        o = {"n_real": len(r), "n_sint": len(g)}
        for nome, rank in (("spearman", True), ("pearson", False)):
            a, b = norm(r, rank), norm(g, rank)
            C = a @ b.T                      # real × sintético
            RR = a @ a.T; np.fill_diagonal(RR, -9)
            o[nome] = {"real_para_sint_mediana": float(np.median(C.max(1))),
                       "real_para_outro_real_mediana": float(np.median(RR.max(1))),
                       "sint_para_real_mediana": float(np.median(C.max(0))),
                       "real_para_sint_min": float(C.max(1).min())}
        out[e] = o
        print("%-8s real=%2d sint=%4d | Spearman: real→sint %.3f (real→outro real %.3f; sint→real %.3f; pior %.3f)"
              " | Pearson: real→sint %.3f (real→real %.3f; sint→real %.3f)"
              % (e, o["n_real"], o["n_sint"], o["spearman"]["real_para_sint_mediana"],
                 o["spearman"]["real_para_outro_real_mediana"], o["spearman"]["sint_para_real_mediana"],
                 o["spearman"]["real_para_sint_min"], o["pearson"]["real_para_sint_mediana"],
                 o["pearson"]["real_para_outro_real_mediana"], o["pearson"]["sint_para_real_mediana"]))
    if len(sys.argv) > 4:
        json.dump(out, open(sys.argv[4], "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
