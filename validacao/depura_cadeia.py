"""
Depuração etapa a etapa do gêmeo, contra um MAPA TEÓRICO do que cada etapa
deveria produzir. Serve para achar ONDE o traço simulado se afasta do real.

Cadeia, na ordem em que o sinal é produzido:
  E1 repouso          nó estimulado antes do estímulo
  E2 excitação        nó estimulado logo depois do estímulo
  E3 duração do AP    largura a meia altura do Em do nó estimulado
  E4 repolarização    o nó volta ao repouso?
  E5 propagação       a frente chega ao nó do eletrodo no tempo d / v_ap?
  E6 AP sob o eletrodo largura do Em do nó do eletrodo
  E7 eletrodo bruto   soma ponderada dos nós (potencial_extracelular)
  E8 SpikerBox        filtro do amplificador (0,07 a 8,8 Hz, BACKYARD BRAINS)
  E9 análise          500 Hz, passa-baixas 5 Hz, alinhado ao pico: o que é
                      comparado com as gravações (mede_real.mede)

Para cada etapa o roteiro imprime as variáveis internas (lidas do gancho
`Planta.depura`, que grava canais, Ca²⁺, VP, condutâncias e Em a cada passo)
em instantes fixos, e confere as medidas contra a faixa esperada. A primeira
etapa FORA da faixa é onde procurar o defeito.

Uso:  python validacao/depura_cadeia.py [especie|todas] [chama|toque|ambos]
                                        [--dist 3] [--semente 200] [--sem-spikerbox]
Saída: tabela no terminal e validacao/depuracao/<esp>_<estimulo>.json + .npz
"""
import argparse
import csv
import json
import os
import sys

import numpy as np
from scipy.signal import butter, filtfilt, lfilter, resample_poly

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
sys.path.insert(0, RAIZ)
import fisiologia as fis                # noqa: E402
import mede_real as M                   # noqa: E402
import planta as pl                     # noqa: E402
from mede_gemeo import eletrodo_e_alvo  # noqa: E402

NOMES = {"Ocimum": "Ocimum (manjericão)", "Mentha": "Mentha (hortelã)",
         "Solanum": "Solanum (tomate)", "Mimosa": "Mimosa pudica",
         "Drosera": "Drosera (orvalhinha)"}
INSTANTES = (-1.0, 0.1, 0.5, 1.0, 2.0, 3.0, 5.0, 8.0, 12.0, 20.0, 30.0)
PRE, POS = 5.0, 40.0
FS_SIM = 1000.0
# Plant SpikerBox: "Frequency range 0.07Hz-8.8Hz", ganho 72x
# (docs.backyardbrains.com/plant/plant-spikerbox). A ordem dos filtros não é
# publicada na página; aqui, primeira ordem (RC), causal como o hardware.
SPK_PA, SPK_PB = 0.07, 8.8


# ---------------------------------------------------------------------------
# o que é medido no real, para o mapa teórico das etapas E8 e E9
# ---------------------------------------------------------------------------
def referencia_real(esp):
    linhas = [l for l in csv.DictReader(open(os.path.join(AQUI, "dados_reais", "real.csv"),
                                             encoding="utf-8")) if l["especie"] == esp]

    def q(c):
        v = np.array([float(l[c]) for l in linhas if l[c] not in ("", "nan")])
        return [float(np.percentile(v, 25)), float(np.median(v)), float(np.percentile(v, 75))]
    d = np.load(os.path.join(AQUI, "dados_reais", "real_tracos.npz"), allow_pickle=True)
    tr = d["tracos"][d["especie"] == esp]
    t = np.arange(tr.shape[1]) / M.FS - M.ANTES
    k6 = int(np.argmin(np.abs(t - 6.0)))
    v6 = tr[:, k6][np.isfinite(tr[:, k6])]
    mn = np.nanmin(tr[:, (t > 0) & (t < 12)], axis=1)
    return {"n": len(linhas), "largura": q("largura_meia_s"), "subida": q("subida_10_90_s"),
            "queda50": q("queda_50_s"),
            "resto_6s": [float(np.percentile(v6, 25)), float(np.median(v6)),
                         float(np.percentile(v6, 75))],
            "minimo_pos_pico": [float(np.nanpercentile(mn, 25)), float(np.nanmedian(mn)),
                                float(np.nanpercentile(mn, 75))]}


def mapa_teorico(esp, estimulo, dist_m, v_ap, ref):
    """Faixa esperada de cada medida: (mín, máx, justificativa)."""
    lr = ref["largura"]
    return {
        "E1_Em_repouso_mV": (-200.0, -120.0, "células de planta superior; Sukhov et al. 2011 ~-160"),
        "E1_Ca_repouso_uM": (0.05, 0.2, "Ca citosólico de repouso ~0,1 µM"),
        "E1_inib_bomba": (0.9, 1.0, "bomba plena em repouso"),
        "E2_Em_max_mV": (-40.0, 20.0, "precisa cruzar o limiar (-40 mV) e não passar de E_Ca"),
        "E2_amplitude_AP_mV": (50.0, 150.0, "AP vegetal: dezenas a ~150 mV"),
        "E2_Ca_pico_uM": (0.5, 10.0, "Ca sobe a µM no AP (Sukhov 2011)"),
        "E3_largura_Em_alvo_s": (0.3, lr[1] * 1.2,
                                 "o eletrodo só alarga: o AP da membrana não pode ser mais "
                                 "largo que a mediana real no eletrodo (%.1f s)" % lr[1]),
        "E4_Em_20s_acima_repouso_mV": ((0.0, 15.0, "toque: volta ao repouso") if estimulo == "toque"
                                       else (0.0, 80.0, "chama: o VP mantém despolarização por "
                                             "minutos na membrana (é fisiológico)")),
        "E5_atraso_sobre_previsto": (0.7, 1.6, "chegada ≈ distância / v_ap (%.0f mm/s)" % (v_ap * 1000)),
        "E6_largura_Em_eletrodo_s": (0.3, lr[1] * 1.2, "mesmo critério de E3, no nó do eletrodo"),
        "E7_largura_bruto_s": (0.3, lr[2] * 1.5, "antes do amplificador; ainda pode ser um "
                               "pouco mais largo que o real"),
        "E8_resto_6s_spikerbox": (ref["resto_6s"][0] - 0.1, ref["resto_6s"][2] + 0.1,
                                  "fração do pico 6 s depois dele, quartis reais"),
        "E9_largura_s": (lr[0], lr[2], "quartis reais da largura a meia altura"),
        "E9_subida_10_90_s": (ref["subida"][0], ref["subida"][2], "quartis reais da subida"),
        "E9_resto_6s": (ref["resto_6s"][0], ref["resto_6s"][2], "quartis reais do resto em +6 s"),
    }


# ---------------------------------------------------------------------------
def largura(t, y, t_min=0.0):
    """Largura a meia altura do maior pulso depois de t_min (s)."""
    y = y - np.median(y[t < 0]) if (t < 0).any() else y
    ok = t >= t_min
    k = int(np.argmax(np.where(ok, y, -np.inf)))
    if y[k] <= 0:
        return float("nan"), k
    meia = y[k] / 2
    a = k
    while a > 0 and y[a] > meia:
        a -= 1
    b = k
    while b < len(y) - 1 and y[b] > meia:
        b += 1
    return float(t[b] - t[a]), k


def spikerbox(y, fs=FS_SIM):
    """O mesmo amplificador usado na validação (mede_gemeo)."""
    from mede_gemeo import amplificador_spikerbox
    return amplificador_spikerbox(y, fs)


def analise(y_1k):
    """O mesmo tratamento das gravações (mede_gemeo.como_o_spikerbox)."""
    y = resample_poly(y_1k, 1, 2)
    b, a = butter(4, M.CORTE / (M.FS / 2), btype="low")
    return filtfilt(b, a, y)


def roda(esp_c, estimulo, dist_cm, semente, com_spk=True):
    esp = next(e for e in pl.ESPECIES if e["nome"] == NOMES[esp_c])
    arv = pl.gera(semente=semente, **esp["geo"])
    viz, cent, mapa = arv.grafo_fino(0.01)
    el, alvo, dist_m = eletrodo_e_alvo(arv, viz, cent, mapa, dist_cm, semente)
    p = fis.Planta(n=len(cent), vizinhos=viz, pos=cent, v_ap=esp["v_ap"], semente=semente,
                   prm=dict(esp.get("fisiologia") or {}), depura=[alvo, el])
    n = int((PRE + POS) * FS_SIM)
    t = np.arange(n) / FS_SIM - PRE
    reg = {}
    bruto = np.empty(n)
    for i in range(n):
        if i == int(PRE * FS_SIM):
            if estimulo == "chama":
                p.estimulo_termico(alvo, delta=28.0)
            else:
                p.estimulo_mecanico(alvo, forca=1.0)
        p.passo(1.0)
        for k, v in p.dbg.items():
            if k != "t_ms":
                reg.setdefault(k, np.empty((n, 2)))[i] = v
        bruto[i] = p.potencial_extracelular(el)
    return t, reg, bruto, el, alvo, dist_m, esp, p


def imprime_variaveis(t, reg, rot, col):
    nomes = ("Em", "m", "hca", "nk", "ca", "vp", "mec", "p_cl", "inib_bomba", "g_k", "g_ca",
             "g_cl", "g_p")
    print("    %-7s" % "t(s)" + "".join("%10s" % c for c in nomes))
    for ti in INSTANTES:
        k = int(np.argmin(np.abs(t - ti)))
        print("    %-7.1f" % ti + "".join("%10.3g" % reg[c][k, col] for c in nomes))


def avalia(esp_c, estimulo, dist_cm=3.0, semente=200, com_spk=True, saida=None):
    t, reg, bruto, el, alvo, dist_m, esp, p = roda(esp_c, estimulo, dist_cm, semente)
    ref = referencia_real(esp_c)
    mapa = mapa_teorico(esp_c, estimulo, dist_m, esp["v_ap"], ref)
    pre = t < 0
    med = {}
    # E1
    em_alvo, em_el = reg["Em"][:, 0], reg["Em"][:, 1]
    rep = float(np.mean(em_alvo[pre]))
    med["E1_Em_repouso_mV"] = rep
    med["E1_Ca_repouso_uM"] = float(np.mean(reg["ca"][pre, 0]))
    med["E1_inib_bomba"] = float(np.mean(reg["inib_bomba"][pre, 0]))
    # E2
    jan = (t >= 0) & (t <= 5)
    med["E2_Em_max_mV"] = float(em_alvo[jan].max())
    med["E2_amplitude_AP_mV"] = float(em_alvo[jan].max() - rep)
    med["E2_Ca_pico_uM"] = float(reg["ca"][jan, 0].max())
    # E3, E4
    med["E3_largura_Em_alvo_s"] = largura(t, em_alvo)[0]
    k20 = int(np.argmin(np.abs(t - 20.0)))
    med["E4_Em_20s_acima_repouso_mV"] = float(em_alvo[k20] - rep)
    # E5: chegada = primeiro instante em que o Em do nó do eletrodo cruza o limiar
    cruz = np.where((em_el > fis.LIMIAR_DISPARO) & (t > 0))[0]
    previsto = dist_m / esp["v_ap"]
    med["E5_atraso_sobre_previsto"] = (float(t[cruz[0]]) / previsto) if len(cruz) else float("nan")
    # E6, E7
    med["E6_largura_Em_eletrodo_s"] = largura(t, em_el)[0]
    med["E7_largura_bruto_s"] = largura(t, bruto)[0]
    # E8: amplificador
    y8 = spikerbox(bruto) if com_spk else bruto - bruto[0]
    l8, k8 = largura(t, y8)
    pico8 = y8[k8] - np.median(y8[pre])
    k8_6 = min(len(y8) - 1, k8 + int(6 * FS_SIM))
    med["E8_resto_6s_spikerbox"] = float((y8[k8_6] - np.median(y8[pre])) / pico8)
    # E9: análise idêntica à das gravações
    y9 = analise(y8)
    M.JANELA = M.BUSCA = POS - 1.0
    m = M.mede(y9, PRE)
    if m is None:
        med.update({"E9_largura_s": float("nan"), "E9_subida_10_90_s": float("nan"),
                    "E9_resto_6s": float("nan")})
    else:
        ta = np.arange(len(m["alinhado"])) / M.FS - M.ANTES
        med["E9_largura_s"] = float(m["largura_meia_s"])
        med["E9_subida_10_90_s"] = float(m["subida_10_90_s"])
        med["E9_resto_6s"] = float(m["alinhado"][int(np.argmin(np.abs(ta - 6.0)))])

    print("\n" + "=" * 100)
    print("%s, %s, semente %d: estímulo no nó %d (folha), eletrodo no nó %d, %.1f cm pelo tecido"
          % (esp_c, estimulo, semente, alvo, el, dist_m * 100))
    print("  variáveis do nó ESTIMULADO:")
    imprime_variaveis(t, reg, "alvo", 0)
    print("  variáveis do nó do ELETRODO:")
    imprime_variaveis(t, reg, "eletrodo", 1)
    print("  sinal:   %-7s%12s%12s%12s" % ("t(s)", "bruto mV", "spikerbox", "análise"))
    t9 = np.arange(len(y9)) / M.FS - PRE
    for ti in INSTANTES:
        k = int(np.argmin(np.abs(t - ti)))
        k9 = int(np.argmin(np.abs(t9 - ti)))
        print("           %-7.1f%12.4g%12.4g%12.4g" % (ti, bruto[k], y8[k], y9[k9]))
    print("  comparação com o mapa teórico:")
    primeiro = None
    linhas = []
    for c, (lo, hi, why) in mapa.items():
        v = med.get(c, float("nan"))
        ok = np.isfinite(v) and lo <= v <= hi
        if not ok and primeiro is None:
            primeiro = c
        linhas.append({"etapa": c, "medido": v, "min": lo, "max": hi, "ok": bool(ok),
                       "por_que": why})
        print("    %-30s %9.3g   esperado %8.3g a %-8.3g %-5s %s"
              % (c, v, lo, hi, "ok" if ok else "FORA", why))
    print("  primeira etapa fora do esperado: %s" % (primeiro or "nenhuma"))
    if saida:
        os.makedirs(saida, exist_ok=True)
        base = os.path.join(saida, "%s_%s" % (esp_c, estimulo))
        json.dump({"especie": esp_c, "estimulo": estimulo, "semente": semente,
                   "dist_cm": dist_m * 100, "referencia_real": ref, "comparacao": linhas,
                   "primeira_fora": primeiro, "spikerbox": com_spk},
                  open(base + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        np.savez_compressed(base + ".npz", t=t, bruto=bruto, spikerbox=y8, analise=y9,
                            **{k + "_alvo": v[:, 0] for k, v in reg.items()},
                            **{k + "_eletrodo": v[:, 1] for k, v in reg.items()})
    return linhas, primeiro


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("especie", nargs="?", default="todas")
    ap.add_argument("estimulo", nargs="?", default="ambos")
    ap.add_argument("--dist", type=float, default=3.0)
    ap.add_argument("--semente", type=int, default=200)
    ap.add_argument("--sem-spikerbox", action="store_true")
    ap.add_argument("--saida", default=os.path.join(AQUI, "depuracao"))
    a = ap.parse_args()
    esps = list(NOMES) if a.especie == "todas" else [a.especie]
    ests = ["chama", "toque"] if a.estimulo == "ambos" else [a.estimulo]
    resumo = []
    for e in esps:
        for s in ests:
            _, primeiro = avalia(e, s, a.dist, a.semente, not a.sem_spikerbox, a.saida)
            resumo.append((e, s, primeiro))
    print("\nRESUMO: primeira etapa fora do esperado")
    for e, s, p in resumo:
        print("  %-8s %-6s %s" % (e, s, p or "nenhuma"))


if __name__ == "__main__":
    main()
