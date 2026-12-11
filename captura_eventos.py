"""Grava eventos.png: um painel 2x2 com os efeitos das ferramentas.

Roda sem janela visivel, aplica as ferramentas pelos callbacks do app
e fotografa cada efeito no instante certo. Serve para conferir o
visual sem abrir a aplicacao e para gerar figura de apresentacao.

Uso:  python captura_eventos.py
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image, ImageDraw
import glfw
import app as A

L, H = 1100, 640
a = A.App(L, H, "alta", visivel=False)
a.cam.pos = np.array([0.92, 0.62, 1.05])
a.cam.yaw, a.cam.pitch = -142.0, -12.0

nomes = [f[0] for f in A.FERRAMENTAS]
cent = a.arv.centros()
folhas = [i for i, s in enumerate(a.arv.segmentos) if s.folha]


def na_tela(i):
    """Projeta o segmento e diz se ele cai na area livre de paineis."""
    mvp = a.cam.matriz(L / H)
    v = mvp @ np.array([*cent[i], 1.0])
    if v[3] <= 0:
        return None
    x = (v[0] / v[3] * 0.5 + 0.5) * L
    y = (0.5 - v[1] / v[3] * 0.5) * H
    if 0.32 * L < x < 0.70 * L and 0.10 * H < y < 0.45 * H:
        return (x, y)
    return None


visiveis = [i for i in folhas if na_tela(i)]
alto = max(visiveis, key=lambda i: cent[i][1])
meio = min(visiveis, key=lambda i: abs(cent[i][1] - np.median(cent[visiveis, 1])))
ramos = [i for i, s in enumerate(a.arv.segmentos)
         if not s.folha and s.ordem >= 2 and na_tela(i)]
ramo = max(ramos, key=lambda i: cent[i][1])
print("alvos visiveis: queima %d, folha %d, ramo %d" % (alto, meio, ramo))


def quadro():
    a._img_hud = a.hud.desenha(a.estado_hud())
    a.cena.hud(a._img_hud)
    a.ctx.clear(0.07, 0.09, 0.11)
    mvp = a.cam.matriz(L / H)
    a.cena.desenha(mvp, np.eye(4), a.dados_render(), a.alvo, a.cam.pos,
                   np.array([0.4, 1.0, 0.5]), a.anim_render())
    glfw.poll_events()
    d = a.ctx.screen.read(components=3, alignment=1)   # antes do swap
    glfw.swap_buffers(a.win)
    return Image.frombytes("RGB", (L, H), d).transpose(Image.FLIP_TOP_BOTTOM)


def anda(seg, alvo=None):
    for _ in range(int(seg * 30)):
        a.alvo = alvo
        a.passo_fisica(1 / 30)
        a.anima(1 / 30)


def olha_para(no, dist=0.26, lado=(0.75, 0.30, 0.60)):
    """Poe a camera perto do alvo, olhando para ele."""
    alvo = cent[no]
    d = np.array(lado, dtype=float)
    d /= np.linalg.norm(d)
    a.cam.pos = alvo + d * dist
    f = -d
    a.cam.yaw = float(np.degrees(np.arctan2(f[2], f[0])))
    a.cam.pitch = float(np.degrees(np.arcsin(f[1])))


def seleciona(nome):
    a._tecla(None, glfw.KEY_1 + nomes.index(nome), 0, glfw.PRESS, 0)


paineis = []

# 1) sacudida, pegando o meio da oscilação
seleciona("sacudir a planta")
a.alvo = meio
a._usa_evento()
anda(0.15, meio)      # auge da flexao: 1/4 do periodo de 1,7 Hz
paineis.append(("sacudir: a planta verga e o AP nasce nas pontas", quadro()))

anda(8.0)

# 2) isqueiro: carbonização e brasa
seleciona("isqueiro")
olha_para(alto, dist=0.42)
a.alvo = alto
a._mx, a._my = L / 2, H / 2
a._botao(None, glfw.MOUSE_BUTTON_LEFT, glfw.PRESS, 0)
anda(2.5, alto)
a._botao(None, glfw.MOUSE_BUTTON_LEFT, glfw.RELEASE, 0)
anda(3.5, None)          # a chama sai e o AP termina: fica o carvao
paineis.append(("isqueiro: o ponto fica carbonizado", quadro()))

anda(4.0)

# 3) folha arrancada, no meio da queda
seleciona("arrancar uma folha")
olha_para(meio, dist=0.62)
a.alvo = meio
a._usa_evento()
anda(0.9, None)
paineis.append(("arrancar: a folha cai e rebrota depois", quadro()))

anda(3.0)

# 4) taser: faísca azul
seleciona("taser")
olha_para(ramo, dist=0.52)
a.alvo = ramo
a._usa_evento()
anda(0.12, ramo)
paineis.append(("taser: descarga e faisca no ponto", quadro()))

# monta o painel
cols, rows = 2, 2
img = Image.new("RGB", (L * cols, H * rows), (10, 12, 14))
d = ImageDraw.Draw(img)
for k, (rot, q) in enumerate(paineis):
    x, y = (k % cols) * L, (k // cols) * H
    img.paste(q, (x, y))
    d.rectangle([x + 6, y + 6, x + 6 + 9 * len(rot), y + 30], fill=(8, 10, 12))
    d.text((x + 12, y + 12), rot, fill=(255, 200, 90))
saida = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eventos.png")
img.resize((1700, 990), Image.LANCZOS).save(saida)
print(saida)
