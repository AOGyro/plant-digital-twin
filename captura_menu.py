"""Fotografa a tela com o menu aberto e com o inventario novo."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image, ImageDraw
import glfw
import app as A

L, H = 1280, 720
a = A.App(L, H, "media", visivel=False)
a.cam.pos = np.array([0.80, 0.55, 0.95])
a.cam.yaw, a.cam.pitch = -142.0, -10.0


def quadro():
    a._img_hud = a.hud.desenha(a.estado_hud())
    a.cena.hud(a._img_hud)
    a.ctx.clear(0.07, 0.09, 0.11)
    a.cena.desenha(a.cam.matriz(L / H), np.eye(4), a.dados_render(), a.alvo,
                   a.cam.pos, np.array([0.4, 1.0, 0.5]), a.anim_render())
    glfw.poll_events()
    d = a.ctx.screen.read(components=3, alignment=1)
    glfw.swap_buffers(a.win)
    return Image.frombytes("RGB", (L, H), d).transpose(Image.FLIP_TOP_BOTTOM)


def anda(seg):
    for _ in range(int(seg * 30)):
        a.passo_fisica(1 / 30)
        a.anima(1 / 30)


# 1) inventário novo, com a agulha selecionada e intensidade visível
nomes = [f["nome"] for f in A.FERRAMENTAS]
a._tecla(None, ord(A.TECLAS_FERR[nomes.index("agulha")]), 0, glfw.PRESS, 0)
a._mx, a._my = L * 0.46, H * 0.42
anda(1.0)
p1 = quadro()

# 2) menu aberto, com cobre sem gel para o rodapé mostrar o efeito
a._aplica_menu("material:cobre")
a._aplica_menu("gel:nao")
a.menu = True
anda(0.2)
p2 = quadro()

img = Image.new("RGB", (L, H * 2 + 8), (10, 12, 14))
img.paste(p1, (0, 0))
img.paste(p2, (0, H + 8))
d = ImageDraw.Draw(img)
for y, rot in ((6, "inventario de interacao (agulha selecionada, 1.0x)"),
               (H + 14, "menu do Esc: planta e metodo de captura")):
    d.rectangle([6, y, 6 + 9 * len(rot), y + 20], fill=(8, 10, 12))
    d.text((12, y + 4), rot, fill=(255, 200, 90))
saida = os.path.join(os.path.dirname(os.path.abspath(__file__)), "menu.png")
img.resize((980, int((H * 2 + 8) * 980 / L)), Image.LANCZOS).save(saida)
print(saida)
