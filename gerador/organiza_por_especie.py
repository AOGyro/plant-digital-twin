"""
Reorganiza o repositório de ensaios de "uma pasta por hora" para "uma pasta
por espécie de planta".

Antes:                                   Depois:
    <raiz>/2026-11-06T01/                    <raiz>/Ocimum_manjericao/
        indice_2026-11-06T01.csv                 indice_Ocimum_manjericao.csv
        audio/<id>.wav                           audio/<id>.wav
    <raiz>/2026-11-06T02/ ...                <raiz>/Mentha_hortela/ ...
                                             <raiz>/indice_geral.csv
                                             <raiz>/_historico/<hora>/...

* Os áudios são RENOMEADOS (mesmo disco), não copiados: rápido e sem dobrar
  o espaço. O nome do arquivo (o id) não muda.
* Cada índice de espécie usa `audio/<id>.wav`, relativo à pasta da espécie;
  o `indice_geral.csv` usa `<especie>/audio/<id>.wav`, relativo à raiz.
* Coluna nova `origem`: "gravada" (linha escrita pelo gerador) ou
  "recuperada" (refeita por recupera_linhas.py; ondas/ondas_antes em branco e
  horário interpolado).
* Nada é apagado. Os índices por hora, as cópias de antes de reparos, as
  linhas retiradas e os áudios sem linha vão para `_historico/<hora>/`.
* Retomável: um plano (`_historico/plano.csv`) é gravado antes de mexer; rodar
  de novo continua de onde parou.

Uso:
  python organiza_por_especie.py --raiz "G:/Meu Drive/PMI_Dados"
         [--recuperadas recuperadas.csv]
"""
import argparse
import csv
import os
import re

import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import comum                     # noqa: E402

HORA = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}$")
COLUNAS = comum.COLUNAS + ["origem"]


def pasta_especie(nome):
    """'Ocimum (manjericão)' -> 'Ocimum_manjericao' (ASCII, sem espaço)."""
    s = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")
    return s


def le_csv(caminho):
    with open(caminho, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def grava_csv(caminho, linhas, campos=COLUNAS):
    tmp = caminho + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(linhas)
    os.replace(tmp, caminho)


def monta_plano(raiz, recuperadas):
    """Uma linha por ensaio: (linha da tabela, hora de origem)."""
    plano = {}
    for h in sorted(os.listdir(raiz)):
        if not HORA.match(h):
            continue
        idx = comum.caminho_indice(raiz, h)
        if os.path.exists(idx):
            for r in le_csv(idx):
                r["origem"] = "gravada"
                plano[r["id"]] = (r, h)
    if recuperadas:
        for r in le_csv(recuperadas):
            if r["id"] in plano:
                continue
            h = r.pop("_hora", "") or r["id"].split("_")[0]
            r["origem"] = "recuperada"
            plano[r["id"]] = (r, h)
    return plano


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raiz", required=True)
    ap.add_argument("--recuperadas", default=None)
    ap.add_argument("--fios", type=int, default=16,
                    help="renomeações em paralelo (o Drive é lento por arquivo)")
    a = ap.parse_args()
    raiz = os.path.normpath(a.raiz)
    hist = os.path.join(raiz, "_historico")
    os.makedirs(hist, exist_ok=True)
    caminho_plano = os.path.join(hist, "plano.csv")
    t0 = time.time()

    # 1) o plano: se já existe, é uma retomada
    if os.path.exists(caminho_plano):
        linhas = le_csv(caminho_plano)
        print("retomando plano com %d ensaios" % len(linhas), flush=True)
    else:
        plano = monta_plano(raiz, a.recuperadas)
        linhas = []
        for ident, (r, h) in sorted(plano.items(),
                                    key=lambda x: float(x[1][0]["t_inicio_unix"] or 0)):
            r = dict(r)
            r["_hora"] = h
            r["_especie"] = pasta_especie(r["especie"])
            linhas.append(r)
        grava_csv(caminho_plano, linhas, COLUNAS + ["_hora", "_especie"])
        print("plano: %d ensaios (%.0f s)" % (len(linhas), time.time() - t0),
              flush=True)

    # 2) renomeia os áudios para a pasta da espécie
    for esp in set(r["_especie"] for r in linhas):
        os.makedirs(os.path.join(raiz, esp, "audio"), exist_ok=True)

    def move(r):
        nome = os.path.basename(r["arquivo_audio"])
        de = os.path.join(raiz, r["_hora"], "audio", nome)
        para = os.path.join(raiz, r["_especie"], "audio", nome)
        if os.path.exists(para):
            return "ja"
        if not os.path.exists(de):
            return "falta"
        for tentativa in range(5):
            try:
                os.rename(de, para)
                return "ok"
            except OSError:
                time.sleep(1.0 + tentativa)
        return "erro"

    cont = {"ok": 0, "ja": 0, "falta": 0, "erro": 0}
    faltando = []
    with ThreadPoolExecutor(a.fios) as ex:
        for i, (r, res) in enumerate(zip(linhas, ex.map(move, linhas))):
            cont[res] += 1
            if res in ("falta", "erro"):
                faltando.append(dict(r, motivo=res))
            if (i + 1) % 5000 == 0:
                print("  %d/%d %s (%.0f s)" % (i + 1, len(linhas), cont,
                                               time.time() - t0), flush=True)
    print("áudios: %s (%.0f s)" % (cont, time.time() - t0), flush=True)

    # 3) índices por espécie e geral (só com quem tem áudio no lugar)
    por_esp = {}
    geral = []
    for r in linhas:
        nome = os.path.basename(r["arquivo_audio"])
        if not os.path.exists(os.path.join(raiz, r["_especie"], "audio", nome)):
            continue
        r_esp = dict(r, arquivo_audio="audio/" + nome)
        por_esp.setdefault(r["_especie"], []).append(r_esp)
        geral.append(dict(r, arquivo_audio="%s/audio/%s" % (r["_especie"], nome)))
    for esp, rs in sorted(por_esp.items()):
        grava_csv(os.path.join(raiz, esp, "indice_%s.csv" % esp), rs)
        print("  %-22s %6d ensaios" % (esp, len(rs)), flush=True)
    grava_csv(os.path.join(raiz, "indice_geral.csv"), geral)
    if faltando:
        grava_csv(os.path.join(hist, "sem_audio.csv"), faltando,
                  COLUNAS + ["_hora", "motivo"])

    # 4) o que sobrou de cada hora vai para o histórico
    for h in sorted(os.listdir(raiz)):
        p = os.path.join(raiz, h)
        if not HORA.match(h) or not os.path.isdir(p):
            continue
        destino = os.path.join(hist, h)
        os.makedirs(destino, exist_ok=True)
        for nome in os.listdir(p):
            org = os.path.join(p, nome)
            if nome == "audio" and not os.listdir(org):
                os.rmdir(org)
                continue
            alvo = os.path.join(destino, "audio_sem_linha" if nome == "audio"
                                else nome)
            if not os.path.exists(alvo):
                os.rename(org, alvo)
        if not os.listdir(p):
            os.rmdir(p)
        if not os.listdir(destino):
            os.rmdir(destino)
    print("pronto: %d ensaios em %d espécies (%.0f s)"
          % (len(geral), len(por_esp), time.time() - t0))


if __name__ == "__main__":
    raise SystemExit(main())
