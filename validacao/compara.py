"""Compara o gemeo digital com as gravacoes reais da Libreria.

Le os dois CSVs (gravacoes reais e gemeo), monta a tabela de comparacao e
desenha a figura com as curvas alinhadas ao pico, como a Figura 3 do artigo
de Madariaga et al. (2024).

Uso:  python compara.py <real.csv> <gemeo.csv> <saida.png> [relatorio.md]
"""
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

FS = 500.0
ANTES, DEPOIS = 3.0, 15.0

# valores publicados (Madariaga et al., 2024, Plant Signal Behav 19(1):2310977)
ARTIGO = {
    "velocidade_mm_s": (2.0, 9.0),
    "atraso_s": (3.0, 6.0),
    "artefato_s": 0.5,        # picos mais rapidos que isso = artefato de fio
}

GRANDEZAS = [
    ("latencia_s", "latência até o pico", "s"),
    ("subida_10_90_s", "subida 10–90 %", "s"),
    ("largura_meia_s", "largura a meia altura", "s"),
    ("queda_50_s", "queda até 50 %", "s"),
    ("volta_20_s", "volta a 20 % do pico", "s"),
]


def faixa(v):
    v = pd.Series(v).dropna()
    return v.median(), v.quantile(0.25), v.quantile(0.75), len(v)


NOTAS = {
    "latência até o pico": "depende da distância estímulo–eletrodo, que as "
                           "gravações não registram; compare pela velocidade",
}


def tabela(real, gem):
    linhas = []
    for col, nome, uni in GRANDEZAS:
        rm, r25, r75, rn = faixa(real[col])
        gm, g25, g75, gn = faixa(gem[col])
        dentro = r25 <= gm <= r75
        linhas.append({
            "grandeza": nome, "unidade": uni,
            "real_mediana": rm, "real_p25": r25, "real_p75": r75, "real_n": rn,
            "gemeo_mediana": gm, "gemeo_p25": g25, "gemeo_p75": g75, "gemeo_n": gn,
            "razao": gm / rm if rm else np.nan,
            "dentro_do_IQR_real": dentro,
            "nota": NOTAS.get(nome, ""),
        })
    # velocidade de condução: a comparação que não depende da distância.
    # No gêmeo sai de distância/latência; no lado real vem do artigo, que a
    # mediu com dois eletrodos a 1–2 cm (as gravações isoladas não permitem
    # calculá-la, porque a distância não está anotada).
    if "distancia_cm" in gem.columns:
        v = 10.0 * gem["distancia_cm"] / gem["latencia_s"]     # mm/s
        lo, hi = ARTIGO["velocidade_mm_s"]
        linhas.append({
            "grandeza": "velocidade de condução", "unidade": "mm/s",
            "real_mediana": (lo + hi) / 2, "real_p25": lo, "real_p75": hi,
            "real_n": np.nan,
            "gemeo_mediana": v.median(), "gemeo_p25": v.quantile(0.25),
            "gemeo_p75": v.quantile(0.75), "gemeo_n": len(v),
            "razao": v.median() / ((lo + hi) / 2),
            "dentro_do_IQR_real": bool(lo <= v.median() <= hi),
            "nota": "faixa do artigo (2 a 9 mm/s), não das 171 respostas",
        })
    return pd.DataFrame(linhas)


def figura(real_npz, gem_npz, saida, real_df, gem_df):
    t = np.linspace(-ANTES, DEPOIS, int((ANTES + DEPOIS) * FS))
    fig, axs = plt.subplots(1, 3, figsize=(13.5, 4.2))

    ax = axs[0]
    tr = real_npz["tracos"]
    for linha in tr[:: max(1, len(tr) // 120)]:
        ax.plot(t, linha, color="0.72", linewidth=0.4)
    with np.errstate(invalid="ignore"):
        ax.plot(t, np.nanmean(tr, axis=0), color="#1b5e20", linewidth=2.2,
                label="média real (n = %d)" % len(tr))
    ax.set_title("gravações reais — %d respostas, %d espécies"
                 % (len(real_df), real_df.especie.nunique()))
    ax.legend(loc="upper right", fontsize=8)

    ax = axs[1]
    tg = gem_npz["tracos"]
    for linha in tg:
        ax.plot(t, linha, color="#c8a165", linewidth=0.6)
    ax.plot(t, np.nanmean(tg, axis=0), color="#8c3b00", linewidth=2.2,
            label="média do gêmeo (n = %d)" % len(tg))
    ax.set_title("gêmeo digital")
    ax.legend(loc="upper right", fontsize=8)

    ax = axs[2]
    with np.errstate(invalid="ignore"):
        mr = np.nanmean(tr, axis=0)
        mg = np.nanmean(tg, axis=0)
    ax.plot(t, mr, color="#1b5e20", linewidth=2.2, label="real")
    ax.plot(t, mg, color="#8c3b00", linewidth=2.2, label="gêmeo")
    ax.set_title("sobreposição das médias")
    ax.legend(loc="upper right", fontsize=8)

    for ax in axs:
        ax.set_xlabel("tempo em torno do pico (s)")
        ax.set_ylabel("amplitude normalizada")
        ax.set_xlim(-ANTES, DEPOIS)
        ax.set_ylim(-0.6, 1.15)
        ax.axvline(0, color="0.5", linewidth=0.8, linestyle=":")
        ax.axhline(0, color="0.5", linewidth=0.8, linestyle=":")
        ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(saida, dpi=150)
    print("figura:", saida)
    # erro quadratico medio entre as duas medias, na janela do artigo
    jan = (t >= -1) & (t <= 6)
    ok = np.isfinite(mr[jan]) & np.isfinite(mg[jan])
    return float(np.sqrt(np.mean((mr[jan][ok] - mg[jan][ok]) ** 2)))


def main(real_csv, gem_csv, png, relatorio=None):
    real = pd.read_csv(real_csv)
    gem = pd.read_csv(gem_csv)
    tb = tabela(real, gem)
    print(tb.round(2).to_string(index=False))
    rms = figura(np.load(real_csv[:-4] + "_tracos.npz", allow_pickle=True),
                 np.load(gem_csv[:-4] + "_tracos.npz", allow_pickle=True),
                 png, real, gem)
    print("\nerro rms entre as médias (janela -1 a +6 s): %.3f" % rms)
    if relatorio:
        with open(relatorio, "w", encoding="utf-8") as f:
            cols = list(tb.columns)
            f.write("| " + " | ".join(cols) + " |")
            f.write(chr(10) + "|" + "|".join(["---"] * len(cols)) + "|" + chr(10))
            for _, r in tb.round(2).iterrows():
                f.write("| " + " | ".join(str(r[c]) for c in cols) + " |" + chr(10))
            f.write("\n\nerro rms entre as médias: %.3f\n" % rms)
        print("relatório:", relatorio)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
