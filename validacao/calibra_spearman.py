"""
Calibra o gêmeo para maximizar a correlação de Spearman com as gravações reais.

Método (para não "decorar" os dados):
* As respostas reais das 5 espécies em comum com a Libreria são divididas,
  com sorteio fixo, em CALIBRAÇÃO (poucas por espécie) e TESTE (o resto).
  Só a calibração é usada aqui. O teste fica guardado para a avaliação final
  (correlacao.py com --divisao), que é o número que vale.
* Objetivo: média, sobre as espécies, da mediana de (ρ de Spearman − erro
  absoluto médio) entre cada gravação de calibração e a curva média do gêmeo
  da mesma espécie, na janela
  de −1 a +6 s em torno do pico (traços alinhados ao pico e normalizados).
* Busca por coordenadas: um parâmetro por vez, multiplicado por fatores; fica
  o melhor e passa ao próximo; repete enquanto melhorar. Cada avaliação roda o
  gêmeo de verdade (fisiologia + eletrodo + o mesmo tratamento do SpikerBox).
  Tudo vai para um registro CSV (cada avaliação, cada parâmetro, cada ρ).

Uso:
  python validacao/calibra_spearman.py <real.csv> <real_tracos.npz> <saida_pasta>
         [--por-especie 3] [--rodadas 2]
"""
import argparse
import csv
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.stats import spearmanr

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
sys.path.insert(0, RAIZ)
import mede_real as M                      # noqa: E402
from mede_gemeo import como_o_spikerbox, simula, eletrodo_e_alvo   # noqa: E402

PARES = {"Ocimum (manjericão)": "Ocimum", "Mentha (hortelã)": "Mentha",
         "Solanum (tomate)": "Solanum", "Mimosa pudica": "Mimosa",
         "Drosera (orvalhinha)": "Drosera"}
# o artigo estimula com chama ou toque nas folhas (MADARIAGA et al., 2024)
ESTIMULOS = ("chama", "toque")
T = np.arange(int((M.ANTES + M.DEPOIS) * M.FS)) / M.FS - M.ANTES
JAN = (T >= -1.0) & (T <= 6.0)

# parâmetros calibráveis. Biológicos: inibição da bomba pelo VP, subida e
# queda do VP, inativação do Ca²⁺, canal de K⁺, remoção do Ca²⁺, rampa de
# recrutamento. Elétricos: janela de leitura do eletrodo, alcance do eletrodo
# e acoplamento elétrico entre células vizinhas.
PARAMS = ["VP_BOMBA", "TAU_VP_SOBE", "TAU_VP_CAI", "TAU_HCA_FECHA", "TAU_N",
          "TAU_CA", "T_RECRUTA", "VISTA_FATOR", "LAM_ELETRODO", "G_ACOPL"]
# RECRUTA_TOTAL saiu da busca: abaixo do padrão a frente deixa de recrutar o
# nó seguinte e o AP para de se propagar (depura_cadeia.py, etapa E5, Mimosa
# com 1,04), o que não é fisiológico: o AP é tudo ou nada
# rodada global antiga usava "lam" para o alcance do eletrodo
APELIDOS = {"lam": "LAM_ELETRODO"}
FATORES = (0.4, 0.65, 1.5, 2.5)


def divide(real_csv, real_npz, por_especie, semente=7, dobras=0, dobra=0):
    """Divisão fixa calibração/teste. Devolve {especie: (cal, teste)}.

    Com dobras > 1 (validação cruzada): a mesma permutação de cada espécie é
    cortada em `dobras` partes; a parte `dobra` é o teste e o resto calibra.
    """
    linhas = list(csv.DictReader(open(real_csv, encoding="utf-8")))
    z = np.load(real_npz)
    por = {}
    for i, l in enumerate(linhas):
        if l["especie"] in PARES.values():
            por.setdefault(l["especie"], []).append(i)
    rng = np.random.default_rng(semente)
    div = {}
    for esp, idx in sorted(por.items()):
        idx = list(rng.permutation(idx))
        if dobras > 1:
            te = idx[dobra::dobras]
            div[esp] = (sorted(int(i) for i in idx if i not in te),
                        sorted(int(i) for i in te))
            continue
        div[esp] = (sorted(int(i) for i in idx[:por_especie]),
                    sorted(int(i) for i in idx[por_especie:]))
    return div, z["tracos"], linhas


def aplica(params):
    import fisiologia as fis
    for k, v in params.items():
        if k == "lam":
            d = list(fis.Planta.potencial_extracelular.__defaults__)
            d[1] = v
            fis.Planta.potencial_extracelular.__defaults__ = tuple(d)
        else:
            setattr(fis, k, v)


def um_ensaio(tarefa):
    """(params, nome, semente, estimulo, dist_cm) -> traço alinhado ou None."""
    params, nome, semente, estimulo, dist_cm = tarefa
    import planta as pl
    import fisiologia as fis
    esp = next(e for e in pl.ESPECIES if e["nome"] == nome)
    arv = pl.gera(semente=semente, **esp["geo"])
    viz, cent, mapa = arv.grafo_fino(0.01)
    # o artigo estimula NAS FOLHAS, com o eletrodo no caule ou pecíolo
    # próximo: ver mede_gemeo.eletrodo_e_alvo
    base, alvo, dist_m = eletrodo_e_alvo(arv, viz, cent, mapa, dist_cm, semente)
    # os parâmetros vão direto para ESTA planta (não para o módulo)
    p = fis.Planta(n=len(cent), vizinhos=viz, pos=cent, v_ap=esp["v_ap"],
                   semente=semente * 1000 + ESTIMULOS.index(estimulo),
                   prm=dict(params))
    pos_s = 22.0 + 1.6 * dist_m / esp["v_ap"]
    tr = simula(p, pl, arv, base, alvo, estimulo, pos=pos_s)
    y = como_o_spikerbox(tr)
    M.JANELA = M.BUSCA = pos_s
    m = M.mede(y, 5.0)
    return None if m is None else (PARES[nome], m["alinhado"])


def curvas_gemeo(params, sementes, dist_cm, ex, so=None):
    tarefas = [(params, nome, s, est, dist_cm) for nome in PARES
               if so is None or PARES[nome] == so
               for s in sementes for est in ESTIMULOS]
    g = {}
    for r in ex.map(um_ensaio, tarefas):
        if r is not None:
            g.setdefault(r[0], []).append(r[1])
    return {k: np.nanmean(np.array(v), axis=0) for k, v in g.items()}, \
        {k: len(v) for k, v in g.items()}


def nota(curvas, tracos, conj):
    """Média sobre espécies da mediana, por gravação, de ρ − EAM.

    ρ (Spearman) mede se o gêmeo sobe e desce junto com a gravação; EAM, o
    erro absoluto médio entre os dois traços normalizados, mede o quanto: a
    altura da cauda e a velocidade da subida, que o ρ não enxerga (um pulso
    de 30 s e um de 3 s dão o mesmo ρ). Só com ρ a calibração nunca corrigiu
    a largura do pulso (depura_cadeia.py, etapa E9).
    """
    por_esp = {}
    for esp, idx in conj.items():
        if esp not in curvas:
            por_esp[esp] = -2.0               # nenhuma resposta: pior nota
            continue
        g = curvas[esp][JAN]
        vs = []
        for i in idx:
            r = tracos[i][JAN]
            ok = np.isfinite(r) & np.isfinite(g)
            vs.append(spearmanr(r[ok], g[ok])[0] - float(np.mean(np.abs(r[ok] - g[ok]))))
        por_esp[esp] = float(np.nanmedian(vs))
    return float(np.mean(list(por_esp.values()))), por_esp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("real_csv")
    ap.add_argument("real_npz")
    ap.add_argument("saida")
    ap.add_argument("--por-especie", type=int, default=3)
    ap.add_argument("--rodadas", type=int, default=2)
    ap.add_argument("--sementes", type=int, default=2)
    ap.add_argument("--especie", help="calibra só esta espécie (ex.: Mimosa)")
    ap.add_argument("--inicio", help="calibrado.json de partida (ex.: o global)")
    ap.add_argument("--processos", type=int, default=0)
    ap.add_argument("--dobras", type=int, default=0, help="validação cruzada: nº de partes")
    ap.add_argument("--dobra", type=int, default=0, help="parte usada como teste (0..dobras-1)")
    a = ap.parse_args()
    os.makedirs(a.saida, exist_ok=True)

    div, tracos, linhas = divide(a.real_csv, a.real_npz, a.por_especie,
                                 dobras=a.dobras, dobra=a.dobra)
    cal = {e: c for e, (c, _) in div.items() if a.especie in (None, e)}
    with open(os.path.join(a.saida, "divisao.json"), "w", encoding="utf-8") as f:
        json.dump({e: {"calibracao": [linhas[i]["arquivo"] + "#" + linhas[i]["evento"]
                                      for i in c],
                       "teste": [linhas[i]["arquivo"] + "#" + linhas[i]["evento"]
                                 for i in t],
                       "idx_calibracao": c, "idx_teste": t}
                   for e, (c, t) in div.items()}, f, ensure_ascii=False, indent=1)

    import fisiologia as fis
    atual = fis.parametros_padrao()
    atual["G_ACOPL"] = fis.Planta.__dataclass_fields__["g_acopl"].default
    if a.inicio:
        for k, v in json.load(open(a.inicio, encoding="utf-8"))["parametros"].items():
            atual[APELIDOS.get(k, k)] = v
    atual = {k: atual[k] for k in PARAMS}
    sementes = [200 + s for s in range(a.sementes)]
    reg = open(os.path.join(a.saida, "registro.csv"), "w", newline="", encoding="utf-8")
    w = csv.writer(reg)
    w.writerow(["avaliacao", "segundos", "nota"] + list(cal) + PARAMS)
    n_av = [0]
    t0 = time.time()

    with ProcessPoolExecutor(a.processos or max(1, (os.cpu_count() or 4) - 2)) as ex:
        def avalia(params):
            curvas, n = curvas_gemeo(params, sementes, 5.0, ex, so=a.especie)
            s, por = nota(curvas, tracos, cal)
            n_av[0] += 1
            w.writerow([n_av[0], round(time.time() - t0)] + [round(s, 4)]
                       + [round(por[e], 4) for e in cal]
                       + [params[k] for k in PARAMS])
            reg.flush()
            return s, por

        melhor, por = avalia(atual)
        print("início: nota %.4f %s" % (melhor, {k: round(v, 3) for k, v in por.items()}),
              flush=True)
        inicio = melhor
        for rodada in range(a.rodadas):
            mudou = False
            for k in PARAMS:
                base_v = atual[k]
                for f in FATORES:
                    cand = dict(atual)
                    cand[k] = base_v * f
                    s, por_c = avalia(cand)
                    if s > melhor + 0.005:
                        melhor, atual, por, mudou = s, cand, por_c, True
                print("  rodada %d  %-14s -> %-10.4g nota %.4f  (%.0f s)"
                      % (rodada + 1, k, atual[k], melhor, time.time() - t0), flush=True)
            if not mudou:
                break
    reg.close()
    res = {"nota_inicial": inicio, "nota_final": melhor, "por_especie": por,
           "parametros": atual, "avaliacoes": n_av[0],
           "sementes_gemeo": sementes, "por_especie_calibracao": a.por_especie,
           "especie": a.especie}
    with open(os.path.join(a.saida, "calibrado.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
