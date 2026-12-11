"""Mede as respostas das gravacoes reais do Plant SpikerBox (Libreria).

Reproduz o pipeline do notebook do artigo (decimacao, passa-baixas de 4a
ordem, janela a partir do marcador de estimulo, subtracao da linha de base,
normalizacao pelo pico) e acrescenta o que falta para julgar velocidade:
latencia ate o pico, tempo de subida 10-90%, largura a meia altura e tempo
de queda ate 50%.

Uso:  python mede_real.py <pasta Libreria> <saida csv>
"""
import os
import sys
import csv
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, filtfilt, resample_poly

FS = 500.0          # Hz depois da reamostragem
CORTE = 5.0         # Hz, passa-baixas (eventos sao de segundos)
JANELA = 60.0       # s depois do estimulo (o artigo olha 25 s; a cauda pede mais)
BASE = 1.0          # s antes do estimulo
MIN_LARG = 0.25     # s: abaixo disso o artigo considera artefato de movimento
CLIP = 0.99
ANTES, DEPOIS = 3.0, 15.0   # s guardados em torno do pico (o artigo usa +-3 s)
BUSCA = 25.0        # s: janela em que o pico e procurado (a do artigo)


def carrega(caminho):
    fs, y = wavfile.read(caminho)
    if y.ndim > 1:
        y = y[:, 0]
    clipado = np.mean(np.abs(y.astype(float)) >= CLIP * 32767) > 0.001
    y = y.astype(float)
    # reamostra para 500 Hz por fracao racional
    from fractions import Fraction
    f = Fraction(int(FS), int(fs)).limit_denominator(1000)
    y = resample_poly(y, f.numerator, f.denominator)
    b, a = butter(4, CORTE / (FS / 2), btype="low")
    return filtfilt(b, a, y), clipado


def eventos(caminho):
    ts = []
    if not os.path.exists(caminho):
        return ts
    for linha in open(caminho, encoding="utf-8", errors="ignore"):
        if linha.startswith("#") or "," not in linha:
            continue
        try:
            ts.append(float(linha.split(",")[1]))
        except (ValueError, IndexError):
            continue
    return ts


def mede(y, t0):
    """Caracteristicas da resposta que comeca em t0 (segundos)."""
    i0 = int(t0 * FS)
    ib = int(max(0, (t0 - BASE) * FS))
    i1 = int(min(len(y), (t0 + JANELA) * FS))
    if i0 <= ib or i1 - i0 < int(10 * FS):
        return None
    base = float(np.mean(y[ib:i0]))
    seg = y[i0:i1] - base
    ruido = float(np.std(y[ib:i0]))
    # pico = maior excursao dentro dos 25 s do artigo, com o sinal que domina
    busca = seg[:int(min(BUSCA, JANELA) * FS)]
    i_max, i_min = int(np.argmax(busca)), int(np.argmin(busca))
    if abs(busca[i_max]) >= abs(busca[i_min]):
        ip, amp, s = i_max, float(busca[i_max]), 1.0
    else:
        ip, amp, s = i_min, float(busca[i_min]), -1.0
    if abs(amp) < 5 * ruido or abs(amp) < 1.0:
        return None                      # sem resposta acima do ruido
    v = s * seg                          # resposta sempre positiva daqui em diante
    pico = abs(amp)

    def cruza(idx, alvo, passo):
        """Onde o traco cruza `alvo` indo de `idx` na direcao `passo`."""
        i = idx
        while 0 <= i < len(v):
            if (v[i] < alvo) if passo > 0 else (v[i] < alvo):
                return i
            i += passo
        return None

    i_sobe50 = cruza(ip, 0.5 * pico, -1)
    # A subida e medida a partir do VALE que precede o pico, nao da linha de
    # base: quando ha uma onda lenta por baixo (um VP), o traco ja esta acima
    # de 10% do pico muito antes da subida rapida, e o 10-90% media a onda
    # lenta inteira em vez da subida.
    jan = max(0, ip - int(12.0 * FS))
    i_vale = jan + int(np.argmin(v[jan:ip + 1])) if ip > jan else ip
    piso = v[i_vale]
    alt = pico - piso
    i_sobe10 = cruza(ip, piso + 0.1 * alt, -1)
    i_sobe90 = cruza(ip, piso + 0.9 * alt, -1)
    i_cai50 = cruza(ip, 0.5 * pico, +1)
    i_cai20 = cruza(ip, 0.2 * pico, +1)
    if i_sobe50 is None or i_sobe10 is None:
        return None
    larg = ((i_cai50 - i_sobe50) / FS) if i_cai50 else (len(v) - i_sobe50) / FS
    if larg < MIN_LARG:
        return None                      # artefato de movimento, como no artigo
    # traco alinhado ao pico e normalizado, como na Figura 3 do artigo
    ia, ib2 = ip - int(ANTES * FS), ip + int(DEPOIS * FS)
    alinhado = np.full(int((ANTES + DEPOIS) * FS), np.nan)
    o0, o1 = max(ia, 0), min(ib2, len(v))
    alinhado[o0 - ia:o1 - ia] = v[o0:o1] / pico
    return {
        "alinhado": alinhado,
        "latencia_s": ip / FS,
        "subida_10_90_s": (i_sobe90 - i_sobe10) / FS if i_sobe90 else np.nan,
        "largura_meia_s": larg,
        "queda_50_s": ((i_cai50 - ip) / FS) if i_cai50 else np.nan,
        "volta_20_s": ((i_cai20 - ip) / FS) if i_cai20 else np.nan,
        "voltou": 1.0 if i_cai20 else 0.0,
        "amplitude_contagens": pico,
        "snr": pico / max(ruido, 1e-9),
        "sinal": s,
    }


def estimulo_de(caminho):
    t = caminho.lower()
    for chave, nome in (("fire", "chama"), ("burn", "chama"), ("quema", "chama"),
                        ("cut", "corte"), ("corte", "corte"), ("touch", "toque"),
                        ("heat", "calor"), ("cold", "frio"), ("ice", "frio"),
                        ("water", "agua"), ("acid", "acido"), ("shock", "choque")):
        if chave in t:
            return nome
    return "nao identificado"


def main(raiz, saida):
    linhas = []
    for pasta, _, arquivos in os.walk(raiz):
        if "SpikerTools" in pasta:
            continue
        for arq in sorted(arquivos):
            if not arq.endswith(".wav"):
                continue
            cam = os.path.join(pasta, arq)
            ev = eventos(cam[:-4] + "-events.txt")
            if not ev:
                continue
            try:
                y, clipado = carrega(cam)
            except Exception as e:
                print("  (pulou %s: %s)" % (arq[:40], e))
                continue
            especie = os.path.relpath(pasta, raiz).split(os.sep)[0]
            for k, t0 in enumerate(ev):
                m = mede(y, t0)
                if m is None:
                    continue
                m.update({"especie": especie, "arquivo": arq, "evento": k + 1,
                          "clipado": int(clipado), "estimulo": estimulo_de(cam)})
                linhas.append(m)
    np.savez_compressed(saida[:-4] + "_tracos.npz",
                        tracos=np.array([l["alinhado"] for l in linhas]),
                        especie=np.array([l["especie"] for l in linhas]))
    campos = ["especie", "estimulo", "arquivo", "evento", "latencia_s",
              "subida_10_90_s", "largura_meia_s", "queda_50_s", "volta_20_s",
              "voltou", "amplitude_contagens", "snr", "sinal", "clipado"]
    with open(saida, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        for l in linhas:
            w.writerow({c: l[c] for c in campos})
    print("%d respostas medidas, de %d especies" %
          (len(linhas), len({l["especie"] for l in linhas})))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
