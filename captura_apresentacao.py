"""Gera as capturas do simulador usadas na apresentacao (06_Apresentacao\\figuras\\sim_*.png).

Sem interacao manual e sem janela visivel:
  - sim_janela_principal.png : quadro do modo narracao (narracao.py --teste, sem
    teleprompter) no passo 4: toque na folha, onda laranja subindo pelo ramo e o
    pico no osciloscopio.
  - sim_osciloscopio.png     : recorte do painel do osciloscopio, sem a linha de leituras (quadro 1920x1080, passo 8)
    (verde = sinal cru, ambar = apos SINC3).
  - sim_menu.png             : menu do Esc (especie e metodo de captura), recorte.
  - sim_eletrodos.png        : planta ate o ponto +, com referencia na base, - no caule e + junto da folha.
Uso:  .venv\\Scripts\\python captura_apresentacao.py
"""
import os
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
DEST = os.path.join(os.path.dirname(AQUI), "06_Apresentacao", "figuras")
TMP = os.path.join(AQUI, "capturas", "_apresentacao_tmp")
os.makedirs(TMP, exist_ok=True)
os.makedirs(DEST, exist_ok=True)
from PIL import Image

L, H = 1280, 720

# --- 1) quadro da narracao (sem teleprompter) ---------------------------------
bruto = os.path.join(TMP, "narr.png")
if not os.path.exists(bruto) or "--refaz" in sys.argv:
    subprocess.run([sys.executable, os.path.join(AQUI, "narracao.py"), "--teste", "150",
                    "--ocultar-texto", "--sem-painel", "--qualidade", "alta",
                    "--largura", str(L), "--altura", str(H), "--rapido", "0.5",
                    "--png", bruto, "--png-passo", "4", "--png-frac", "0.95",
                    "--saida", os.path.join(TMP, "saida")], check=True, timeout=600)
q = Image.open(bruto).convert("RGB")
q.save(os.path.join(DEST, "sim_janela_principal.png"))

# osciloscopio: quadro em 1920x1080 (passo 8, varios picos), onde o painel nao
# fica sobre a placa; recorte do painel
bruto2 = os.path.join(TMP, "narr1920_p8.png")
if not os.path.exists(bruto2) or "--refaz" in sys.argv:
    subprocess.run([sys.executable, os.path.join(AQUI, "narracao.py"), "--teste", "150",
                    "--ocultar-texto", "--sem-painel", "--qualidade", "alta",
                    "--largura", "1920", "--altura", "1080", "--rapido", "0.5",
                    "--png", bruto2, "--png-passo", "8", "--png-frac", "0.9",
                    "--saida", os.path.join(TMP, "saida")], check=True, timeout=600)
Image.open(bruto2).convert("RGB").crop((905, 830, 1905, 1044)).save(
    os.path.join(DEST, "sim_osciloscopio.png"))

# --- 2) eletrodos (recorte da captura existente) -------------------------------
import numpy as np
import glfw
import app as A

a = A.App(L, H, "alta", visivel=False)
# referencia na base, - no caule (~45 %), + junto da folha (segmento 7);
# vista da planta toda ate o ponto +, tres eletrodos e tres fios separados
a._aplica_menu("fios:3")
a.eletrodo = 7
a.cam.pos = np.array([0.14, 0.43, 0.95])
a.cam.yaw, a.cam.pitch = -90.0, -2.0
for _ in range(5):
    a.passo_fisica(1 / 30)
    a.anima(1 / 30)
a.cena.hud(np.zeros((H, L, 4), np.uint8))
a.ctx.clear(0.07, 0.09, 0.11)
a.cena.desenha(a.cam.matriz(L / H), np.eye(4), a.dados_render(), None,
               a.cam.pos, np.array([0.4, 1.0, 0.5]), a.anim_render())
glfw.poll_events()
d = a.ctx.screen.read(components=3, alignment=1)
glfw.swap_buffers(a.win)
Image.frombytes("RGB", (L, H), d).transpose(Image.FLIP_TOP_BOTTOM).crop(
    (320, 150, 920, 705)).save(os.path.join(DEST, "sim_eletrodos.png"))

# --- 3) menu do Esc ------------------------------------------------------------
a.cam.pos = np.array([0.80, 0.55, 0.95])
a.cam.yaw, a.cam.pitch = -142.0, -10.0
a._aplica_menu("especie:3")
a._aplica_menu("material:cobre")
a._aplica_menu("gel:nao")
a.menu = True
for _ in range(10):
    a.passo_fisica(1 / 30)
    a.anima(1 / 30)
a._img_hud = a.hud.desenha(a.estado_hud())
a.cena.hud(a._img_hud)
a.ctx.clear(0.07, 0.09, 0.11)
a.cena.desenha(a.cam.matriz(L / H), np.eye(4), a.dados_render(), a.alvo,
               a.cam.pos, np.array([0.4, 1.0, 0.5]), a.anim_render())
glfw.poll_events()
d = a.ctx.screen.read(components=3, alignment=1)
glfw.swap_buffers(a.win)
img = Image.frombytes("RGB", (L, H), d).transpose(Image.FLIP_TOP_BOTTOM)
img.save(os.path.join(TMP, "menu_inteiro.png"))
img.crop((350, 135, 932, 587)).save(os.path.join(DEST, "sim_menu.png"))
glfw.terminate()
print("ok", DEST)
