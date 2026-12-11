"""
Bateria de ensaios parametrizados do gêmeo digital.

Gera dados sintéticos rotulados para treinar e avaliar classificadores: para
cada ambiente, percorre todas as ferramentas de toque, repete N vezes, e grava
a série temporal medida pelo eletrodo junto com a configuração que a produziu.

O primeiro ambiente é a referência (22 °C, luz plena, sem vento, 60 % de
umidade); os seguintes são sorteados dentro de faixas declaradas em AMBIENTE_
FAIXAS. Cada repetição usa uma planta com semente própria, registrada no CSV,
de modo que qualquer linha pode ser reproduzida.

Saída (em `--saida`, por padrão `ensaios/`):

  tudo.csv              todas as amostras de todos os ensaios
  por_teste/<...>.csv   um arquivo por (ferramenta × ambiente)
  resumo.csv            uma linha por repetição, com as características
                        extraídas (amplitude, latência, largura, ruído)

Colunas da série: ensaio, ambiente, ferramenta, repeticao, t_s, v_bruto_mV,
v_adc_mV — mais as colunas de configuração, repetidas em cada linha para o
arquivo ser autossuficiente.

Uso:
  python ensaios.py                      (20 repetições, 3 ambientes sorteados)
  python ensaios.py --repeticoes 5 --ambientes 1 --processos 4
  python ensaios.py --todas              (inclui as ferramentas de ambiente)
"""
import argparse
import csv
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planta as pl
import fisiologia as fis
import aquisicao as aq
import ferramentas as fr

# faixas de sorteio do ambiente: (mínimo, máximo)
AMBIENTE_FAIXAS = {
    "temperatura": (12.0, 34.0),
    "luz": (0.0, 1.0),
    "vento": (0.0, 0.8),
    "umidade": (0.15, 0.95),
}
AMBIENTE_REF = {"temperatura": 22.0, "luz": 1.0, "vento": 0.0, "umidade": 0.6}

# método de captura de referência (o da monografia)
CAPTURA_REF = {"material": "prata", "gel": True, "fios": 3, "intracelular": False}

# Variabilidade entre repetições. Sem ela as 20 amostras de uma situação saem
# praticamente idênticas — o modelo é determinístico fora do ruído, e o ruído
# do conversor quase não muda de uma semente para outra. O que varia numa
# bancada real: onde exatamente o estímulo cai, com que força, e a própria
# planta. Tudo o que é sorteado aqui vai para o CSV, então cada linha continua
# reproduzível.
VARIA = {
    "distancia": (0.6, 1.6),     # multiplica a distância pedida
    "intensidade": (0.75, 1.25),  # multiplica a intensidade da ferramenta
    "v_ap": (0.8, 1.25),          # velocidade de condução da planta
}


def sorteia_ambiente(rng):
    return {k: float(rng.uniform(*v)) for k, v in AMBIENTE_FAIXAS.items()}


def um_ensaio(arg):
    """Roda uma repetição. Devolve (config, tempos, bruto, adc, resumo)."""
    (cfg, janela_s, passo_ms) = arg
    alvo_cm = cfg["alvo_cm"]
    esp = pl.ESPECIES[cfg["especie_idx"]]
    geo = dict(esp["geo"])
    arv = pl.gera(semente=cfg["semente"], **geo)
    cent = arv.centros()
    eletrodo = int(np.argmin(cent[:, 1] + 1e3 * arv.eh_folha()))
    d = np.linalg.norm(cent - cent[eletrodo], axis=1)
    ferr = fr.FERRAMENTAS[cfg["ferramenta_idx"]]
    if fr.de_toque(ferr):
        if ferr["efeito"] == "arranca":
            folhas = [i for i, s in enumerate(arv.segmentos) if s.folha]
            alvo = int(min(folhas, key=lambda i: abs(d[i] - alvo_cm / 100.0)))
        else:
            alvo = int(np.argmin(np.abs(d - alvo_cm / 100.0)))
    else:
        alvo = eletrodo                      # ferramenta de ambiente: sem ponto
    distancia_cm = float(d[alvo] * 100.0)

    v_ap = esp["v_ap"] * cfg["v_ap_rel"]
    planta = fis.Planta(n=len(arv.segmentos), vizinhos=arv.grafo(), pos=cent,
                        v_ap=v_ap)
    amb = planta.amb
    for k, v in cfg["ambiente_valores"].items():
        setattr(amb, k, float(v))
    amb.alvo_temp, amb.alvo_luz = amb.temperatura, amb.luz
    amb.alvo_vento, amb.alvo_umid = amb.vento, amb.umidade

    captura = aq.Captura(**cfg["captura"])
    cadeia = aq.Cadeia(dt=passo_ms / 1000.0, semente=int(cfg["semente"]),
                       captura=captura)

    dt = passo_ms
    n_pre = int(5000.0 / dt)                 # 5 s de linha de base
    # a janela acompanha a distância: a frente anda a milímetros por segundo,
    # e um alvo a 30 cm só chega ao eletrodo depois de um minuto
    janela = max(janela_s, 1.6 * (distancia_cm / 100.0) / v_ap + 10.0)
    n_pos = int(janela * 1000.0 / dt)
    bruto = np.empty(n_pre + n_pos)
    adc = np.empty(n_pre + n_pos)
    acopl = ferr["acopl"]

    def passo(i, em_contato):
        planta.passo(dt)
        v = planta.potencial_extracelular(eletrodo, k_e=captura.k_e)
        b, a = cadeia.passo(v, ferramenta=acopl if em_contato else "nenhum",
                            gaiola=False, umidade=amb.umidade)
        bruto[i], adc[i] = b, a

    for i in range(n_pre):
        passo(i, False)
    fr.aplica(planta, ferr, alvo, cfg["intensidade"], arv=arv)
    # a mão fica em contato por meio segundo depois do estímulo
    n_contato = int(500.0 / dt)
    for i in range(n_pre, n_pre + n_pos):
        passo(i, (i - n_pre) < n_contato)

    t = (np.arange(n_pre + n_pos) * dt - 5000.0) / 1000.0   # 0 = estímulo
    base = float(np.mean(adc[:n_pre]))
    dep = adc - base
    ip = int(np.argmax(np.abs(dep[n_pre:]))) + n_pre
    ruido = float(np.std(adc[:n_pre]))
    resumo = {
        "amplitude_mV": float(dep[ip]),
        "latencia_s": float(t[ip]),
        "ruido_rms_mV": ruido,
        "snr": float(abs(dep[ip]) / max(ruido, 1e-12)),
        "distancia_cm": distancia_cm,
        "segmento": alvo,
        "n_segmentos": len(arv.segmentos),
        "ondas": int(planta._prox_onda) - 1,
        "janela_s": float(janela),
    }
    # grava uma amostra a cada 50 ms, que é mais que o dobro das 20 amostras
    # por segundo do conversor — não perde nada e deixa o CSV legível
    passo_grava = max(1, int(round(50.0 / dt)))
    sel = slice(0, len(t), passo_grava)
    return cfg, t[sel], bruto[sel], adc[sel], resumo


def monta_configs(a):
    rng = np.random.default_rng(a.semente)
    ambientes = [("referencia", dict(AMBIENTE_REF))]
    for k in range(a.ambientes):
        ambientes.append(("sorteado_%d" % (k + 1), sorteia_ambiente(rng)))

    ferramentas = [i for i, f in enumerate(fr.FERRAMENTAS)
                   if f["efeito"] != "olhar"
                   and (a.todas or fr.de_toque(f))]

    cfgs = []
    for amb_nome, amb in ambientes:
        for fi in ferramentas:
            f = fr.FERRAMENTAS[fi]
            for rep in range(a.repeticoes):
                if a.sem_variabilidade:
                    k_d = k_i = k_v = 1.0
                else:
                    k_d = float(rng.uniform(*VARIA["distancia"]))
                    k_i = float(rng.uniform(*VARIA["intensidade"]))
                    k_v = float(rng.uniform(*VARIA["v_ap"]))
                lo, hi, _ = f["faixa"]
                inten = float(np.clip(f["val"] * k_i, lo, hi)) if hi > lo \
                    else f["val"]
                cfgs.append({
                    "ensaio": "%s__%s" % (f["nome"].replace(" ", "_"), amb_nome),
                    "ambiente": amb_nome,
                    "ambiente_valores": amb,
                    "ferramenta": f["nome"],
                    "ferramenta_idx": fi,
                    "efeito": f["efeito"],
                    "tipo": "toque" if fr.de_toque(f) else "ambiente",
                    "intensidade": round(inten, 4),
                    "alvo_cm": round(a.alvo_cm * k_d, 2),
                    "v_ap_rel": round(k_v, 4),
                    "v_ap_mm_s": round(pl.ESPECIES[a.especie]["v_ap"] * k_v * 1000, 3),
                    "especie_idx": a.especie,
                    "especie": pl.ESPECIES[a.especie]["nome"],
                    "captura": dict(CAPTURA_REF),
                    "semente": int(rng.integers(1, 10 ** 6)),
                    "repeticao": rep + 1,
                })
    return cfgs


COLS_CFG = ["ensaio", "ambiente", "ferramenta", "efeito", "tipo", "intensidade",
            "alvo_cm", "v_ap_mm_s", "repeticao", "especie", "semente"]
COLS_AMB = ["temperatura", "luz", "vento", "umidade"]
COLS_CAP = ["material", "gel", "fios", "intracelular"]
COLS_RES = ["amplitude_mV", "latencia_s", "ruido_rms_mV", "snr", "distancia_cm",
            "segmento", "n_segmentos", "ondas", "janela_s"]
COLS_SERIE = COLS_CFG + COLS_AMB + COLS_CAP + ["t_s", "v_bruto_mV", "v_adc_mV"]


def linha_base(cfg):
    d = {c: cfg[c] for c in COLS_CFG}
    d.update({c: round(float(cfg["ambiente_valores"][c]), 4) for c in COLS_AMB})
    d.update({c: cfg["captura"][c] for c in COLS_CAP})
    return d


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--repeticoes", type=int, default=20)
    p.add_argument("--ambientes", type=int, default=3,
                   help="quantos ambientes sorteados, além da referência")
    p.add_argument("--especie", type=int, default=0)
    p.add_argument("--janela", type=float, default=45.0,
                   help="segundos gravados depois do estímulo")
    p.add_argument("--passo", type=float, default=2.5,
                   help="passo de integração em ms (estável até 5)")
    p.add_argument("--alvo-cm", type=float, default=7.0,
                   help="distância do ponto estimulado ao eletrodo")
    p.add_argument("--sem-variabilidade", action="store_true",
                   help="repetições idênticas (só muda a semente do ruído)")
    p.add_argument("--todas", action="store_true",
                   help="inclui as ferramentas de ambiente, não só as de toque")
    p.add_argument("--processos", type=int, default=0,
                   help="0 = metade dos núcleos")
    p.add_argument("--semente", type=int, default=20261105)
    p.add_argument("--saida", default="ensaios")
    a = p.parse_args()

    cfgs = monta_configs(a)
    n_proc = a.processos or max(1, (os.cpu_count() or 2) // 2)
    print("%d ensaios (%d ferramentas x %d ambientes x %d repetições), "
          "%d processos" % (len(cfgs), len({c["ferramenta"] for c in cfgs}),
                            len({c["ambiente"] for c in cfgs}), a.repeticoes,
                            n_proc))
    os.makedirs(os.path.join(a.saida, "por_teste"), exist_ok=True)

    tarefas = [(c, a.janela, a.passo) for c in cfgs]
    t0 = time.perf_counter()
    f_tudo = open(os.path.join(a.saida, "tudo.csv"), "w", newline="",
                  encoding="utf-8")
    w_tudo = csv.DictWriter(f_tudo, fieldnames=COLS_SERIE)
    w_tudo.writeheader()
    f_res = open(os.path.join(a.saida, "resumo.csv"), "w", newline="",
                 encoding="utf-8")
    w_res = csv.DictWriter(f_res, fieldnames=COLS_CFG + COLS_AMB + COLS_CAP
                           + COLS_RES)
    w_res.writeheader()
    por_teste = {}

    def escreve(res):
        cfg, t, bruto, adc, resumo = res
        base = linha_base(cfg)
        nome = cfg["ensaio"]
        if nome not in por_teste:
            fh = open(os.path.join(a.saida, "por_teste", nome + ".csv"), "w",
                      newline="", encoding="utf-8")
            wr = csv.DictWriter(fh, fieldnames=COLS_SERIE)
            wr.writeheader()
            por_teste[nome] = (fh, wr)
        _, wr = por_teste[nome]
        for k in range(len(t)):
            linha = dict(base)
            linha.update({"t_s": round(float(t[k]), 4),
                          "v_bruto_mV": round(float(bruto[k]), 7),
                          "v_adc_mV": round(float(adc[k]), 7)})
            w_tudo.writerow(linha)
            wr.writerow(linha)
        linha = dict(base)
        linha.update({c: resumo[c] for c in COLS_RES})
        w_res.writerow(linha)

    feitos = 0
    restantes = list(tarefas)
    if n_proc > 1:
        # O pool do Windows as vezes falha ao criar processos quando a maquina
        # ja esta ocupada (WinError 87/5). Nesse caso o que ja rodou e
        # aproveitado e o resto segue em um processo so, em vez de perder a
        # bateria inteira.
        try:
            with Pool(n_proc) as pool:
                for res in pool.imap_unordered(um_ensaio, tarefas, chunksize=1):
                    escreve(res)
                    feitos += 1
                    restantes = tarefas[feitos:]
                    if feitos % 10 == 0 or feitos == len(tarefas):
                        print("  %d/%d  (%.0f s)" % (feitos, len(tarefas),
                                                     time.perf_counter() - t0))
        except OSError as e:
            print("  pool falhou (%s); seguindo em um processo so" % e)
    for tarefa in restantes:
        escreve(um_ensaio(tarefa))
        feitos += 1
        if feitos % 10 == 0 or feitos == len(tarefas):
            print("  %d/%d  (%.0f s)" % (feitos, len(tarefas),
                                         time.perf_counter() - t0))

    f_tudo.close()
    f_res.close()
    for fh, _ in por_teste.values():
        fh.close()
    print("pronto em %.0f s: %s" % (time.perf_counter() - t0,
                                    os.path.abspath(a.saida)))
    print("  tudo.csv, resumo.csv e %d arquivos em por_teste/" % len(por_teste))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
