"""Mede o gemeo digital com o MESMO extrator usado nas gravacoes reais.

Aplica chama, corte e toque num ponto da planta, grava o potencial no
eletrodo a 1 kHz, reamostra e filtra igual as gravacoes do SpikerBox e tira
as mesmas caracteristicas: latencia ate o pico, subida 10-90%, largura a
meia altura, queda ate 50%.

Uso:  python mede_gemeo.py <pasta do gemeo> <saida csv> [repeticoes]
"""
import csv
import os
import sys
import numpy as np
from scipy.signal import butter, filtfilt, lfilter, resample_poly

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mede_real as M


def simula(fis, pl, arv, eletrodo, alvo, estimulo, pre=5.0, pos=60.0, dt=1.0):
    """Roda o modelo e devolve o traco do eletrodo a 1 kHz, com o estimulo em `pre`."""
    n_pre, n_pos = int(pre * 1000 / dt), int(pos * 1000 / dt)
    tr = np.empty(n_pre + n_pos)
    for i in range(n_pre):
        fis.passo(dt)
        tr[i] = fis.potencial_extracelular(eletrodo)
    if estimulo == "chama":
        fis.estimulo_termico(alvo, delta=28.0)
    elif estimulo == "corte":
        fis.corte(alvo)
    elif estimulo == "toque":
        fis.estimulo_mecanico(alvo, forca=1.0)
    elif estimulo == "queimadura":
        for _ in range(2000):            # 2 s de isqueiro encostado
            fis.queima(alvo, dt)
            fis.passo(dt)
    for i in range(n_pre, n_pre + n_pos):
        fis.passo(dt)
        tr[i] = fis.potencial_extracelular(eletrodo)
    return tr



def eletrodo_e_alvo(arv, viz, cent, mapa, dist_cm, semente):
    """Escolhe a folha estimulada e o ponto do eletrodo, como no artigo.

    Na Libreria (MADARIAGA et al., 2024) o estímulo é aplicado numa folha e o
    eletrodo fica no caule ou pecíolo próximo. Aqui: sorteia-se (com semente)
    uma folha e o eletrodo vai no nó que NÃO é folha cuja distância, medida ao
    longo do tecido (caminho no grafo), é a mais próxima de `dist_cm`.
    Devolve (eletrodo, alvo, distância_ao_longo_do_tecido_m).
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    n = len(cent)
    w = np.linalg.norm(cent[viz[:, 0]] - cent[viz[:, 1]], axis=1)
    g = coo_matrix((w, (viz[:, 0], viz[:, 1])), shape=(n, n)).tocsr()
    folha = arv.eh_folha()[mapa]
    folhas = np.where(folha)[0]
    caule = np.where(~folha)[0]
    if len(folhas) == 0 or len(caule) == 0:
        folhas = caule = np.arange(n)
    rng = np.random.default_rng(semente)
    cand = rng.permutation(folhas)[:40]
    dist = dijkstra(g, directed=False, indices=cand)
    alvo_m = dist_cm / 100.0
    melhor = None
    for q, a in enumerate(cand):
        dc = dist[q, caule]
        k = int(np.argmin(np.abs(dc - alvo_m)))
        erro = abs(dc[k] - alvo_m)
        if melhor is None or erro < melhor[0] - 1e-9:
            melhor = (erro, int(caule[k]), int(a), float(dc[k]))
        if erro < 0.005:                 # já está a menos de 5 mm do pedido
            break
    return melhor[1], melhor[2], melhor[3]

# Plant SpikerBox (BACKYARD BRAINS, esquemático PSBV0.24, 2017): AD8226 com
# ganho 2; estágio inversor com C19 = 220 µF em série com R18 = 10 kΩ
# (passa-altas de 1ª ordem, 0,072 Hz) e R19 = 180 kΩ ∥ C20 = 100 nF
# (passa-baixas de 1ª ordem, 8,84 Hz), ganho 18; ganho 2; conversor de 10 bits
# do ATmega32U4 em 5 V. Ganho total 72 ("Gain 72x" na especificação).
SPK_PA_HZ = 1.0 / (2 * np.pi * 10e3 * 220e-6)
SPK_PB_HZ = 1.0 / (2 * np.pi * 180e3 * 100e-9)
SPK_GANHO = 72.0
SPK_CONTAGEM_MV = 5000.0 / 1024.0          # mV por contagem do conversor


def amplificador_spikerbox(tr_1k, fs=1000.0):
    """O hardware: filtros causais de 1ª ordem e ganho, saída em contagens.

    Sem ele o gêmeo comparava o potencial bruto do eletrodo com gravações que
    passaram por um passa-altas de 0,07 Hz (constante de tempo de 2,2 s): o
    potencial de variação, que dura minutos, aparecia inteiro no gêmeo e era
    apagado no real, e o pulso simulado saía de 20 a 34 s contra 1 a 5 s
    (validacao/depura_cadeia.py, etapas E7 a E9).
    """
    y = np.asarray(tr_1k, float)
    y = y - y[0]                     # o capacitor de acoplamento já carregado
    b, a = butter(1, SPK_PA_HZ, btype="high", fs=fs)
    y = lfilter(b, a, y)
    b, a = butter(1, SPK_PB_HZ, btype="low", fs=fs)
    y = lfilter(b, a, y)
    return y * SPK_GANHO / SPK_CONTAGEM_MV


def como_o_spikerbox(tr_1k):
    """O amplificador e depois o mesmo tratamento das gravações: 500 Hz e
    passa-baixas de 5 Hz."""
    y = resample_poly(amplificador_spikerbox(tr_1k), 1, 2)
    b, a = butter(4, M.CORTE / (M.FS / 2), btype="low")
    return filtfilt(b, a, y)


def main(pasta, saida, reps=6):
    sys.path.insert(0, pasta)
    import planta as pl
    import fisiologia as fis

    linhas = []
    for r in range(int(reps)):
        arv = pl.gera(semente=11 + r, altura=0.55, profundidade=4,
                      segs_por_ramo=8)      # nos mais curtos: alvos mais perto
        # mesma resolução espacial da bateria de ensaios (nós de 1 cm)
        viz, cent, mapa = arv.grafo_fino(0.01)
        base = int(np.argmin(cent[:, 1] + 1e3 * arv.eh_folha()[mapa]))   # eletrodo no caule
        d = np.linalg.norm(cent - cent[base], axis=1)
        # alvos a distancias controladas: 2 cm e o protocolo do artigo
        # (eletrodos a 1-2 cm), 10 cm e 30 cm para ver a frente caminhar
        alvos = []
        for alvo_cm in (5.0, 10.0, 30.0):
            i = int(np.argmin(np.abs(d - alvo_cm / 100.0)))
            if i != base and i not in alvos:
                alvos.append(i)
        for estimulo in ("chama", "corte", "toque"):
            for alvo in alvos:
                p = fis.Planta(n=len(cent), vizinhos=viz, pos=cent)
                dist_m = float(np.linalg.norm(cent[alvo] - cent[base]))
                # janela longa o bastante para a frente chegar (d / v_ap)
                pos_s = 30.0 + 1.6 * dist_m / p.v_ap
                tr = simula(p, pl, arv, base, alvo, estimulo, pos=pos_s)
                y = como_o_spikerbox(tr)
                M_JANELA, M_BUSCA = M.JANELA, M.BUSCA
                # a frente leva d/v_ap para chegar: a busca tem de cobrir isso
                M.JANELA = M.BUSCA = pos_s
                m = M.mede(y, 5.0)
                M.JANELA, M.BUSCA = M_JANELA, M_BUSCA
                dist = dist_m
                if m is None:
                    print("  sem resposta: %s a %.0f cm" % (estimulo, dist * 100))
                    continue
                m.update({"especie": "gemeo", "estimulo": estimulo,
                          "arquivo": "semente_%d" % (11 + r), "evento": 1,
                          "clipado": 0, "distancia_cm": dist * 100})
                linhas.append(m)
                print("  %-6s a %5.1f cm: latencia %5.2f s, largura %5.2f s, "
                      "amp %.3f mV, v %.1f mm/s"
                  % (estimulo, dist * 100, m["latencia_s"], m["largura_meia_s"],
                     m["amplitude_contagens"], 1000 * dist / max(m["latencia_s"], 1e-9)))
    np.savez_compressed(saida[:-4] + "_tracos.npz",
                        tracos=np.array([l["alinhado"] for l in linhas]),
                        distancia_cm=np.array([l["distancia_cm"] for l in linhas]))
    campos = ["especie", "estimulo", "arquivo", "evento", "distancia_cm",
              "latencia_s", "subida_10_90_s", "largura_meia_s", "queda_50_s",
              "volta_20_s", "voltou", "amplitude_contagens", "snr", "sinal",
              "clipado"]
    with open(saida, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        for l in linhas:
            w.writerow({c: l.get(c, "") for c in campos})
    print("%d respostas do gemeo" % len(linhas))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
