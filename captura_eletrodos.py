"""Gera capturas/eletrodos_2fios.png e eletrodos_3fios.png (sem janela)."""
import os
import sys
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import numpy as np
from PIL import Image
import glfw
import app as A

L, H = 1280, 720
a = A.App(L, H, "media", visivel=False)
# vista de cima e de lado: vaso, base da planta, fios e placa
a.cam.pos = np.array([0.16, 0.20, 0.36])
a.cam.yaw, a.cam.pitch = -100.0, -24.0
if len(sys.argv) > 1:
    a.cam.pos = np.array([float(x) for x in sys.argv[1:4]])
    a.cam.yaw, a.cam.pitch = float(sys.argv[4]), float(sys.argv[5])


def quadro():
    a.cena.hud(np.zeros((H, L, 4), np.uint8))      # sem painéis: só a cena
    a.ctx.clear(0.07, 0.09, 0.11)
    a.cena.desenha(a.cam.matriz(L / H), np.eye(4), a.dados_render(), None,
                   a.cam.pos, np.array([0.4, 1.0, 0.5]), a.anim_render())
    glfw.poll_events()
    d = a.ctx.screen.read(components=3, alignment=1)
    glfw.swap_buffers(a.win)
    return Image.frombytes("RGB", (L, H), d).transpose(Image.FLIP_TOP_BOTTOM)


os.makedirs(os.path.join(AQUI, "capturas"), exist_ok=True)
for fios in (2, 3):
    a._aplica_menu("fios:%d" % fios)
    for _ in range(3):
        a.passo_fisica(1 / 30)
        a.anima(1 / 30)
    img = quadro()
    saida = os.path.join(AQUI, "capturas", "eletrodos_%dfios.png" % fios)
    img.save(saida)
    print(saida)
glfw.terminate()
