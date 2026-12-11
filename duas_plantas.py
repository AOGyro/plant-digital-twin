"""
Duas plantas no mesmo solo: estímulo na planta A, medida na planta B.

SEM CALIBRAÇÃO. Não há, na Libreria nem nos documentos de referência do TCC,
gravações de uma planta medida enquanto a vizinha é estimulada. A ferramenta
fica pronta para quando houver: os parâmetros do acoplamento (ACOPLAMENTO)
são valores de partida, não ajustados a nada.

Modelo do acoplamento (passivo, eletrotônico)
---------------------------------------------
O potencial de ação de A chega ao colo (o nó mais baixo do caule, junto do
solo). Ali, a despolarização do tecido aparece na superfície da raiz e empurra
corrente pelo solo até a raiz de B:

    tecido A ── dupla camada raiz–solo A ── solo ── dupla camada raiz–solo B ── tecido B
                  (R_raiz ∥ C_dl)          R_solo          (R_raiz ∥ C_dl)

Como a dupla camada é capacitiva, o caminho é um passa-altas: passa as
variações (a subida do AP), não o nível contínuo. Implementação: a diferença
entre as despolarizações dos dois colos passa por um passa-altas de primeira
ordem (constante TAU_DL) e por uma condutância G_SOLO (mS/cm² equivalentes),
e entra como corrente injetada (i_ext) no colo de B, com sinal oposto no de A.
Em B a corrente se espalha pelo acoplamento eletrotônico normal do modelo;
se for forte o bastante para levar o colo ao limiar, B dispara um AP próprio
(o modelo decide, não há regra imposta).

Função de transferência
-----------------------
Dois jeitos, ambos no modo "--modo identifica":
  * analítica do acoplamento: H_ac(s) = G_SOLO · s·TAU_DL / (1 + s·TAU_DL);
  * medida no sistema inteiro (acoplamento + espalhamento em B + eletrodo):
    injeta-se em A um sinal pseudoaleatório pequeno (abaixo do limiar) e
    estima-se H(f) = S_AB(f) / S_AA(f) pela densidade espectral cruzada
    (Welch), com a coerência γ²(f) dizendo onde a estimativa vale.
No modo "--modo impulso" o estímulo é real (chama ou toque em A) e saem os
traços dos dois eletrodos, o atraso e a razão de amplitudes.

Uso (a partir de 06_GemeoDigital):
  python duas_plantas.py --modo impulso   --especie Mimosa --estimulo chama
  python duas_plantas.py --modo identifica --especie Ocimum
  python duas_plantas.py --modo impulso --g-solo 0      (controle: sem acoplamento)
Saída: duas_plantas_<modo>_<espécie>.npz e .png em resultados_duas_plantas/
"""
import argparse
import json
import os
import sys

import numpy as np
from scipy.signal import welch, csd

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(AQUI, "validacao"))
import planta as pl                                        # noqa: E402
import fisiologia as fis                                   # noqa: E402
from mede_gemeo import como_o_spikerbox, eletrodo_e_alvo   # noqa: E402

# valores de partida, NÃO calibrados
ACOPLAMENTO = {
    "G_SOLO": 0.02,      # mS/cm² equivalentes: força do caminho solo–raiz
    "TAU_DL": 2000.0,    # ms: constante de tempo da dupla camada raiz–solo
    "K_RAIZ": 1.0,       # fração da despolarização do colo que chega à raiz
}
CURTO = {"Ocimum": "Ocimum (manjericão)", "Mentha": "Mentha (hortelã)",
         "Solanum": "Solanum (tomate)", "Mimosa": "Mimosa pudica",
         "Drosera": "Drosera (orvalhinha)"}


def nova_planta(esp, semente, variab):
    arv = pl.gera(semente=semente, **esp["geo"])
    viz, cent, mapa = arv.grafo_fino(0.01)
    p = fis.Planta(n=len(cent), vizinhos=viz, pos=cent, v_ap=esp["v_ap"],
                   semente=semente + 1, prm=dict(esp.get("fisiologia", {})),
                   variab=variab)
    colo = int(np.argmin(cent[:, 1]))          # nó mais baixo: junto do solo
    return arv, viz, cent, mapa, p, colo


class Solo:
    """Caminho passivo colo A -> solo -> colo B.

    A ligação entra como CONDUTÂNCIA na equação de equilíbrio de cada colo
    (estável para qualquer G_SOLO), em série com a dupla camada raiz–solo,
    representada por um capacitor cuja tensão vc carrega com constante TAU_DL.
    A diferença x = K_RAIZ·(desp. A − desp. B) − vc é o que move corrente:
    em regime ela se anula (passa-altas), como num caminho com capacitor.
    """

    def __init__(self, a, colo_a, b, colo_b, g, tau, k):
        self.a, self.b, self.ca, self.cb = a, b, colo_a, colo_b
        self.g, self.tau, self.k = g, tau, k
        self.vc = 0.0
        for p in (a, b):
            p.g_ext = np.zeros(p.n)
            p.e_ext = np.zeros(p.n)

    def passo(self, dt):
        da = self.a.Em[self.ca] - self.a.em0[self.ca]
        db = self.b.Em[self.cb] - self.b.em0[self.cb]
        x = self.k * (da - db) - self.vc
        # cada colo é puxado, pela condutância g, para o potencial que anula x
        self.a.g_ext[self.ca] = self.g
        self.a.e_ext[self.ca] = self.a.Em[self.ca] - x
        self.b.g_ext[self.cb] = self.g
        self.b.e_ext[self.cb] = self.b.Em[self.cb] + x
        self.vc += x * dt / self.tau
        return self.g * x                       # µA/cm² que atravessa o solo


def roda(args):
    esp = next(e for e in pl.ESPECIES if e["nome"] == CURTO[args.especie])
    variab = None if args.deterministico else fis.VARIAB_PADRAO
    arvA, vizA, centA, mapaA, A, coloA = nova_planta(esp, args.semente, variab)
    arvB, vizB, centB, mapaB, B, coloB = nova_planta(esp, args.semente + 100, variab)
    eA, alvoA, dA = eletrodo_e_alvo(arvA, vizA, centA, mapaA, args.dist_cm, args.semente)
    # em B o eletrodo fica no caule, a --altura-b-cm do solo (padrão 2 cm: a
    # base do caule, onde o PhytoNode põe um dos eletrodos). Longe do colo o
    # espalhamento passivo não chega ao eletrodo: só um AP próprio de B chegaria.
    hB = np.linalg.norm(centB - centB[coloB], axis=1)
    folhaB = arvB.eh_folha()[mapaB]
    eB = int(np.argmin(np.abs(hB - args.altura_b_cm / 100.0) + 1e3 * folhaB))
    solo = Solo(A, coloA, B, coloB, args.g_solo, args.tau_dl, args.k_raiz)
    dt = 1.0
    n_pre, n_pos = int(args.pre * 1000), int(args.pos * 1000)
    n = n_pre + n_pos
    if args.modo == "impulso":
        # a frente leva minutos até o colo (recrutamento nó a nó): roda até o
        # pulso passar pelo colo de A e mais 40 s, com teto de --max-s
        n = n_pre + int(args.max_s * 1000)
    vA, vB, iS, colA, colB = (np.empty(n) for _ in range(5))
    fim = n
    rng = np.random.default_rng(args.semente + 7)
    sinal = None
    if args.modo == "identifica":
        # sequência pseudoaleatória lenta (troca a cada 200 ms), pequena
        # para não disparar AP: identifica a parte LINEAR do caminho
        trocas = rng.choice([-1.0, 1.0], size=n // 200 + 1)
        sinal = np.repeat(trocas, 200)[:n] * args.amp_ident
    for k in range(n):
        if args.modo == "impulso" and k == n_pre:
            if args.estimulo == "chama":
                A.estimulo_termico(alvoA, delta=28.0)
            else:
                A.estimulo_mecanico(alvoA, forca=1.0)
        if sinal is not None:
            A.i_ext[coloA] += sinal[k] - (sinal[k - 1] if k else 0.0)
        iS[k] = solo.passo(dt)
        A.passo(dt)
        B.passo(dt)
        vA[k] = A.potencial_extracelular(eA)
        vB[k] = B.potencial_extracelular(eB)
        colA[k] = A.Em[coloA] - A.em0[coloA]
        colB[k] = B.Em[coloB] - B.em0[coloB]
        if args.modo == "impulso" and fim == n and k > n_pre and colA[k] > 20.0:
            fim = min(n, k + 40000)
            k_colo_a = k
        if (args.modo == "impulso" and fim < n and colB[k] > 20.0
                and not getattr(B, "_ja_estendeu", False)):
            # B disparou um AP próprio: espera ele chegar ao eletrodo de B
            B._ja_estendeu = True
            fim = min(n, k + int((hB[eB] / B.v_ap * 2.5 + 30.0) * 1000))
        if k + 1 >= fim:
            break
    m = k + 1
    vA, vB, iS, colA, colB = vA[:m], vB[:m], iS[:m], colA[:m], colB[:m]
    if args.modo == "impulso" and fim == n:
        print("aviso: o pulso não chegou ao colo de A em %.0f s" % args.max_s)
    return dict(vA=vA, vB=vB, i_solo=iS, colo_A=colA, colo_B=colB, sinal=sinal,
                dt_ms=dt, n_pre=n_pre, eletrodo_A=eA, eletrodo_B=eB, alvo_A=alvoA,
                dist_A_m=dA, ap_em_B=bool(np.max(colB + B.em0[coloB]) > fis.LIMIAR_DISPARO))


def _h(x, y, fs):
    nps = int(min(len(x) // 8, 2 ** 15))
    f, sxx = welch(x, fs=fs, nperseg=nps)
    _, sxy = csd(x, y, fs=fs, nperseg=nps)
    _, syy = welch(y, fs=fs, nperseg=nps)
    return f, sxy / np.maximum(sxx, 1e-30), np.abs(sxy) ** 2 / np.maximum(sxx * syy, 1e-30)


def funcao_transferencia(r, args):
    """H(f) do colo de A (despolarização) até o colo de B e até o eletrodo de B."""
    fs = 1000.0 / r["dt_ms"]
    x = r["colo_A"] - np.mean(r["colo_A"])
    f, H_colo, c_colo = _h(x, r["colo_B"] - np.mean(r["colo_B"]), fs)
    _, H_el, c_el = _h(x, r["vB"] - np.mean(r["vB"]), fs)
    s = 2j * np.pi * f * 1e-3                  # rad/ms, porque TAU_DL está em ms
    H_ac = args.k_raiz * args.g_solo * s * args.tau_dl / (1 + s * args.tau_dl)
    return f, H_colo, c_colo, H_el, c_el, H_ac


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", choices=["impulso", "identifica"], default="impulso")
    ap.add_argument("--especie", default="Mimosa", choices=list(CURTO))
    ap.add_argument("--estimulo", default="chama", choices=["chama", "toque"])
    ap.add_argument("--dist-cm", type=float, default=5.0)
    ap.add_argument("--altura-b-cm", type=float, default=2.0,
                    help="altura do eletrodo de B acima do solo (cm)")
    ap.add_argument("--pre", type=float, default=5.0)
    ap.add_argument("--pos", type=float, default=60.0)
    ap.add_argument("--max-s", type=float, default=900.0,
                    help="teto da janela no modo impulso (s)")
    ap.add_argument("--semente", type=int, default=1)
    ap.add_argument("--g-solo", type=float, default=ACOPLAMENTO["G_SOLO"])
    ap.add_argument("--tau-dl", type=float, default=ACOPLAMENTO["TAU_DL"])
    ap.add_argument("--k-raiz", type=float, default=ACOPLAMENTO["K_RAIZ"])
    ap.add_argument("--amp-ident", type=float, default=2.0,
                    help="µA/cm² do sinal pseudoaleatório (modo identifica)")
    ap.add_argument("--deterministico", action="store_true")
    a = ap.parse_args()
    if a.modo == "identifica" and a.pos < 300:
        a.pos = 600.0                               # 10 min para a estimativa espectral
    r = roda(a)
    out = os.path.join(AQUI, "resultados_duas_plantas")
    os.makedirs(out, exist_ok=True)
    base = os.path.join(out, "duas_plantas_%s_%s_g%g" % (a.modo, a.especie, a.g_solo))
    extra = {}
    if a.modo == "identifica":
        f, Hc, cc, He, ce, H_ac = funcao_transferencia(r, a)
        extra = dict(f_hz=f, H=Hc, coerencia=cc, H_eletrodo=He, coerencia_eletrodo=ce,
                     H_acoplamento=H_ac)
        for x in (0.01, 0.03, 0.1, 0.3, 1.0):
            q = int(np.argmin(np.abs(f - x)))
            print("  %.2f Hz: colo A->colo B |H| %.3g (coer. %.2f) | ->eletrodo B %.3g mV/mV (coer. %.2f)"
                  % (f[q], abs(Hc[q]), cc[q], abs(He[q]), ce[q]))
    np.savez_compressed(base + ".npz", **{k: v for k, v in r.items() if v is not None},
                        **extra, parametros=json.dumps(vars(a)))
    # resumo
    t = (np.arange(len(r["vA"])) - r["n_pre"]) * r["dt_ms"] / 1000.0
    pa = np.ptp(r["vA"][r["n_pre"]:]); pb = np.ptp(r["vB"][r["n_pre"]:])
    print("A: pico-a-pico %.3f mV | B: %.4f mV | razão B/A %.2e | AP em B: %s"
          % (pa, pb, pb / max(pa, 1e-12), r["ap_em_B"]))
    if a.modo == "impulso":
        ta = t[r["n_pre"] + int(np.argmax(np.abs(r["vA"][r["n_pre"]:] - r["vA"][0])))]
        tb = t[r["n_pre"] + int(np.argmax(np.abs(r["vB"][r["n_pre"]:] - r["vB"][0])))]
        print("pico em A: %.1f s | pico em B: %.1f s" % (ta, tb))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.rcParams.update({"font.size": 16})
        if a.modo == "impulso":
            fig, ax = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
            ax[0].plot(t, r["vA"], "k", lw=2); ax[0].set_ylabel("A (mV)")
            ax[1].plot(t, r["vB"], "b", lw=2); ax[1].set_ylabel("B (mV)")
            ax[1].set_xlabel("tempo (s)")
        else:
            fig, ax = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
            ok = (extra["f_hz"] > 0) & (extra["f_hz"] < 5)
            ax[0].loglog(extra["f_hz"][ok], np.abs(extra["H"][ok]), "k", lw=2)
            ax[0].set_ylabel("|H| colo A → colo B")
            ax[1].semilogx(extra["f_hz"][ok], extra["coerencia"][ok], "b", lw=2)
            ax[1].set_ylabel("coerência"); ax[1].set_xlabel("frequência (Hz)")
        fig.tight_layout(); fig.savefig(base + ".png", dpi=120)
    except ImportError:
        pass
    print("salvo:", base + ".npz")


if __name__ == "__main__":
    main()
