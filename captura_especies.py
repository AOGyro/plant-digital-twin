"""Grava uma captura de cada espécie e a sequência da mimosa fechando.

Roda sem janela visível. Para cada espécie do menu (planta.ESPECIES) troca a
planta pelo próprio menu do app (mesmo caminho do clique), enquadra a planta
inteira e um detalhe da folha, e grava:

    capturas/especie_<i>_<nome>.png      planta inteira + detalhe da folha
    capturas/especies.png                as cinco lado a lado
    capturas/mimosa_toque.png            antes / fechando / fechada / reabrindo

Também mede o fps de desenho de cada espécie (só a cena 3D, sem HUD nem
física), na qualidade pedida.

Uso:  python captura_especies.py [--qualidade baixa|media|alta] [--so-fps]
"""
import argparse
import os
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image, ImageDraw
import glfw
import app as A

AQUI = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(AQUI, "capturas")
L, H = 960, 720
LUZ = np.array([0.4, 1.0, 0.5])

p = argparse.ArgumentParser()
p.add_argument("--qualidade", default="media", choices=["baixa", "media", "alta"])
p.add_argument("--sufixo", default="")
p.add_argument("--so-fps", action="store_true")
arg = p.parse_args()
os.makedirs(SAIDA, exist_ok=True)

a = A.App(L, H, arg.qualidade, visivel=False)


def quadro():
    a.ctx.clear(0.07, 0.09, 0.11)
    mvp = a.cam.matriz(L / H)
    a.cena.desenha(mvp, np.eye(4), a.dados_render(), None, a.cam.pos, LUZ,
                   a.anim_render())
    glfw.poll_events()
    d = a.ctx.screen.read(components=3, alignment=1)
    glfw.swap_buffers(a.win)
    return Image.frombytes("RGB", (L, H), d).transpose(Image.FLIP_TOP_BOTTOM)


def mira(alvo, de):
    """Câmera em `de`, olhando para `alvo`."""
    alvo, de = np.asarray(alvo, float), np.asarray(de, float)
    f = alvo - de
    f /= np.linalg.norm(f)
    a.cam.pos = de
    a.cam.yaw = float(np.degrees(np.arctan2(f[2], f[0])))
    a.cam.pitch = float(np.degrees(np.arcsin(f[1])))


LADO = np.array([0.55, 0.32, 0.78]) / np.linalg.norm([0.55, 0.32, 0.78])


def enquadra_planta(fator=1.45):
    pts = np.array([s.fim for s in a.arv.segmentos] + [[0, -0.06, 0]])
    lo, hi = pts.min(0), pts.max(0)
    c = (lo + hi) / 2
    r = max(np.linalg.norm(hi - lo) / 2, 0.08)
    mira(c, c + LADO * r * fator)


def enquadra_folha(dist):
    """Detalhe: a folha mais voltada para a câmera, na metade de cima."""
    cent = a.arv.centros()
    folhas = [k for k, s in enumerate(a.arv.segmentos) if s.folha]
    alto = np.median(cent[folhas, 1])
    cand = [k for k in folhas if cent[k, 1] >= alto] or folhas
    k = max(cand, key=lambda f: float(np.dot(cent[f], LADO)))
    s = a.arv.segmentos[k]
    alvo = s.ini + (s.fim - s.ini) * 0.55
    d = LADO + np.array([0.0, 0.35, 0.0])
    mira(alvo, alvo + d / np.linalg.norm(d) * dist)
    return k


def anda(seg):
    for _ in range(int(round(seg * 30))):
        a.passo_fisica(1 / 30)
        a.anima(1 / 30)


def carrega(i, semente=11):
    np.random.seed(semente)          # o menu sorteia a semente da planta
    a._aplica_menu("especie:%d" % i)
    anda(0.5)


def mede_fps(n=240):
    a.ctx.finish()
    t0 = time.perf_counter()
    for _ in range(n):
        a.ctx.clear(0.07, 0.09, 0.11)
        a.cena.desenha(a.cam.matriz(L / H), np.eye(4), a.dados_render(), None,
                       a.cam.pos, LUZ, a.anim_render())
        glfw.swap_buffers(a.win)
    a.ctx.finish()
    return n / (time.perf_counter() - t0)


glfw.swap_interval(0)
nomes = [e["nome"] for e in A.pl.ESPECIES]
lado_a_lado = []
for i, nome in enumerate(nomes):
    carrega(i)
    enquadra_planta(1.9 if i == 4 else 1.45)
    fps = mede_fps()
    ntri = getattr(a, "n_triangulos", None)
    print("%-22s %4d seg.  %6.0f fps (só desenho, %s)%s"
          % (nome, a.n_seg, fps, arg.qualidade,
             "" if ntri is None else "  %d triângulos" % ntri))
    if arg.so_fps:
        continue
    inteira = quadro()
    enquadra_folha(0.07 if i == 4 else 0.15)
    detalhe = quadro()
    img = Image.new("RGB", (L * 2, H), (10, 12, 14))
    img.paste(inteira, (0, 0))
    img.paste(detalhe, (L, 0))
    seguro = nome.split(" ")[0].lower()
    caminho = os.path.join(SAIDA, "especie_%d_%s%s.png" % (i, seguro, arg.sufixo))
    img.save(caminho)
    print("   ", caminho)
    lado_a_lado.append(inteira)

if not arg.so_fps:
    w = L // 2
    hh = H // 2
    img = Image.new("RGB", (w * 5, hh), (10, 12, 14))
    for k, im in enumerate(lado_a_lado):
        img.paste(im.resize((w, hh), Image.LANCZOS), (k * w, 0))
    caminho = os.path.join(SAIDA, "especies%s.png" % arg.sufixo)
    img.save(caminho)
    print(caminho)
glfw.terminate()
