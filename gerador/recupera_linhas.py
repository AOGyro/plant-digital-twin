"""
Reconstrói as linhas da tabela de ensaios cujo áudio existe mas a linha sumiu.

Por que existe: até 2026-11-07 o pai, ao fechar uma hora, juntava os CSV
parciais num índice novo e apagava os parciais. Se um filho ainda segurava o
seu parcial aberto (o ensaio que atravessa a virada da hora), a remoção falhava
no meio; na volta seguinte o pai juntava só os parciais que sobraram e gravava
o índice POR CIMA do anterior — as linhas dos parciais já apagados sumiam.
Os áudios estavam todos lá. (~21 900 linhas perdidas em 36 h.)

Como dá para recuperar: tudo o que um ensaio sorteia sai de um gerador
aleatório do filho, semeado com `int(time.time()*1000) % 2**31 + trabalhador`
no instante em que o filho sobe. Esse instante, ao segundo, está no id
(`<hora>_wNN_<HHMMSS><pid>_<k>`). Testando os ~3000 milissegundos em volta,
a semente certa é a que reproduz as `semente` das linhas que sobreviveram.
Com ela o sorteio do ensaio k é refeito exatamente.

O que é refeito e como:
  * configuração (espécie, ferramenta, intensidade, ambiente, captura...):
    exata, do sorteio;
  * geometria (distância, segmento, nós, v_ap, chegada prevista, duração):
    exata, refazendo a planta e a escolha do alvo, sem a fisiologia;
  * amplitude, latência, ruído, SNR, largura, respondeu: exatos, calculados do
    canal ADC do próprio WAV com as mesmas fórmulas do trabalhador;
  * ondas e ondas_antes: ficam em branco (só saem rodando a fisiologia);
  * data, horário, t_inicio_unix: interpolados entre os vizinhos conhecidos da
    mesma rodada (erro de segundos).
Conferências: (1) a sequência sorteada reproduz exatamente as `semente` (31
bits) de todas as linhas sobreviventes da rodada, nas posições certas; (2) a
duração calculada de cada linha refeita bate com o número de amostras do WAV.

Re-simular o ensaio inteiro NÃO serve de conferência: nem as linhas que
sobreviveram saem iguais ao áudio gravado quando refeitas num processo novo
(diferenças de mV, número de ondas diferente), só o primeiro ensaio de cada
filho sai idêntico. A fisiologia carrega estado entre ensaios do mesmo
processo (caches de módulo) e é sensível a isso. Por isso ondas/ondas_antes
ficam em branco em vez de recalculadas. (--confere N ainda mostra a diferença.)

Uso:
  python recupera_linhas.py --raiz "G:/Meu Drive/PMI_Dados" --saida pasta
      grava <saida>/recuperadas.csv (colunas da tabela + "origem")
"""
import argparse
import csv
import os
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.dirname(AQUI))
import comum                     # noqa: E402
import trabalhador as tb         # noqa: E402
import planta as pl              # noqa: E402
import ferramentas as fr         # noqa: E402
import aquisicao as aq           # noqa: E402


def le_tudo(raiz):
    """Linhas conhecidas por id e lista de áudios sem linha."""
    linhas, orfaos = {}, []
    for h in sorted(os.listdir(raiz)):
        p = os.path.join(raiz, h)
        if not os.path.isdir(os.path.join(p, "audio")):
            continue
        idx = comum.caminho_indice(raiz, h)
        if os.path.exists(idx):
            with open(idx, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    linhas[r["id"]] = r
        for nome in os.listdir(os.path.join(p, "audio")):
            if nome.endswith(".wav") and nome[:-4] not in linhas:
                orfaos.append((h, nome[:-4]))
    return linhas, orfaos


def partes(ident):
    """(hora, trabalhador, rodada, k) ou None para ids do formato antigo."""
    p = ident.split("_")
    if len(p) != 4:
        return None
    return p[0], int(p[1][1:]), p[2], int(p[3])


def acha_semente(w, rodada, dia_hora, conhecidos):
    """A semente-mestra do filho: a que reproduz as sementes conhecidas.

    `conhecidos` = {k: semente}. Devolve (semente, deslocamento) onde o
    sorteio do ensaio k é o de índice k + deslocamento (ensaios que falharam
    consomem um sorteio sem avançar k; verificado depois).
    """
    hh, mm, ss = int(rodada[0:2]), int(rodada[2:4]), int(rodada[4:6])
    # o filho pode ter subido na hora anterior à da primeira pasta? não: o id
    # usa a hora corrente e a rodada a de subida, e a primeira pasta onde a
    # rodada aparece é a da subida (ou a seguinte, se o primeiro ensaio
    # atravessou a virada). Tenta o dia da pasta e o anterior.
    d0 = datetime.strptime(dia_hora, "%Y-%m-%dT%H")
    k_min = min(conhecidos)
    alvo = conhecidos[k_min]
    # Quem tira a semente é o PAI, ao lançar o filho; a marca da rodada é
    # feita pelo filho depois de carregar Python, numpy e scipy — segundos
    # depois, mais com a máquina carregada. Primeiro a janela curta (quase
    # sempre basta), depois até 2 min antes, em paralelo.
    for dias in (0, -1):
        base = int(datetime(d0.year, d0.month, d0.day, hh, mm, ss).timestamp()
                   * 1000) + dias * 86400 * 1000
        r = _testa((w, base, list(range(999, -3001, -1)), k_min, alvo))
        if r:
            return r
    for dias in (0, -1):
        base = int(datetime(d0.year, d0.month, d0.day, hh, mm, ss).timestamp()
                   * 1000) + dias * 86400 * 1000
        blocos = [(w, base, list(range(-3001 - i, -3001 - i - 1000, -1)),
                   k_min, alvo) for i in range(0, 117000, 1000)]
        with ProcessPoolExecutor(max(1, os.cpu_count() - 2)) as ex:
            for r in ex.map(_testa, blocos):
                if r:
                    return r
    return None, None


def _testa(args):
    """Testa uma lista de milissegundos candidatos. Devolve (semente, desl.)."""
    w, base_ms, dms_lista, k_min, alvo = args
    for dms in dms_lista:
        s = (base_ms + dms) % (2 ** 31) + w
        rng = np.random.default_rng(s)
        # o ensaio k_min está no sorteio k_min (+ falhas antes dele)
        for j in range(k_min + 5):
            if tb.sorteia(rng)["semente"] == alvo and j >= k_min:
                return s, j - k_min
    return None


def sorteios(semente, n):
    rng = np.random.default_rng(semente)
    return [tb.sorteia(rng) for _ in range(n)]


def alinha(seq, conhecidos, ks):
    """Mapa k -> índice do sorteio, respeitando falhas (saltos)."""
    sem = [c["semente"] for c in seq]
    pos = {}
    for i, s in enumerate(sem):
        pos.setdefault(s, i)
    desloc = {}
    for k, s in sorted(conhecidos.items()):
        i = pos.get(s)
        if i is None:
            raise ValueError("semente conhecida não reproduzida (k=%d)" % k)
        desloc[k] = i - k
    marcos = sorted(desloc)
    mapa = {}
    for k in ks:
        antes = [m for m in marcos if m <= k]
        depois = [m for m in marcos if m >= k]
        da = desloc[antes[-1]] if antes else 0
        dd = desloc[depois[0]] if depois else da
        mapa[k] = (k + da, da == dd)          # (índice, sem ambiguidade?)
    return mapa


def geometria(cfg, pre_s, janela_min, janela_max, passo_ms):
    """A parte de `trabalhador.roda` antes da fisiologia."""
    esp = pl.ESPECIES[cfg["especie_idx"]]
    arv = pl.gera(semente=cfg["semente"], **esp["geo"])
    viz, cent, mapa = arv.grafo_fino(tb.PASSO_GRAFO_M)
    folha_no = arv.eh_folha()[mapa]
    eletrodo = int(np.argmin(cent[:, 1] + 1e3 * folha_no))
    d = np.linalg.norm(cent - cent[eletrodo], axis=1)
    ferr = fr.FERRAMENTAS[cfg["ferramenta_idx"]]
    alvo_m = cfg["distancia_alvo_cm"] / 100.0
    if ferr["efeito"] == "arranca":
        folhas = [i for i, s in enumerate(arv.segmentos) if s.folha]
        if folhas:
            base = {seg: int(np.where(mapa == seg)[0][0]) for seg in folhas}
            seg = min(folhas, key=lambda s_: abs(d[base[s_]] - alvo_m))
            alvo = base[seg]
        else:
            alvo = eletrodo
    elif fr.de_toque(ferr):
        alvo = int(np.argmin(np.abs(d - alvo_m)))
    else:
        alvo = eletrodo
    distancia_cm = float(d[alvo] * 100.0)
    v_ap = esp["v_ap"] * cfg["v_ap_rel"]
    chegada = distancia_cm / 100.0 / v_ap if fr.de_toque(ferr) else 0.0
    janela = float(np.clip(1.5 * chegada + 25.0, janela_min, janela_max))
    dur_ms = (pre_s + janela) * 1000.0
    n = int(round(dur_ms / passo_ms))
    return {
        "distancia_cm": round(distancia_cm, 2),
        "v_ap_mm_s": round(v_ap * 1000.0, 3),
        "segmento": int(mapa[alvo]),
        "n_segmentos": len(arv.segmentos),
        "n_nos": len(cent),
        "chegada_prevista_s": round(chegada, 2),
        "duracao_s": round(n * passo_ms / 1000.0, 3),
    }, n


def medidas(adc, pre_s, passo_ms):
    """As mesmas fórmulas do fim de `trabalhador.roda`."""
    adc = adc.astype("f4")
    n_pre = int(round(pre_s * 1000.0 / passo_ms))
    base = float(np.mean(adc[:n_pre]))
    ruido = float(np.std(adc[:n_pre]))
    dep = adc[n_pre:] - base
    ip = int(np.argmax(np.abs(dep)))
    amp = float(dep[ip])
    pico = abs(amp)
    s = np.sign(amp) * (adc[n_pre:] - base)
    acima = np.where(s > 0.5 * pico)[0]
    largura = float((acima[-1] - acima[0]) * passo_ms / 1000.0) \
        if len(acima) > 1 else 0.0
    return {
        "amplitude_mV": round(amp, 6),
        "latencia_s": round(ip * passo_ms / 1000.0, 3),
        "ruido_rms_mV": round(ruido, 8),
        "snr": round(pico / max(ruido, 1e-12), 3),
        "largura_meia_s": round(largura, 3),
        "respondeu": int(pico > 5.0 * ruido),
    }


def refaz(tarefa):
    """Uma linha a partir do sorteio e do WAV. Roda num processo separado."""
    from scipy.io import wavfile
    ident, hora, w, cfg, modelo, wav, t_ini = tarefa
    pre_s = float(modelo["pre_estimulo_s"])
    passo_ms = float(modelo["passo_ms"])
    geo, n = geometria(cfg, pre_s, float(modelo["_janela_min"]),
                       float(modelo["_janela_max"]), passo_ms)
    fs, dados = wavfile.read(wav, mmap=True)
    if dados.shape[0] != n:
        return {"id": ident, "_erro": "duração não bate (%d amostras, esperado %d)"
                % (dados.shape[0], n)}
    med = medidas(np.array(dados[:, 1]), pre_s, passo_ms)
    f = fr.FERRAMENTAS[cfg["ferramenta_idx"]]
    esp = pl.ESPECIES[cfg["especie_idx"]]
    cap = cfg["captura"]
    linha = {
        "id": ident,
        "data": time.strftime("%Y-%m-%d", time.localtime(t_ini)),
        "horario": time.strftime("%H:%M:%S", time.localtime(t_ini)),
        "t_inicio_unix": round(t_ini, 3),
        "especie": esp["nome"],
        "ferramenta": f["nome"],
        "efeito": f["efeito"],
        "tipo": "toque" if fr.de_toque(f) else "ambiente",
        "intensidade": cfg["intensidade"],
        "unidade": f["uni"].strip().replace("×", "x") or "x",
        "temperatura_C": cfg["ambiente"]["temperatura"],
        "luz": cfg["ambiente"]["luz"],
        "vento": cfg["ambiente"]["vento"],
        "umidade": cfg["ambiente"]["umidade"],
        "material": cap["material"],
        "gel": int(cap["gel"]),
        "fios": cap["fios"],
        "intracelular": int(cap["intracelular"]),
        "gaiola": int(cfg["gaiola"]),
        "arquivo_audio": "audio/%s.wav" % ident,
        "fs_hz": modelo["fs_hz"],
        "canais": 2,
        "unidade_audio": modelo["unidade_audio"],
        "passo_ms": modelo["passo_ms"],
        "passo_fis_ms": modelo["passo_fis_ms"],
        "pre_estimulo_s": modelo["pre_estimulo_s"],
        "semente": cfg["semente"],
        "trabalhador": w,
        "versao_modelo": modelo["versao_modelo"],
        "ondas": "",
        "ondas_antes": "",
    }
    linha.update(geo)
    linha.update(med)
    linha["config_resumo"] = "%s | %s %.2f%s | %.0f cm | %s | %s" % (
        esp["nome"], f["nome"], cfg["intensidade"],
        f["uni"].strip().replace("×", "x"), geo["distancia_cm"],
        aq.Captura(**cap).resumo(),
        "gaiola" if cfg["gaiola"] else "sem gaiola")
    linha["_hora"] = hora
    return linha


def confere_completo(tarefa):
    """Refaz o ensaio inteiro (fisiologia + cadeia) e compara com o WAV."""
    from scipy.io import wavfile
    ident, hora, w, cfg, modelo, wav, _ = tarefa
    bruto, adc, fs, resumo = tb.roda(
        cfg, float(modelo["passo_ms"]), float(modelo["pre_estimulo_s"]),
        float(modelo["_janela_min"]), float(modelo["_janela_max"]),
        float(modelo["passo_fis_ms"]))
    _, dados = wavfile.read(wav)
    if dados.shape[0] != len(adc):
        return ident, float("inf"), resumo
    dif = float(max(np.max(np.abs(dados[:, 0] - bruto)),
                    np.max(np.abs(dados[:, 1] - adc))))
    return ident, dif, resumo


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raiz", required=True)
    ap.add_argument("--saida", required=True)
    ap.add_argument("--confere", type=int, default=0,
                    help="quantas linhas refazer por inteiro para conferir")
    ap.add_argument("--processos", type=int, default=max(1, os.cpu_count() - 2))
    a = ap.parse_args()
    os.makedirs(a.saida, exist_ok=True)

    t0 = time.time()
    linhas, orfaos = le_tudo(a.raiz)
    print("linhas conhecidas %d, áudios sem linha %d (%.0f s)"
          % (len(linhas), len(orfaos), time.time() - t0), flush=True)

    rodadas = defaultdict(lambda: {"conhecidos": {}, "linhas": {}, "orfaos": [],
                                   "horas": set()})
    for ident, r in linhas.items():
        p = partes(ident)
        if p:
            d = rodadas[(p[1], p[2])]
            d["conhecidos"][p[3]] = int(r["semente"])
            d["linhas"][p[3]] = r
            d["horas"].add(p[0])
    sem_conserto = []
    for hora, ident in orfaos:
        p = partes(ident)
        if not p:
            sem_conserto.append((hora, ident, "id do formato antigo"))
            continue
        d = rodadas[(p[1], p[2])]
        d["orfaos"].append((hora, ident, p[3]))
        d["horas"].add(p[0])

    tarefas = []
    for (w, rodada), d in sorted(rodadas.items()):
        if not d["orfaos"]:
            continue
        if not d["conhecidos"]:
            for hora, ident, k in d["orfaos"]:
                sem_conserto.append((hora, ident, "rodada sem nenhuma linha"))
            continue
        semente, _ = acha_semente(w, rodada, min(d["horas"]), d["conhecidos"])
        if semente is None:
            for hora, ident, k in d["orfaos"]:
                sem_conserto.append((hora, ident, "semente não encontrada"))
            print("w%02d %s: semente NÃO encontrada" % (w, rodada), flush=True)
            continue
        ks = [k for _, _, k in d["orfaos"]]
        n = max(max(ks), max(d["conhecidos"])) + 50
        seq = sorteios(semente, n)
        mapa = alinha(seq, d["conhecidos"], ks)
        saltos = len(set(seq[mapa[k][0]]["semente"] for k in ks)) != len(ks)
        # uma linha conhecida qualquer dá os parâmetros fixos da rodada
        modelo = dict(next(iter(d["linhas"].values())))
        # a janela mín./máx. não está na tabela: são os da config da época
        modelo["_janela_min"] = comum.PADRAO["janela_min_s"]
        modelo["_janela_max"] = comum.PADRAO["janela_max_s"]
        conhecidos_t = sorted((k, float(r["t_inicio_unix"]))
                              for k, r in d["linhas"].items())
        kk = np.array([k for k, _ in conhecidos_t], float)
        tt = np.array([t for _, t in conhecidos_t], float)
        ambiguos = 0
        for hora, ident, k in d["orfaos"]:
            i, certo = mapa[k]
            if not certo:
                ambiguos += 1
            t_ini = float(np.interp(k, kk, tt)) if len(kk) > 1 else tt[0]
            tarefas.append((ident, hora, w, seq[i], modelo,
                            os.path.join(a.raiz, hora, "audio", ident + ".wav"),
                            t_ini))
        print("w%02d %s: semente %d, %d linhas a refazer, %d com falha no meio%s"
              % (w, rodada, semente, len(ks), ambiguos,
                 "  (SEMENTES REPETIDAS!)" if saltos else ""), flush=True)

    print("%d linhas a refazer (%.0f s)" % (len(tarefas), time.time() - t0),
          flush=True)

    # 1) conferência forte numa amostra: o ensaio inteiro refeito tem de dar o
    #    mesmo áudio, amostra a amostra
    if a.confere:
        amostra = [tarefas[i] for i in np.linspace(0, len(tarefas) - 1,
                                                    a.confere).astype(int)]
        with ProcessPoolExecutor(a.processos) as ex:
            for ident, dif, _ in ex.map(confere_completo, amostra):
                print("  confere %s: maior diferença %.3g mV" % (ident, dif),
                      flush=True)

    # 2) refaz todas
    feitas, erros = [], []
    with ProcessPoolExecutor(a.processos) as ex:
        for i, r in enumerate(ex.map(refaz, tarefas, chunksize=16)):
            (erros if "_erro" in r else feitas).append(r)
            if (i + 1) % 2000 == 0:
                print("  %d/%d (%.0f s)" % (i + 1, len(tarefas),
                                            time.time() - t0), flush=True)
    for r in erros:
        sem_conserto.append(("", r["id"], r["_erro"]))

    with open(os.path.join(a.saida, "recuperadas.csv"), "w", newline="",
              encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=comum.COLUNAS + ["_hora"],
                           extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(feitas, key=lambda r: r["t_inicio_unix"]))
    with open(os.path.join(a.saida, "sem_conserto.csv"), "w", newline="",
              encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["hora", "id", "motivo"])
        w.writerows(sem_conserto)
    print("refeitas %d, sem conserto %d (%.0f s)"
          % (len(feitas), len(sem_conserto), time.time() - t0))


if __name__ == "__main__":
    raise SystemExit(main())
