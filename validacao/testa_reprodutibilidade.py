"""
O gêmeo é determinístico? Mesma semente -> mesmo áudio, amostra a amostra?

Para cada configuração sorteada (com vento forte, que exercita os sorteios
internos da planta), roda o ensaio completo do gerador (trabalhador.roda):
  A) num processo novo;
  B) de novo no mesmo processo, depois de outro ensaio diferente no meio;
  C) num segundo processo novo.
Compara os dois canais do áudio (bruto e ADC). Diferença 0 = determinístico.

Uso:  python validacao/testa_reprodutibilidade.py [n_configuracoes]
"""
import json
import os
import subprocess
import sys

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, os.path.join(RAIZ, "gerador"))
sys.path.insert(0, RAIZ)


def configs(n):
    import trabalhador as tb
    rng = np.random.default_rng(2026)
    out = []
    while len(out) < n:
        c = tb.sorteia(rng)
        if c["ambiente"]["vento"] > 0.5:
            out.append(c)
    return out


def roda(cfg):
    import trabalhador as tb
    bruto, adc, fs, resumo = tb.roda(cfg, 1.0, 5.0, 45.0, 180.0, 2.5)
    return bruto, adc, resumo


def filho(cfg_json, saida):
    b, a, r = roda(json.loads(cfg_json))
    np.savez(saida, bruto=b, adc=a, ondas=r["ondas"])


def main(n=4):
    import tempfile
    tmp = tempfile.mkdtemp()
    cfgs = configs(int(n))
    py = sys.executable
    linhas = []
    for i, c in enumerate(cfgs):
        arqs = []
        for rotulo in ("A", "C"):
            s = os.path.join(tmp, "%d_%s.npz" % (i, rotulo))
            subprocess.run([py, "-E", "-s", __file__, "--filho", json.dumps(c), s],
                           check=True)
            arqs.append(np.load(s))
        A, C = arqs
        roda(cfgs[(i + 1) % len(cfgs)])          # um ensaio diferente no meio
        b, a, r = roda(c)                          # B: mesmo processo
        dif_AB = max(np.max(np.abs(A["bruto"] - b)), np.max(np.abs(A["adc"] - a)))
        dif_AC = max(np.max(np.abs(A["bruto"] - C["bruto"])),
                     np.max(np.abs(A["adc"] - C["adc"])))
        linhas.append((i + 1, c["semente"], c["ambiente"]["vento"], len(a),
                       float(dif_AB), float(dif_AC), int(A["ondas"]), r["ondas"]))
        print("config %d (semente %d, vento %.2f, %d amostras): "
              "|A-B| = %.3g mV, |A-C| = %.3g mV, ondas %d/%d"
              % linhas[-1][:8], flush=True)
    ok = all(l[4] == 0 and l[5] == 0 for l in linhas)
    print("DETERMINÍSTICO" if ok else "NÃO determinístico")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--filho":
        filho(sys.argv[2], sys.argv[3])
    else:
        raise SystemExit(main(*sys.argv[1:]))
