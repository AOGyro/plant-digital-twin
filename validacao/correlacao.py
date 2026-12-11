"""
Quão forte é a correlação entre o gêmeo digital e as gravações reais?

Referência: Libreria de MADARIAGA et al. (2024), *Plant Signaling & Behavior*
19(1) 2310977 — gravações de Plant SpikerBox com marcador de estímulo.

O protocolo, como no artigo
---------------------------
* Só as espécies que existem nos dois lados: Ocimum, Mentha, Solanum, Mimosa
  e Drosera (98 respostas reais).
* O gêmeo simula cada espécie com a SUA geometria e a SUA velocidade de
  condução (planta.ESPECIES), com os estímulos do artigo — chama e
  toque (o que o artigo descreve: "flame or tactile stimulus") — aplicados perto do eletrodo (o artigo põe o estímulo a poucos cm).
* As duas fontes passam pelo MESMO tratamento (mede_real.mede): reamostragem
  a 500 Hz, passa-baixas de 4ª ordem em 5 Hz, linha de base de 1 s antes do
  marcador, pico procurado nos 25 s do artigo, descarte de picos < 0,25 s, e o
  traço alinhado ao pico e normalizado pela amplitude (a Figura 3 do artigo).
  Amplitude absoluta não entra: o SpikerBox não é calibrado em volts.

Por que Spearman e não Pearson
------------------------------
A correlação linear (Pearson) supõe que um sinal seja uma reta do outro. Aqui
não é: a resposta real passa por um eletrodo e um amplificador não calibrados,
com saturação e deriva — a relação entre os dois traços é monotônica, mas não
linear. A correlação de **postos de Spearman (ρ)** mede justamente isso: se os
dois sobem e descem juntos, em qualquer escala. Kendall (τ), também de postos,
e Pearson (r) vão ao lado só para comparação.

Atenção: amostras de uma série temporal não são independentes, então o
p-valor clássico de ρ não vale aqui. A incerteza é estimada por bootstrap
sobre as gravações, e o teto do que se pode esperar é dado pela correlação
das gravações reais ENTRE SI (cada uma contra a média das outras da mesma
espécie): o gêmeo não tem como concordar com uma gravação mais do que as
gravações reais concordam umas com as outras.

Uso:
  python validacao/correlacao.py <real.csv> <real_tracos.npz> <saida_pasta>
         [--sementes 4] [--lotes 5] [--params calibrado.json] [--divisao divisao.json]
"""
import csv
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.stats import kendalltau, pearsonr, spearmanr

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
sys.path.insert(0, RAIZ)
import mede_real as M                     # noqa: E402
from mede_gemeo import como_o_spikerbox, eletrodo_e_alvo, simula   # noqa: E402

# espécie no gêmeo -> pasta da Libreria
PARES = {"Ocimum (manjericão)": "Ocimum", "Mentha (hortelã)": "Mentha",
         "Solanum (tomate)": "Solanum", "Mimosa pudica": "Mimosa",
         "Drosera (orvalhinha)": "Drosera"}
# o artigo estimula com chama ou toque nas folhas (MADARIAGA et al., 2024)
ESTIMULOS = ("chama", "toque")
DIST_CM = (3.0, 8.0)                       # estímulo a poucos cm do eletrodo
T = np.arange(int((M.ANTES + M.DEPOIS) * M.FS)) / M.FS - M.ANTES
JAN = (T >= -1.0) & (T <= 6.0)             # a janela da forma (a do LEIAME)


def um_ensaio(tarefa):
    """Simula um ensaio do gêmeo e devolve o traço alinhado (ou None)."""
    nome, semente, estimulo, dist_cm, params = tarefa
    sem_calib = params == "padrao"
    if sem_calib:
        params = None
    import planta as pl
    import fisiologia as fis
    esp = next(e for e in pl.ESPECIES if e["nome"] == nome)
    arv = pl.gera(semente=semente, **esp["geo"])
    viz, cent, mapa = arv.grafo_fino(0.01)
    # o artigo estimula NAS FOLHAS, com o eletrodo no caule ou pecíolo
    # próximo: ver mede_gemeo.eletrodo_e_alvo
    base, alvo, dist_m = eletrodo_e_alvo(arv, viz, cent, mapa, dist_cm, semente)
    # parâmetros da espécie: os calibrados que estão em planta.ESPECIES, ou os
    # de --params (sobrepostos)
    prm = {} if sem_calib else dict(esp.get("fisiologia") or {})
    if params:
        prm.update({{"lam": "LAM_ELETRODO"}.get(k, k): v for k, v in params.items()})
    p = fis.Planta(n=len(cent), vizinhos=viz, pos=cent, v_ap=esp["v_ap"],
                   semente=semente * 1000 + ESTIMULOS.index(estimulo) * 10
                   + DIST_CM.index(dist_cm), prm=prm)
    pos_s = 30.0 + 1.6 * dist_m / esp["v_ap"]
    tr = simula(p, pl, arv, base, alvo, estimulo, pos=pos_s)
    y = como_o_spikerbox(tr)
    M.JANELA = M.BUSCA = pos_s
    m = M.mede(y, 5.0)
    if m is None:
        return None
    return {"especie": PARES[nome], "estimulo": estimulo, "semente": semente,
            "distancia_cm": round(dist_m * 100, 1), "alinhado": m["alinhado"],
            "largura_meia_s": m["largura_meia_s"], "subida_10_90_s": m["subida_10_90_s"],
            "queda_50_s": m["queda_50_s"]}


def eam_de(a, b):
    """Erro absoluto médio entre dois traços normalizados (fração do pico)."""
    ok = np.isfinite(a) & np.isfinite(b)
    return float(np.mean(np.abs(a[ok] - b[ok])))


def corr(a, b):
    ok = np.isfinite(a) & np.isfinite(b)
    a, b = a[ok], b[ok]
    return (spearmanr(a, b)[0], kendalltau(a, b)[0], pearsonr(a, b)[0])


def media(tr):
    return np.nanmean(np.asarray(tr), axis=0)


def boot_ic(valores, n=2000, rng=np.random.default_rng(1)):
    v = np.asarray([x for x in valores if np.isfinite(x)])
    if len(v) < 2:
        return (np.nan, np.nan)
    b = [np.median(rng.choice(v, len(v))) for _ in range(n)]
    return tuple(np.percentile(b, [2.5, 97.5]))


def simula_lote(lote, sementes, params, ex):
    tarefas = [(nome, 100 + 50 * lote + s, est, dcm, params) for nome in PARES
               for s in range(sementes) for est in ESTIMULOS for dcm in DIST_CM]
    gemeo = {}
    for r in ex.map(um_ensaio, tarefas):
        if r is not None:
            gemeo.setdefault(r["especie"], []).append(r)
    return gemeo, len(tarefas)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("real_csv"); ap.add_argument("real_npz"); ap.add_argument("saida")
    ap.add_argument("--sementes", type=int, default=4, help="plantas por espécie, por lote")
    ap.add_argument("--lotes", type=int, default=1, help="lotes independentes (variabilidade)")
    ap.add_argument("--params", help="calibrado.json (parâmetros do modelo)")
    ap.add_argument("--divisao", help="divisao.json: avalia só no conjunto de TESTE")
    ap.add_argument("--sem-calibracao", action="store_true",
                    help="usa os valores padrão do modelo, sem os de cada espécie")
    a = ap.parse_args()
    os.makedirs(a.saida, exist_ok=True)
    t0 = time.time()
    params = json.load(open(a.params, encoding="utf-8"))["parametros"] if a.params else None
    if a.sem_calibracao:
        params = "padrao"
    # --- reais ---------------------------------------------------------
    linhas = list(csv.DictReader(open(a.real_csv, encoding="utf-8")))
    z = np.load(a.real_npz)
    usar = None
    if a.divisao:
        d = json.load(open(a.divisao, encoding="utf-8"))
        usar = {i for v in d.values() for i in v["idx_teste"]}
    reais = {}
    for i, (l, tr) in enumerate(zip(linhas, z["tracos"])):
        if l["especie"] in PARES.values() and (usar is None or i in usar):
            reais.setdefault(l["especie"], []).append((l, tr))
    print("reais: %s" % {k: len(v) for k, v in reais.items()}, flush=True)

    lotes = []
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 4) - 2)) as ex:
        for lote in range(a.lotes):
            gemeo, n = simula_lote(lote, a.sementes, params, ex)
            print("lote %d: gêmeo %s de %d ensaios (%.0f s)"
                  % (lote + 1, {k: len(v) for k, v in gemeo.items()}, n, time.time() - t0),
                  flush=True)
            res, curvas = avalia(reais, gemeo)
            res["lote"] = lote + 1
            lotes.append(res)
    final = {"params": params, "divisao": bool(a.divisao), "lotes": lotes,
             "especies": {e["nome"]: e.get("fisiologia") for e in __import__("planta").ESPECIES},
             "resumo": resume(lotes)}
    with open(os.path.join(a.saida, "correlacao.json"), "w", encoding="utf-8") as f:
        json.dump(final, f, ensure_ascii=False, indent=2, default=float)
    desenha(curvas, lotes[-1], os.path.join(a.saida, "correlacao.png"))
    print(json.dumps(final["resumo"], ensure_ascii=False, indent=1, default=float))
    return 0


def resume(lotes):
    """Média, desvio e extremos de cada métrica entre os lotes."""
    def junta(chave):
        v = []
        for l in lotes:                  # um lote pode não ter resposta de uma espécie
            try:
                v.append(chave(l))
            except KeyError:
                v.append(np.nan)
        v = np.array(v, float)
        if not np.isfinite(v).any():
            return {"media": None, "desvio": None, "min": None, "max": None, "lotes_validos": 0}
        return {"lotes_validos": int(np.isfinite(v).sum()), "media": float(np.nanmean(v)), "desvio": float(np.nanstd(v, ddof=1))
                if np.isfinite(v).sum() > 1 else 0.0, "min": float(np.nanmin(v)), "max": float(np.nanmax(v))}
    out = {"geral": {
        "spearman_curvas_medias": junta(lambda l: l["geral"]["curvas_medias"]["spearman"]),
        "kendall_curvas_medias": junta(lambda l: l["geral"]["curvas_medias"]["kendall"]),
        "pearson_curvas_medias": junta(lambda l: l["geral"]["curvas_medias"]["pearson"]),
        "spearman_mediana_por_gravacao": junta(lambda l: l["geral"]["gemeo_x_cada_real_spearman_mediana"]),
        "teto_real_x_reais": lotes[0]["geral"]["real_x_reais_spearman_mediana"],
        "eam_curvas_medias": junta(lambda l: l["geral"]["eam_curvas_medias"]),
        "eam_mediana_por_gravacao": junta(lambda l: l["geral"]["eam_mediana_por_gravacao"]),
        "eam_real_x_reais": lotes[0]["geral"]["eam_real_x_reais_mediana"]}}
    todas = sorted({e for l in lotes for e in l["especies"]})
    for esp in todas:
        ref = next(l for l in lotes if esp in l["especies"])
        out[esp] = {
            "spearman_curvas_medias": junta(lambda l: l["especies"][esp]["curvas_medias"]["spearman"]),
            "spearman_mediana_por_gravacao": junta(lambda l: l["especies"][esp]["gemeo_x_cada_real_spearman_mediana"]),
            "teto_real_x_reais": ref["especies"][esp]["real_x_reais_spearman_mediana"],
            "eam_curvas_medias": junta(lambda l: l["especies"][esp]["eam_curvas_medias"]),
            "eam_mediana_por_gravacao": junta(lambda l: l["especies"][esp]["eam_mediana_por_gravacao"]),
            "eam_real_x_reais": ref["especies"][esp]["eam_real_x_reais_mediana"],
            "n_real": ref["especies"][esp]["n_real"]}
    return out


def avalia(reais, gemeo):
    # --- correlações -----------------------------------------------------
    res = {"especies": {}}
    todos_g, todos_r, todos_rr = [], [], []
    todos_eam, todos_eam_rr = [], []
    for esp in PARES.values():
        R = [tr for _, tr in reais.get(esp, [])]
        G = [r["alinhado"] for r in gemeo.get(esp, [])]
        if not R or not G:
            continue
        mg, mr = media(G)[JAN], media(R)[JAN]
        rho_m, tau_m, r_m = corr(mg, mr)
        # cada gravação real contra a média do gêmeo da espécie
        cada = [corr(tr[JAN], mg)[0] for tr in R]
        # teto: cada gravação real contra a média das OUTRAS reais
        entre = [corr(R[i][JAN], media(R[:i] + R[i + 1:])[JAN])[0]
                 for i in range(len(R))] if len(R) > 2 else []
        # forma: erro absoluto médio entre traços normalizados (o ρ não mede
        # a altura da cauda nem a velocidade da subida)
        eam = [eam_de(tr[JAN], mg) for tr in R]
        eam_rr = [eam_de(R[i][JAN], media(R[:i] + R[i + 1:])[JAN])
                  for i in range(len(R))] if len(R) > 2 else []
        todos_eam += eam
        todos_eam_rr += eam_rr
        todos_g += cada
        todos_rr += entre
        todos_r.append((esp, mr, mg))
        res["especies"][esp] = {
            "n_real": len(R), "n_gemeo": len(G),
            "curvas_medias": {"spearman": rho_m, "kendall": tau_m, "pearson": r_m},
            "gemeo_x_cada_real_spearman_mediana": float(np.nanmedian(cada)),
            "gemeo_x_cada_real_IC95": boot_ic(cada),
            "real_x_reais_spearman_mediana": float(np.nanmedian(entre)) if entre else None,
            "eam_curvas_medias": eam_de(mr, mg),
            "eam_mediana_por_gravacao": float(np.nanmedian(eam)),
            "eam_real_x_reais_mediana": float(np.nanmedian(eam_rr)) if eam_rr else None,
        }
    # todas as espécies juntas
    Rall = [tr for v in reais.values() for _, tr in v]
    Gall = [r["alinhado"] for v in gemeo.values() for r in v]
    rho, tau, r = corr(media(Gall)[JAN], media(Rall)[JAN])
    res["geral"] = {
        "curvas_medias": {"spearman": rho, "kendall": tau, "pearson": r},
        "gemeo_x_cada_real_spearman_mediana": float(np.nanmedian(todos_g)),
        "gemeo_x_cada_real_IC95": boot_ic(todos_g),
        "gemeo_x_cada_real_quartis": [float(np.nanpercentile(todos_g, q)) for q in (25, 75)],
        "real_x_reais_spearman_mediana": float(np.nanmedian(todos_rr)),
        "real_x_reais_quartis": [float(np.nanpercentile(todos_rr, q)) for q in (25, 75)],
        "n_real": len(Rall), "n_gemeo": len(Gall),
        "eam_curvas_medias": eam_de(media(Rall)[JAN], media(Gall)[JAN]),
        "eam_mediana_por_gravacao": float(np.nanmedian(todos_eam)),
        "eam_real_x_reais_mediana": float(np.nanmedian(todos_eam_rr)),
    }
    # características, espécie a espécie (só 5 pontos: indicativo)
    car = {}
    for c in ("largura_meia_s", "subida_10_90_s", "queda_50_s"):
        xs, ys = [], []
        for esp in res["especies"]:
            vr = [float(l[c]) for l, _ in reais[esp] if l[c] not in ("", "nan")]
            vg = [g[c] for g in gemeo[esp] if np.isfinite(g[c])]
            if vr and vg:
                xs.append(np.median(vr)); ys.append(np.median(vg))
        car[c] = {"n_especies": len(xs),
                  "spearman": float(spearmanr(xs, ys)[0]) if len(xs) > 2 else None,
                  "real": [round(x, 2) for x in xs], "gemeo": [round(y, 2) for y in ys]}
    res["caracteristicas_por_especie"] = car

    return res, todos_r


def desenha(curvas, res, caminho):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 15})
    n = len(curvas)
    fig, ax = plt.subplots(1, n, figsize=(4.2 * n, 4.2), sharey=True)
    t = T[JAN]
    for a, (esp, mr, mg) in zip(np.atleast_1d(ax), curvas):
        a.plot(t, mr, color="black", lw=2.5, label="real")
        a.plot(t, mg, color="#d62728", lw=2.5, label="gêmeo")
        a.set_title(esp)                  # só o rótulo do painel; ρ vai no texto
        a.set_xlabel("tempo desde o pico (s)")
        a.grid(True, alpha=0.3)
    np.atleast_1d(ax)[0].set_ylabel("amplitude normalizada")
    np.atleast_1d(ax)[0].legend(loc="upper right")
    fig.tight_layout()
    fig.savefig(caminho, dpi=130)


if __name__ == "__main__":
    raise SystemExit(main())
