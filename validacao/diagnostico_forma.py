"""
Diagnóstico: de onde vem a largura do pulso do gêmeo?

Num mesmo ensaio, registra a 1 kHz:
  em_no     potencial de membrana (Em - repouso) do nó sob o eletrodo
  vista_no  o mesmo nó depois da média móvel retangular da "vista"
  eletrodo  o que o eletrodo lê (soma ponderada de todos os nós)
e repete sem a onda de VP (VP_BOMBA = 0, sem lanca_vp) para separar o AP do
potencial de variação. Mede a largura a meia altura de cada traço e compara
com a mediana real da espécie.

Uso: python validacao/diagnostico_forma.py [especie] [estimulo] [dist_cm]
"""
import json
import os
import sys

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
sys.path.insert(0, RAIZ)
import planta as pl                     # noqa: E402
import fisiologia as fis                # noqa: E402
from mede_gemeo import eletrodo_e_alvo  # noqa: E402

NOMES = {"Ocimum": "Ocimum (manjericão)", "Mentha": "Mentha (hortelã)",
         "Solanum": "Solanum (tomate)", "Mimosa": "Mimosa pudica",
         "Drosera": "Drosera (orvalhinha)"}


def largura(t, y):
    """Largura a meia altura (s) do maior pulso positivo."""
    y = y - np.median(y[t < 0])
    k = int(np.argmax(y))
    if y[k] <= 0:
        return float("nan")
    meia = y[k] / 2
    a = k
    while a > 0 and y[a] > meia:
        a -= 1
    b = k
    while b < len(y) - 1 and y[b] > meia:
        b += 1
    return float(t[b] - t[a])


def ensaio(esp_curta, estimulo, dist_cm, semente=200, sem_vp=False, prm_extra=None,
           pos_s=40.0):
    esp = next(e for e in pl.ESPECIES if e["nome"] == NOMES[esp_curta])
    arv = pl.gera(semente=semente, **esp["geo"])
    viz, cent, mapa = arv.grafo_fino(0.01)
    el, alvo, dist_m = eletrodo_e_alvo(arv, viz, cent, mapa, dist_cm, semente)
    prm = dict(esp.get("fisiologia") or {})
    if prm_extra:
        prm.update(prm_extra)
    p = fis.Planta(n=len(cent), vizinhos=viz, pos=cent, v_ap=esp["v_ap"],
                   semente=semente, prm=prm)
    if sem_vp:
        p.lanca_vp = lambda *a, **k: None
    pre = 5.0
    n = int((pre + pos_s) * 1000)
    out = {k: np.empty(n) for k in ("em_no", "vista_no", "eletrodo")}
    for i in range(n):
        if i == int(pre * 1000):
            if estimulo == "chama":
                p.estimulo_termico(alvo, delta=28.0)
            else:
                p.estimulo_mecanico(alvo, forca=1.0)
        p.passo(1.0)
        out["em_no"][i] = p.Em[el] - p.em0[el]
        out["vista_no"][i] = p.vista[el]
        out["eletrodo"][i] = p.potencial_extracelular(el)
    t = np.arange(n) / 1000.0 - pre
    return t, out, dist_m


def main():
    esp = sys.argv[1] if len(sys.argv) > 1 else "Mentha"
    est = sys.argv[2] if len(sys.argv) > 2 else "chama"
    dist = float(sys.argv[3]) if len(sys.argv) > 3 else 3.0
    res = {}
    for rot, kw in (("completo", {}), ("sem_vp", {"sem_vp": True}),
                    ("sem_vista", {"prm_extra": {"VISTA_FATOR": 0.01}}),
                    ("sem_vp_sem_vista", {"sem_vp": True,
                                          "prm_extra": {"VISTA_FATOR": 0.01}})):
        t, o, d = ensaio(esp, est, dist, **kw)
        res[rot] = {k: round(largura(t, v), 2) for k, v in o.items()}
        np.savez_compressed(os.path.join(AQUI, "diag_%s_%s_%s.npz" % (esp, est, rot)),
                            t=t, **o)
        print(rot, "dist %.1f cm" % (d * 100), res[rot], flush=True)
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
