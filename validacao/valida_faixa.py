"""
Validação probabilística, gravação a gravação (versão 0.4).

A planta real não dá uma resposta única: a mesma planta, com o mesmo estímulo,
responde diferente a cada vez. Por isso o gêmeo não é julgado por UMA curva, e
sim por um CONJUNTO de gêmeos: cada membro é um indivíduo sorteado (fisiologia,
tecido, frente, ruído de membrana), numa distância eletrodo–estímulo sorteada,
com o ruído e a deriva de medida das gravações reais. Para cada gravação real:

  rho_mediana   ρ de Spearman entre a gravação e a curva mediana do conjunto
  eam_mediana   erro absoluto médio entre as duas (traços normalizados)
  cobertura     fração da janela em que a gravação fica dentro da faixa de
                90 % do conjunto (quantis 5 % e 95 %, ponto a ponto)
  dentro        1 se a cobertura é de pelo menos 90 %
  melhor_rho    ρ do membro do conjunto mais parecido com a gravação
  crps          erro probabilístico contínuo (CRPS) médio na janela: premia ao
                mesmo tempo acertar o centro e ter a largura certa da faixa
  pit_largura, pit_subida   em que percentil do conjunto cai a largura e a
                subida da gravação (num gêmeo bem calibrado, uniformes)

A REFERÊNCIA é o mesmo cálculo com as OUTRAS gravações reais da espécie no
lugar do conjunto de gêmeos (deixa-uma-de-fora): é o melhor que um gêmeo
indistinguível das plantas reais conseguiria.

Dados reais: duplicatas (a mesma resposta marcada duas vezes no mesmo arquivo,
correlação > 0,999 com outra do mesmo arquivo) saem antes de tudo. Divisão fixa
(semente 11), metade calibração e metade teste por espécie.

Uso:  python validacao/valida_faixa.py <real.csv> <real_tracos.npz> <saida_pasta>
      [--membros 40] [--parametros arquivo.json] [--deterministico] [--conjunto teste]
"""
import argparse
import csv
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.signal import butter, filtfilt, lfilter
from scipy.stats import rankdata

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
sys.path.insert(0, RAIZ)
import mede_real as M                                                # noqa: E402
from mede_gemeo import como_o_spikerbox, simula, eletrodo_e_alvo, SPK_PA_HZ  # noqa: E402

PARES = {"Ocimum (manjericão)": "Ocimum", "Mentha (hortelã)": "Mentha",
         "Solanum (tomate)": "Solanum", "Mimosa pudica": "Mimosa",
         "Drosera (orvalhinha)": "Drosera"}
CURTO_LONGO = {v: k for k, v in PARES.items()}
ESPECIES = list(CURTO_LONGO)
T = np.arange(int((M.ANTES + M.DEPOIS) * M.FS)) / M.FS - M.ANTES
JAN = (T >= -1.0) & (T <= 6.0)
# o que não se sabe de cada gravação da Libreria é sorteado em faixas realistas
DIST_MEDIANA_CM, DIST_CV, DIST_MIN, DIST_MAX = 5.0, 0.5, 1.5, 15.0
DERIVA_PADRAO = 0.08          # deriva de medida: fração do pico por √s


# ----------------------------------------------------------------------------
# dados reais
# ----------------------------------------------------------------------------
def carrega_reais(real_csv, real_npz, semente=11):
    """Gravações das 5 espécies sem duplicatas, e a divisão calibração/teste."""
    lin = list(csv.DictReader(open(real_csv, encoding="utf-8")))
    tr = np.load(real_npz)["tracos"]
    manter = []
    for i, l in enumerate(lin):
        if l["especie"] not in ESPECIES or not np.isfinite(tr[i][JAN]).all():
            continue
        dup = False
        for k in manter:
            if lin[k]["arquivo"] == l["arquivo"]:
                a, b = tr[i][JAN], tr[k][JAN]
                if np.corrcoef(a, b)[0, 1] > 0.999:
                    dup = True
                    break
        if not dup:
            manter.append(i)
    rng = np.random.default_rng(semente)
    div = {}
    for e in ESPECIES:
        idx = [i for i in manter if lin[i]["especie"] == e]
        idx = list(rng.permutation(idx))
        h = (len(idx) + 1) // 2
        div[e] = {"calibracao": sorted(int(i) for i in idx[:h]),
                  "teste": sorted(int(i) for i in idx[h:])}
    return lin, tr, div


# ----------------------------------------------------------------------------
# um membro do conjunto
# ----------------------------------------------------------------------------
def ruido_medida(rng, n, alfa):
    """Ruído de medida colorido (potência ~ 1/f^alfa), na banda do tratamento.

    As gravações reais quase não têm energia acima de 1 Hz: o ruído delas é
    lento (eletrodo, metabolismo, deriva). Ruído branco até 5 Hz punha de 10 a
    1000 vezes mais energia acima de 1 Hz que o real e, no alinhamento pelo
    pico, criava uma ponta falsa. Passa pelo passa-altas de 0,072 Hz do
    SpikerBox e pelo passa-baixas de 5 Hz do tratamento, e é normalizado como
    a relação sinal/ruído real é medida: desvio-padrão em janelas de 1 s
    (mede_real.BASE). alfa = 0 é o ruído branco antigo.
    """
    x = rng.standard_normal(n)
    if alfa > 0:
        F = np.fft.rfft(x)
        f = np.fft.rfftfreq(n, 1.0 / M.FS)
        f[0] = f[1]
        x = np.fft.irfft(F * f ** (-alfa / 2.0), n)
        bh, ah = butter(1, SPK_PA_HZ, btype="high", fs=M.FS)
        x = lfilter(bh, ah, x)
    b, a = butter(4, M.CORTE / (M.FS / 2), btype="low")
    x = filtfilt(b, a, x)
    k = int(M.BASE * M.FS)
    m = len(x) // k
    s1 = float(np.mean(np.std(x[:m * k].reshape(m, k), axis=1))) if m else float(np.std(x))
    return x / max(s1, 1e-12)


def membro(tarefa):
    """Um gêmeo: indivíduo, distância, estímulo e ruído de medida sorteados.

    tarefa = (espécie curta, estímulo, semente, prm, variab, snr, deriva)
    Devolve (espécie, estímulo, traço alinhado, subida, largura) ou None.
    """
    esp_c, estimulo, semente, prm, variab, snr, deriva = tarefa[:7]
    v_ap = tarefa[7] if len(tarefa) > 7 else None
    ind = tarefa[8] if len(tarefa) > 8 else semente
    import planta as pl
    import fisiologia as fis
    rng = np.random.default_rng(semente)        # esta execução
    rng_i = np.random.default_rng(ind)          # o indivíduo (planta e eletrodo)
    esp = next(e for e in pl.ESPECIES if e["nome"] == CURTO_LONGO[esp_c])
    dist_cm = float(np.clip(DIST_MEDIANA_CM * np.exp(rng_i.normal(0, np.sqrt(np.log(1 + DIST_CV ** 2)))),
                            DIST_MIN, DIST_MAX))
    arv = pl.gera(semente=int(rng_i.integers(1, 2 ** 31 - 1)), **esp["geo"])
    viz, cent, mapa = arv.grafo_fino(0.01)
    sem_local = int(rng_i.integers(1, 2 ** 31 - 1))
    cv_local = (variab or {}).get("CV_LOCAL", 0.0) if isinstance(variab, dict) else 0.0
    if cv_local > 0:
        # repetição em outro ponto da planta: distância e folha da execução
        from fisiologia import _lognormal
        dist_cm = float(np.clip(dist_cm * _lognormal(rng, cv_local), DIST_MIN, DIST_MAX))
        sem_local = int(rng.integers(1, 2 ** 31 - 1))
    base, alvo, dist_m = eletrodo_e_alvo(arv, viz, cent, mapa, dist_cm, sem_local)
    p = fis.Planta(n=len(cent), vizinhos=viz, pos=cent, v_ap=v_ap or esp["v_ap"],
                   semente=int(rng.integers(1, 2 ** 31 - 1)),
                   semente_individuo=int(rng_i.integers(1, 2 ** 31 - 1)),
                   prm=dict(prm if prm is not None else esp.get("fisiologia", {})),
                   variab=variab)
    pos_s = 22.0 + 1.6 * dist_m / p.v_ap
    tr = simula(p, pl, arv, base, alvo, estimulo, pos=pos_s)
    y = como_o_spikerbox(tr)
    M.JANELA = M.BUSCA = pos_s
    m0 = M.mede(y, 5.0)
    if m0 is None:
        return None
    if snr:
        # ruído de medida com a relação sinal/ruído de uma gravação real da
        # espécie, na mesma banda (passa-baixas de 5 Hz do tratamento) ...
        pico = m0["amplitude_contagens"]
        alfa = variab.get("RUIDO_ALFA", 0.0) if isinstance(variab, dict) else 0.0
        y = y + ruido_medida(rng, len(y), alfa) * pico / snr
        # ... e deriva lenta (eletrodo, metabolismo), que o passa-altas de
        # 0,072 Hz do amplificador deixa passar como no real
        if deriva > 0:
            bw = np.cumsum(rng.standard_normal(len(y))) / np.sqrt(M.FS)
            bh, ah = butter(1, SPK_PA_HZ, btype="high", fs=M.FS)
            y = y + lfilter(bh, ah, bw) * deriva * pico
        m = M.mede(y, 5.0)
        if m is None:
            return None
    else:
        m = m0
    if not np.isfinite(m["alinhado"][JAN]).all():
        return None                      # pico perto da borda: janela incompleta
    return (esp_c, estimulo, m["alinhado"][JAN].astype(np.float32),
            m["subida_10_90_s"], m["largura_meia_s"], ind)


def conjunto(ex, especies, membros, prm_por_especie, variab, snr_por_especie,
             deriva, semente_base=0, v_ap=None, repeticoes=4, medida=None):
    """Roda o conjunto: `membros` gêmeos por espécie e estímulo (chama, toque).

    A Libreria não diz o estímulo da maior parte das gravações; o artigo usa
    chama ou toque nas folhas, então os dois entram em partes iguais.
    """
    # hierárquico: membros/repeticoes plantas, cada uma rodada `repeticoes`
    # vezes (mesmo indivíduo e eletrodo, nova execução)
    # medida: {espécie: {"deriva": x, "alfa": y}} — ruído de medida próprio de
    # cada espécie (cada uma foi gravada em sessões e montagens diferentes)
    tarefas = []
    for k, e in enumerate(especies):
        md = (medida or {}).get(e, {})
        der_e = md.get("deriva", deriva)
        var_e = variab
        if "alfa" in md and isinstance(variab, dict):
            var_e = dict(variab, RUIDO_ALFA=md["alfa"])
        rng = np.random.default_rng(semente_base * 1000 + k)
        snrs = snr_por_especie.get(e) or [None]
        for est in ("chama", "toque"):
            for _ in range(max(1, membros // repeticoes)):
                ind = int(rng.integers(1, 2 ** 31 - 1))
                for _ in range(repeticoes):
                    snr = float(rng.choice(snrs)) if snrs[0] is not None else None
                    tarefas.append((e, est, int(rng.integers(1, 2 ** 31 - 1)),
                                    prm_por_especie.get(e), var_e, snr, der_e,
                                    (v_ap or {}).get(e), ind))
    out = {e: {"tracos": [], "subida": [], "largura": [], "individuo": [], "pedidos": 0}
           for e in especies}
    for t in tarefas:
        out[t[0]]["pedidos"] += 1
    for r in ex.map(membro, tarefas, chunksize=1):
        if r is None:
            continue
        o = out[r[0]]
        o["tracos"].append(r[2]); o["subida"].append(r[3]); o["largura"].append(r[4])
        o["individuo"].append(r[5])
    for e in especies:
        o = out[e]
        o["tracos"] = np.array(o["tracos"], float).reshape(-1, int(JAN.sum()))
        o["subida"] = np.array(o["subida"], float)
        o["largura"] = np.array(o["largura"], float)
        o["individuo"] = np.array(o["individuo"], np.int64)
    return out


def decompoe(valores, grupos):
    """Fração da variância que está DENTRO de cada planta (repetições)."""
    v, g = np.asarray(valores, float), np.asarray(grupos)
    ok = np.isfinite(v)
    v, g = v[ok], g[ok]
    if len(v) < 4:
        return None
    dentro = [np.var(v[g == k], ddof=1) for k in np.unique(g) if (g == k).sum() >= 2]
    if not dentro:
        return None
    return float(np.mean(dentro) / max(np.var(v, ddof=1), 1e-12))


# ----------------------------------------------------------------------------
# medidas
# ----------------------------------------------------------------------------
def _ranks(X):
    R = np.apply_along_axis(rankdata, -1, np.atleast_2d(X))
    R = R - R.mean(-1, keepdims=True)
    return R / np.linalg.norm(R, axis=-1, keepdims=True)


def crps(E, y):
    """CRPS médio na janela de um conjunto E (m × t) contra a gravação y (t)."""
    a = np.mean(np.abs(E - y[None, :]), axis=0)
    Es = np.sort(E, axis=0)
    m = E.shape[0]
    # E|X - X'| / 2 pela forma ordenada: Σ (2i - m - 1) x_(i) / m²
    w = (2 * np.arange(1, m + 1) - m - 1)[:, None]
    b = np.sum(w * Es, axis=0) / (m * m)
    return float(np.mean(a - b))


def medidas(E, sub_E, larg_E, y, sub_y, larg_y):
    med = np.median(E, axis=0)
    q05, q95 = np.quantile(E, [0.05, 0.95], axis=0)
    ry = _ranks(y)[0]
    cob = float(np.mean((y >= q05) & (y <= q95)))
    sub_ok = np.isfinite(sub_E)
    return {
        "rho_mediana": float(ry @ _ranks(med)[0]),
        "eam_mediana": float(np.mean(np.abs(y - med))),
        "cobertura": cob,
        "dentro": float(cob >= 0.9),
        "melhor_rho": float(np.max(_ranks(E) @ ry)),
        "crps": crps(E, y),
        "pit_largura": float(np.mean(larg_E < larg_y)) if np.isfinite(larg_y) else np.nan,
        "pit_subida": float(np.mean(sub_E[sub_ok] < sub_y)) if np.isfinite(sub_y) and sub_ok.any() else np.nan,
    }


def avalia(lin, tr, idx_por_especie, conj, referencia_idx=None):
    """Medidas de cada gravação contra o conjunto da espécie e contra as outras reais."""
    res = {}
    for e, idx in idx_por_especie.items():
        o = conj.get(e)
        linhas = []
        for i in idx:
            y = tr[i][JAN]
            sub_y = float(lin[i]["subida_10_90_s"] or "nan")
            larg_y = float(lin[i]["largura_meia_s"] or "nan")
            g = None
            if o is not None and len(o["tracos"]) >= 5:
                g = medidas(o["tracos"], o["subida"], o["largura"], y, sub_y, larg_y)
            ref = None
            if referencia_idx is not None:
                outros = [k for k in referencia_idx[e] if k != i]
                if len(outros) >= 3:
                    R = np.array([tr[k][JAN] for k in outros])
                    rs = np.array([float(lin[k]["subida_10_90_s"] or "nan") for k in outros])
                    rl = np.array([float(lin[k]["largura_meia_s"] or "nan") for k in outros])
                    ref = medidas(R, rs, rl, y, sub_y, larg_y)
            linhas.append({"indice": int(i), "arquivo": lin[i]["arquivo"],
                           "evento": lin[i]["evento"], "gemeo": g, "referencia": ref})
        res[e] = linhas
    return res


def resume(res):
    """Média ± desvio e IC de 95 % (reamostragem) de cada medida, por espécie e geral."""
    chaves = ["rho_mediana", "eam_mediana", "cobertura", "dentro", "melhor_rho", "crps"]
    rng = np.random.default_rng(0)

    def bloco(linhas, lado):
        out = {}
        for c in chaves:
            v = np.array([l[lado][c] for l in linhas if l[lado] is not None], float)
            v = v[np.isfinite(v)]
            if len(v) == 0:
                continue
            bs = [np.mean(rng.choice(v, len(v))) for _ in range(2000)]
            out[c] = {"media": float(np.mean(v)), "desvio": float(np.std(v)),
                      "ic95": [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
                      "n": int(len(v))}
        for c in ("pit_largura", "pit_subida"):
            v = np.array([l[lado][c] for l in linhas if l[lado] is not None], float)
            v = v[np.isfinite(v)]
            if len(v):
                # uniforme = bem calibrado: fração nos terços extremos ~ 2/3
                out[c] = {"media": float(np.mean(v)),
                          "fora_5_95": float(np.mean((v < 0.05) | (v > 0.95))), "n": int(len(v))}
        return out

    tudo = [l for e in res for l in res[e]]
    return {"geral": {"gemeo": bloco(tudo, "gemeo"), "referencia": bloco(tudo, "referencia")},
            **{e: {"gemeo": bloco(res[e], "gemeo"), "referencia": bloco(res[e], "referencia")}
               for e in res}}


def snr_reais(lin, idx_por_especie):
    out = {}
    for e, idx in idx_por_especie.items():
        v = [float(lin[i]["snr"]) for i in idx if lin[i]["snr"]]
        out[e] = [x for x in v if np.isfinite(x) and x > 0]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("real_csv"); ap.add_argument("real_npz"); ap.add_argument("saida")
    ap.add_argument("--membros", type=int, default=40)
    ap.add_argument("--parametros", help="JSON com {'variab': {...}, 'prm': {esp: {...}}, 'deriva': x}")
    ap.add_argument("--deterministico", action="store_true",
                    help="fisiologia sem variabilidade (como a 0.3): só planta e distância mudam")
    ap.add_argument("--sem-ruido-medida", action="store_true")
    ap.add_argument("--conjunto", default="teste", choices=["teste", "calibracao", "todos"])
    ap.add_argument("--processos", type=int, default=0)
    ap.add_argument("--semente", type=int, default=500)
    a = ap.parse_args()
    os.makedirs(a.saida, exist_ok=True)
    lin, tr, div = carrega_reais(a.real_csv, a.real_npz)
    json.dump(div, open(os.path.join(a.saida, "divisao.json"), "w"), indent=1)
    if a.conjunto == "todos":
        idx = {e: div[e]["calibracao"] + div[e]["teste"] for e in ESPECIES}
    else:
        idx = {e: div[e][a.conjunto] for e in ESPECIES}
    cfg = json.load(open(a.parametros, encoding="utf-8")) if a.parametros else {}
    variab = None if a.deterministico else cfg.get("variab", True)
    prm = cfg.get("prm", {})
    deriva = 0.0 if a.sem_ruido_medida else cfg.get("deriva", DERIVA_PADRAO)
    snr = {} if a.sem_ruido_medida else snr_reais(lin, {e: div[e]["calibracao"] for e in ESPECIES})
    t0 = time.time()
    with ProcessPoolExecutor(a.processos or max(1, (os.cpu_count() or 4) - 2)) as ex:
        conj = conjunto(ex, ESPECIES, a.membros, prm, variab, snr, deriva, a.semente,
                       v_ap=cfg.get("v_ap"), medida=cfg.get("medida"))
    print("conjunto: %.0f s; respostas por espécie: %s" % (
        time.time() - t0, {e: "%d/%d" % (len(conj[e]["tracos"]), conj[e]["pedidos"]) for e in ESPECIES}),
        flush=True)
    todos = {e: div[e]["calibracao"] + div[e]["teste"] for e in ESPECIES}
    res = avalia(lin, tr, idx, conj, referencia_idx=todos)
    rs = resume(res)
    np.savez_compressed(os.path.join(a.saida, "conjunto.npz"),
                        **{"%s_%s" % (e, k): conj[e][k] for e in ESPECIES
                           for k in ("tracos", "subida", "largura", "individuo")})
    var_dentro = {e: {c: decompoe(conj[e][c], conj[e]["individuo"])
                      for c in ("largura", "subida")} for e in ESPECIES}
    print("fração da variância dentro da mesma planta (gêmeo):", var_dentro)
    json.dump({"config": {"membros": a.membros, "variab": variab, "deriva": deriva,
                          "conjunto": a.conjunto, "parametros": a.parametros},
               "resumo": rs, "variancia_dentro_da_planta": var_dentro,
               "por_gravacao": res},
              open(os.path.join(a.saida, "faixa.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    imprime(rs)
    return 0


def imprime(rs):
    print("%-8s %-10s %7s %7s %7s %7s %7s %7s %7s" % ("espécie", "", "ρ_med", "EAM", "cobert",
                                                    "dentro", "melhorρ", "CRPS", "PITfora"))
    for e in ["geral"] + ESPECIES:
        for lado in ("gemeo", "referencia"):
            b = rs[e][lado]
            if not b:
                continue
            f = lambda c: b[c]["media"] if c in b else float("nan")   # noqa: E731
            pf = np.nanmean([b[c]["fora_5_95"] for c in ("pit_largura", "pit_subida") if c in b] or [np.nan])
            print("%-8s %-10s %7.3f %7.3f %7.3f %7.3f %7.3f %7.3f %7.3f" % (
                e, lado, f("rho_mediana"), f("eam_mediana"), f("cobertura"), f("dentro"),
                f("melhor_rho"), f("crps"), pf))


if __name__ == "__main__":
    raise SystemExit(main())
