"""
Passa os ensaios do gerador pelo MESMO pipeline das gravações reais (mede_real):
reamostragem a 500 Hz, passa-baixas de 5 Hz, linha de base, pico em 25 s,
alinhamento e normalização. Usa o canal 1 (o que o ADC do SpikerBox entrega).

Uso:  python validacao/mede_sintetico.py <pasta do gerador> <saida.npz> [--processos 12]
"""
import argparse, csv, glob, os, sys
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, filtfilt, resample_poly

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import mede_real as M   # noqa: E402

CURTO = {"Ocimum (manjericão)": "Ocimum", "Mentha (hortelã)": "Mentha",
         "Solanum (tomate)": "Solanum", "Mimosa pudica": "Mimosa",
         "Drosera (orvalhinha)": "Drosera"}


def um(tarefa):
    cam, t0, esp, ferr, dist = tarefa
    try:
        fs, y = wavfile.read(cam)
    except Exception:
        return None
    y = (y[:, 1] if y.ndim > 1 else y).astype(float)
    f = Fraction(int(M.FS), int(fs)).limit_denominator(1000)
    y = resample_poly(y, f.numerator, f.denominator)
    b, a = butter(4, M.CORTE / (M.FS / 2), btype="low")
    m = M.mede(filtfilt(b, a, y), t0)
    if m is None:
        return None
    return (esp, ferr, dist, m["alinhado"].astype(np.float32),
            m["subida_10_90_s"], m["largura_meia_s"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raiz"); ap.add_argument("saida")
    ap.add_argument("--processos", type=int, default=12)
    a = ap.parse_args()
    tarefas = []
    for ind in glob.glob(os.path.join(a.raiz, "*", "indice_*.csv")):
        pasta = os.path.dirname(ind)
        for l in csv.DictReader(open(ind, encoding="utf-8")):
            if l["especie"] in CURTO:
                tarefas.append((os.path.join(pasta, l["arquivo_audio"]), float(l["pre_estimulo_s"]),
                                CURTO[l["especie"]], l["efeito"], float(l["distancia_cm"])))
    print(len(tarefas), "ensaios", flush=True)
    with ProcessPoolExecutor(a.processos) as ex:
        res = [r for r in ex.map(um, tarefas, chunksize=16) if r is not None]
    print(len(res), "com resposta medida", flush=True)
    np.savez_compressed(a.saida, especie=np.array([r[0] for r in res]),
                        efeito=np.array([r[1] for r in res]),
                        distancia_cm=np.array([r[2] for r in res]),
                        tracos=np.array([r[3] for r in res]),
                        subida=np.array([r[4] for r in res]),
                        largura=np.array([r[5] for r in res]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
