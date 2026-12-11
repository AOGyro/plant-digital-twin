"""
Calibração probabilística (versão 0.4): ajusta a variabilidade e a média de cada
espécie para o CONJUNTO de gêmeos reproduzir a faixa de respostas reais.

Objetivo: CRPS médio (valida_faixa.crps) nas gravações de CALIBRAÇÃO, média
das espécies; menor é melhor. O CRPS é uma regra de pontuação própria: só é
mínimo quando a distribuição do gêmeo é a das plantas reais, então não
compensa nem estreitar a faixa demais (gravações caem fora) nem alargá-la
demais (qualquer coisa cabe).

Restrição da variância (v0.4b): nas plantas reais identificadas na Libreria
(Ocimum e Solanum, PlantID), ~80 % da variância da largura e da subida está
DENTRO da mesma planta (repetições), não entre plantas. O objetivo soma
LAMBDA_VAR × média de (fração_gêmeo − ALVO_DENTRO)², para o conjunto acertar
a faixa pelo caminho certo (variação de execução, não só de indivíduo).

Números aleatórios comuns: todas as avaliações usam as mesmas sementes, para
a diferença entre dois candidatos ser do parâmetro e não do sorteio. (Na
geração de dados as sementes são novas a cada ensaio.)

Parâmetros buscados, por nome:
  variab.<CHAVE>   variabilidade (fisiologia.VARIAB_PADRAO), comum às espécies
  deriva           deriva de medida
  prm.<CHAVE>      média da espécie (só com --especie)

Uso:
  python validacao/calibra_faixa.py <real.csv> <real_tracos.npz> <saida>
         [--especie Mimosa] [--busca variab.CV_TECIDO,prm.T_RECRUTA,...]
         [--inicio config.json] [--membros 24] [--fatores 0.5,2] [--rodadas 2]
"""
import argparse
import copy
import csv
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.dirname(AQUI))
import valida_faixa as V    # noqa: E402

BUSCA_GLOBAL = ["variab.CV_INDIVIDUO", "variab.CV_ESTADO", "variab.CV_ESTIMULO",
                "variab.CV_LOCAL", "variab.CV_RECRUTA", "variab.RUIDO_MV",
                "variab.CV_TECIDO", "variab.CV_ARESTA", "variab.CV_VEL",
                "variab.CV_ELETRODO", "variab.ASSIMETRIA", "deriva"]
ALVO_DENTRO = 0.8
LAMBDA_VAR = 0.25
LIMITES = {"variab.ASSIMETRIA": (0.0, 1.0), "variab.CELULAS": (1, 64)}
BUSCA_ESPECIE = ["prm.T_RECRUTA", "prm.TAU_HCA_FECHA", "prm.TAU_N", "prm.VISTA_FATOR",
                 "prm.TAU_CA", "prm.VP_BOMBA", "prm.LAM_ELETRODO", "prm.G_ACOPL", "v_ap",
                 "medida.deriva", "medida.alfa"]


def le(cfg, nome, esp):
    if nome == "deriva":
        return cfg["deriva"]
    if nome == "v_ap":
        return cfg["v_ap"][esp]
    grupo, k = nome.split(".", 1)
    if grupo == "medida":
        return cfg["medida"][esp][k]
    return cfg["variab"][k] if grupo == "variab" else cfg["prm"][esp][k]


def escreve(cfg, nome, esp, valor):
    if nome in LIMITES:
        lo, hi = LIMITES[nome]
        valor = min(max(valor, lo), hi)
    if nome == "deriva":
        cfg["deriva"] = valor
    elif nome == "v_ap":
        cfg["v_ap"][esp] = valor
    else:
        grupo, k = nome.split(".", 1)
        if grupo == "medida":
            cfg["medida"][esp][k] = valor
        elif grupo == "variab":
            cfg["variab"][k] = valor
        else:
            cfg["prm"][esp][k] = valor


def config_inicial(inicio):
    import planta as pl
    import fisiologia as fis
    cfg = {"variab": dict(fis.VARIAB_PADRAO), "deriva": V.DERIVA_PADRAO,
           "prm": {}, "v_ap": {}}
    for e in pl.ESPECIES:
        c = V.PARES.get(e["nome"])
        if c:
            p = fis.parametros_padrao()
            p["G_ACOPL"] = fis.Planta.__dataclass_fields__["g_acopl"].default
            p.update(e.get("fisiologia", {}))
            cfg["prm"][c] = p
            cfg["v_ap"][c] = e["v_ap"]
    if inicio:
        dado = json.load(open(inicio, encoding="utf-8"))
        dado = dado.get("config", dado)
        cfg["variab"].update(dado.get("variab", {}))
        cfg["deriva"] = dado.get("deriva", cfg["deriva"])
        for e, p in dado.get("prm", {}).items():
            cfg["prm"].setdefault(e, {}).update(p)
        cfg["v_ap"].update(dado.get("v_ap", {}))
        for e, m in dado.get("medida", {}).items():
            cfg.setdefault("medida", {}).setdefault(e, {}).update(m)
    cfg.setdefault("medida", {})
    for e in cfg["prm"]:
        m = cfg["medida"].setdefault(e, {})
        m.setdefault("deriva", cfg["deriva"])
        m.setdefault("alfa", cfg["variab"].get("RUIDO_ALFA", 0.0))
    return cfg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("real_csv"); ap.add_argument("real_npz"); ap.add_argument("saida")
    ap.add_argument("--especie")
    ap.add_argument("--busca")
    ap.add_argument("--inicio")
    ap.add_argument("--membros", type=int, default=24)
    ap.add_argument("--fatores", default="0.5,2.0;0.7,1.4",
                    help="fatores por rodada, rodadas separadas por ';' (a última se repete)")
    ap.add_argument("--lambda-var", type=float, default=LAMBDA_VAR)
    ap.add_argument("--lambda-cob", type=float, default=0.0,
                    help="peso do desvio quadrático da cobertura média em relação a --alvo-cob")
    ap.add_argument("--alvo-cob", type=float, default=0.80)
    ap.add_argument("--fixa", default="", help="chave=valor,... aplicados ao início")
    ap.add_argument("--rodadas", type=int, default=2)
    ap.add_argument("--processos", type=int, default=0)
    ap.add_argument("--semente", type=int, default=77)
    a = ap.parse_args()
    os.makedirs(a.saida, exist_ok=True)
    fatores_r = [[float(x) for x in r.split(",")] for r in a.fatores.split(";")]
    busca = a.busca.split(",") if a.busca else (BUSCA_ESPECIE if a.especie else BUSCA_GLOBAL)
    especies = [a.especie] if a.especie else V.ESPECIES

    lin, tr, div = V.carrega_reais(a.real_csv, a.real_npz)
    cal = {e: div[e]["calibracao"] for e in especies}
    snr = V.snr_reais(lin, {e: div[e]["calibracao"] for e in especies})
    cfg = config_inicial(a.inicio)
    for par in filter(None, a.fixa.split(",")):
        k, v = par.split("=")
        escreve(cfg, k, a.especie, float(v))
    reg = open(os.path.join(a.saida, "registro.csv"), "w", newline="", encoding="utf-8")
    w = csv.writer(reg)
    w.writerow(["avaliacao", "segundos", "objetivo", "crps"] + especies
               + ["dentro_" + e for e in especies] + ["cobertura", "rho_mediana"] + busca)
    n_av, t0 = [0], time.time()

    with ProcessPoolExecutor(a.processos or max(1, (os.cpu_count() or 4) - 2)) as ex:
        def avalia(c):
            # a velocidade de condução da espécie entra pela planta.ESPECIES:
            # o membro lê esp["v_ap"]; aqui ela vai como fator no prm
            prm = {e: dict(c["prm"][e]) for e in especies}
            conj = V.conjunto(ex, especies, a.membros, prm, c["variab"], snr, c["deriva"],
                              a.semente, v_ap={e: c["v_ap"][e] for e in especies},
                              medida={e: c["medida"][e] for e in especies})
            res = V.avalia(lin, tr, cal, conj)
            por = {}
            cob, rho = [], []
            for e in especies:
                v = [l["gemeo"]["crps"] for l in res[e] if l["gemeo"]]
                por[e] = float(np.mean(v)) if v else 9.0
                cob += [l["gemeo"]["cobertura"] for l in res[e] if l["gemeo"]]
                rho += [l["gemeo"]["rho_mediana"] for l in res[e] if l["gemeo"]]
            s_crps = float(np.mean(list(por.values())))
            dentro, pen = {}, []
            for e in especies:
                o = conj[e]
                fr = [V.decompoe(o[c], o["individuo"]) for c in ("largura", "subida")]
                fr = [min(f, 1.5) if f is not None else ALVO_DENTRO for f in fr]
                dentro[e] = fr
                pen += [(f - ALVO_DENTRO) ** 2 for f in fr]
            s = s_crps + a.lambda_var * float(np.mean(pen))
            if a.lambda_cob > 0 and cob:
                s += a.lambda_cob * (float(np.mean(cob)) - a.alvo_cob) ** 2
            n_av[0] += 1
            w.writerow([n_av[0], round(time.time() - t0), round(s, 5), round(s_crps, 5)]
                       + [round(por[e], 5) for e in especies]
                       + ["%.2f/%.2f" % tuple(dentro[e]) for e in especies]
                       + [round(float(np.mean(cob)), 4), round(float(np.mean(rho)), 4)]
                       + [le(c, k, a.especie) for k in busca])
            reg.flush()
            por = dict(por, _crps=s_crps, _dentro=dentro)
            return s, por

        melhor, por = avalia(cfg)
        inicio = melhor
        print("início: objetivo %.4f %s" % (melhor, por), flush=True)
        for rodada in range(a.rodadas):
            mudou = False
            fatores = fatores_r[min(rodada, len(fatores_r) - 1)]
            for k in busca:
                base_v = le(cfg, k, a.especie)
                for f in fatores:
                    cand = copy.deepcopy(cfg)
                    escreve(cand, k, a.especie, base_v * f)
                    s, por_c = avalia(cand)
                    if s < melhor - 0.002:
                        melhor, cfg, por, mudou = s, cand, por_c, True
                print("  rodada %d  %-24s -> %-10.4g objetivo %.4f CRPS %.4f dentro %s (%.0f s)"
                      % (rodada + 1, k, le(cfg, k, a.especie), melhor, por["_crps"],
                         por["_dentro"], time.time() - t0), flush=True)
            if not mudou and rodada >= len(fatores_r) - 1:
                break
    reg.close()
    out = {"objetivo_inicial": inicio, "objetivo_final": melhor, "por_especie": por,
           "avaliacoes": n_av[0], "especie": a.especie, "membros": a.membros,
           "config": {"variab": cfg["variab"], "deriva": cfg["deriva"],
                      "prm": {e: cfg["prm"][e] for e in especies},
                      "v_ap": {e: cfg["v_ap"][e] for e in especies},
                      "medida": {e: cfg["medida"][e] for e in especies}}}
    json.dump(out, open(os.path.join(a.saida, "calibrado.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
