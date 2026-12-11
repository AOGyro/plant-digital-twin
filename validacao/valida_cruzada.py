"""
Validação cruzada da calibração nas espécies com poucas gravações.

Por que existe: Mimosa (9 gravações) e Drosera (10) calibradas com só 3
gravações pioraram no conjunto de teste (rodada de 2026-11-13): os parâmetros
se ajustaram às 3 gravações e não às espécies. Aqui:

  1. cada espécie é calibrada 3 vezes, cada vez sem um terço das gravações
     (calibra_spearman.py --dobras 3 --dobra k), e uma vez com todas;
  2. cada calibração de dobra é avaliada no terço que ficou de fora, com
     sementes de planta que a calibração nunca viu, contra os valores padrão
     nas mesmas gravações e sementes;
  3. se a média das dobras do calibrado não superar a do padrão, a espécie
     fica com os valores padrão; se superar, fica com a calibração em todas
     as gravações.

Grava validacao/validacao_cruzada/<esp>_<k>/ (calibrações),
validacao/validacao_cruzada/resultado.json e validacao/validacao_cruzada_log.txt.

Uso:  python validacao/valida_cruzada.py <real.csv> <real_tracos.npz> [Mimosa Drosera]
"""
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.stats import spearmanr

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
sys.path.insert(0, RAIZ)
import calibra_spearman as C   # noqa: E402

PY = sys.executable
DOBRAS = 3
SEMENTES_TESTE = [300, 301, 302, 303]     # a calibração usa 200..202
SAIDA = os.path.join(AQUI, "validacao_cruzada")
LOG = os.path.join(AQUI, "validacao_cruzada_log.txt")


def log(msg):
    linha = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    print(linha, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(linha + "\n")


def padrao():
    import fisiologia as fis
    p = fis.parametros_padrao()
    p["G_ACOPL"] = fis.Planta.__dataclass_fields__["g_acopl"].default
    return {k: p[k] for k in C.PARAMS}


def avalia(params, esp, idx, tracos, ex):
    """ρ, EAM e ρ−EAM (medianas por gravação) do gêmeo nas gravações idx."""
    curvas, _ = C.curvas_gemeo(params, SEMENTES_TESTE, 5.0, ex, so=esp)
    if esp not in curvas:
        return {"rho": None, "eam": None, "nota": -2.0}
    g = curvas[esp][C.JAN]
    rho, eam = [], []
    for i in idx:
        r = tracos[i][C.JAN]
        ok = np.isfinite(r) & np.isfinite(g)
        rho.append(spearmanr(r[ok], g[ok])[0])
        eam.append(float(np.mean(np.abs(r[ok] - g[ok]))))
    rho, eam = np.array(rho), np.array(eam)
    return {"rho": float(np.nanmedian(rho)), "eam": float(np.nanmedian(eam)),
            "nota": float(np.nanmedian(rho - eam))}


def main(real_csv, real_npz, especies):
    os.makedirs(SAIDA, exist_ok=True)
    t0 = time.time()
    log("início: %s, %d dobras" % (especies, DOBRAS))
    procs = []
    for e in especies:
        for k in list(range(DOBRAS)) + ["todas"]:
            out = os.path.join(SAIDA, "%s_%s" % (e, k))
            args = [PY, "-E", "-s", "validacao/calibra_spearman.py", real_csv, real_npz,
                    out, "--especie", e, "--sementes", "3", "--rodadas", "3",
                    "--processos", "3"]
            args += (["--por-especie", "999"] if k == "todas"
                     else ["--dobras", str(DOBRAS), "--dobra", str(k)])
            os.makedirs(out, exist_ok=True)
            f = open(os.path.join(out, "log.txt"), "w", encoding="utf-8")
            procs.append((e, k, subprocess.Popen(args, cwd=RAIZ, stdout=f,
                                                 stderr=subprocess.STDOUT), f))
    for e, k, p, f in procs:
        p.wait()
        f.close()
        log("calibração %s dobra %s terminou (código %d, %.0f min)"
            % (e, k, p.returncode, (time.time() - t0) / 60))

    res = {}
    base = padrao()
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 4) - 2)) as ex:
        for e in especies:
            res[e] = {"dobras": []}
            for k in range(DOBRAS):
                div, tracos, _ = C.divide(real_csv, real_npz, 3, dobras=DOBRAS, dobra=k)
                teste = div[e][1]
                cal = json.load(open(os.path.join(SAIDA, "%s_%d" % (e, k), "calibrado.json"),
                                     encoding="utf-8"))
                a = avalia(cal["parametros"], e, teste, tracos, ex)
                b = avalia(base, e, teste, tracos, ex)
                res[e]["dobras"].append({"dobra": k, "n_teste": len(teste),
                                         "calibrado": a, "padrao": b,
                                         "nota_calibracao": cal["nota_final"]})
                log("%s dobra %d (%d gravações): calibrado %s | padrão %s"
                    % (e, k, len(teste), a, b))
            for rot in ("calibrado", "padrao"):
                for m in ("rho", "eam", "nota"):
                    v = [d[rot][m] for d in res[e]["dobras"] if d[rot][m] is not None]
                    res[e]["media_%s_%s" % (rot, m)] = float(np.mean(v)) if v else None
            ganha = res[e]["media_calibrado_nota"] > res[e]["media_padrao_nota"]
            todas = json.load(open(os.path.join(SAIDA, "%s_todas" % e, "calibrado.json"),
                                   encoding="utf-8"))
            res[e]["decisao"] = "calibrado (todas as gravações)" if ganha else "padrão"
            res[e]["parametros"] = todas["parametros"] if ganha else {}
            log("%s: média das dobras calibrado %.3f x padrão %.3f -> %s"
                % (e, res[e]["media_calibrado_nota"], res[e]["media_padrao_nota"],
                   res[e]["decisao"]))
    json.dump(res, open(os.path.join(SAIDA, "resultado.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    log("fim (%.0f min)" % ((time.time() - t0) / 60))
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    raise SystemExit(main(a[0], a[1], a[2:] or ["Mimosa", "Drosera"]))
