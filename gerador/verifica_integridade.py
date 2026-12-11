"""
Confere se cada linha da tabela tem o áudio certo — e repara se não tiver.

A prova de que um WAV pertence a uma linha é a duração: a janela gravada
depende da distância e da velocidade de cada ensaio, então o número de
amostras do arquivo tem de ser `duracao_s × fs_hz` daquela linha. Um áudio
sobrescrito por outro ensaio quase nunca tem a mesma duração.

Por que existe: até 2026-11-06 o contador de ensaios de cada filho recomeçava
em zero quando o gerador reiniciava, e numa hora com duas rodadas o filho
novo gravava "<hora>_w00_000000.wav" por cima do da rodada anterior. A linha
antiga ficava na tabela apontando para o áudio do ensaio novo.

O que o reparo faz (com --corrige), sem apagar nada:
  * id repetido: fica a linha mais recente, que é a dona do áudio que restou;
  * linha cujo áudio não bate ou não existe: sai do índice;
  * todas as linhas retiradas vão para `linhas_retiradas_<hora>.csv`, e o
    índice original é guardado como `antes_do_reparo_<nome>.csv`.

Uso:
  python verifica_integridade.py                 (só confere buffer e destino)
  python verifica_integridade.py --corrige
"""
import argparse
import csv
import glob
import os
import shutil
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import comum


def amostras_wav(caminho):
    from scipy.io import wavfile
    _, dados = wavfile.read(caminho, mmap=True)
    return dados.shape[0]


def acha_audio(rel, hora, raizes):
    for r in raizes:
        p = os.path.join(r, hora, rel)
        if os.path.exists(p):
            return p
    return None


def le_linhas(arquivos):
    linhas = []
    for a in arquivos:
        with open(a, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                r["_arquivo"] = a
                linhas.append(r)
    return linhas


def confere_hora(raiz, hora, raizes, corrige):
    pasta = os.path.join(raiz, hora)
    indice = comum.caminho_indice(raiz, hora)
    if os.path.exists(indice):
        arquivos = [indice]
    else:
        arquivos = sorted(glob.glob(os.path.join(pasta, "parcial_*.csv")))
    if not arquivos:
        return None
    linhas = le_linhas(arquivos)

    # 1) id repetido: fica a mais recente
    por_id = {}
    for r in linhas:
        ant = por_id.get(r["id"])
        if ant is None or float(r["t_inicio_unix"] or 0) >= float(ant["t_inicio_unix"] or 0):
            por_id[r["id"]] = r
    mantidas = set(id(r) for r in por_id.values())
    retiradas = [dict(r, motivo="id repetido; o áudio é do ensaio mais recente")
                 for r in linhas if id(r) not in mantidas]

    # 2) o áudio que sobrou é desta linha?
    ok, sem_audio, errado = 0, 0, 0
    finais = []
    for r in por_id.values():
        p = acha_audio(r["arquivo_audio"], hora, raizes)
        if p is None:
            sem_audio += 1
            retiradas.append(dict(r, motivo="áudio não encontrado"))
            continue
        esperado = round(float(r["duracao_s"]) * float(r["fs_hz"]))
        real = amostras_wav(p)
        if abs(real - esperado) > 1:
            errado += 1
            retiradas.append(dict(r, motivo="áudio de outro ensaio (%d amostras, "
                                            "esperado %d)" % (real, esperado)))
            continue
        ok += 1
        finais.append(r)

    rel = {"hora": hora, "raiz": raiz, "linhas": len(linhas), "ok": ok,
           "repetidas": len(linhas) - len(por_id), "sem_audio": sem_audio,
           "audio_errado": errado}
    if corrige and retiradas:
        for a in arquivos:
            # o prefixo vem ANTES do nome: "parcial_x.antes_do_reparo.csv"
            # ainda começaria com "parcial_" e entraria na consolidação da
            # hora, duplicando todas as linhas (erro cometido e corrigido)
            copia = os.path.join(os.path.dirname(a),
                                 "antes_do_reparo_" + os.path.basename(a))
            if not os.path.exists(copia):
                shutil.copyfile(a, copia)
        campos = comum.COLUNAS
        destino_ret = os.path.join(pasta, "linhas_retiradas_%s.csv" % hora)
        novo = not os.path.exists(destino_ret)
        with open(destino_ret, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=campos + ["motivo"],
                               extrasaction="ignore")
            if novo:
                w.writeheader()
            w.writerows(retiradas)
        # reescreve cada arquivo de índice só com as linhas que ficaram
        for a in arquivos:
            deste = [r for r in finais if r["_arquivo"] == a]
            deste.sort(key=lambda r: float(r["t_inicio_unix"] or 0))
            with open(a, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
                w.writeheader()
                w.writerows(deste)
        rel["corrigido"] = True
    return rel


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corrige", action="store_true")
    a = ap.parse_args()
    cfg = comum.carrega_config()
    raizes = [cfg["buffer"], cfg["destino"]]
    print("%-15s %-7s %6s %6s %9s %9s %12s" % ("hora", "onde", "linhas", "ok",
                                               "repetidas", "sem áudio",
                                               "áudio errado"))
    total_ret = 0
    for raiz, nome in ((cfg["destino"], "destino"), (cfg["buffer"], "buffer")):
        if not os.path.isdir(raiz):
            continue
        for hora in sorted(os.listdir(raiz)):
            if hora == "estado" or not os.path.isdir(os.path.join(raiz, hora)):
                continue
            r = confere_hora(raiz, hora, raizes, a.corrige)
            if not r:
                continue
            ret = r["repetidas"] + r["sem_audio"] + r["audio_errado"]
            total_ret += ret
            print("%-15s %-7s %6d %6d %9d %9d %12d%s" % (
                hora, nome, r["linhas"], r["ok"], r["repetidas"], r["sem_audio"],
                r["audio_errado"], "   (reparado)" if r.get("corrigido") else ""))
    print("\nlinhas com problema: %d%s" % (
        total_ret, "" if a.corrige or not total_ret else
        "   — rode com --corrige para reparar"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
