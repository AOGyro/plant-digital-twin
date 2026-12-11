"""Sequência da orvalhinha (Drosera) se fechando depois de um toque.

Roda sem janela visível: carrega a orvalhinha pelo menu do app, enquadra uma
folha da roseta vista de cima, toca a lâmina (ferramenta mão, mesmo caminho
do clique) e fotografa antes, com os tentáculos se curvando, com os
tentáculos fechados, com a lâmina enrolada, reabrindo e aberta de novo. A
física anda com o passo normal do app (tempo x1): os instantes são segundos
simulados depois do toque.

Também confere, sem desenhar, que:
  * a folha tocada curva os tentáculos (c > 0,9) em até 6 s depois do AP e
    enrola a lâmina (> 0,9) em até 25 s;
  * cada folha só começa a se mexer depois que o AP chega nela, e folhas
    sem AP ficam abertas;
  * reabre: tentáculos e lâmina voltam abaixo de 0,05 no fim;
  * a fisiologia não foi escrita pelo movimento (mesmo Em com e sem ele).

Grava capturas/drosera_toque.png (painel, sem texto dentro) e
capturas/drosera_t*.png (quadros soltos).

Uso:  python captura_drosera.py
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image
import glfw
import app as A
import visual as vi

AQUI = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(AQUI, "capturas")
os.makedirs(SAIDA, exist_ok=True)
L, H = 960, 720
LUZ = np.array([0.4, 1.0, 0.5])
ok = True


def diz(rot, cond, extra=""):
    global ok
    ok = ok and bool(cond)
    print(("ok   " if cond else "FALHA") + "  " + rot + ("  " + extra if extra else ""))


a = A.App(L, H, "media", visivel=False)
np.random.seed(11)
a._aplica_menu("especie:%d" % vi.IDX_DROSERA)
diz("a orvalhinha tem movimento de folha",
    isinstance(a.movimento, vi.MovimentoDrosera))
arv = a.arv
seg = arv.segmentos
folhas = [k for k, s in enumerate(seg) if s.folha]
cent = arv.centros()
LADO = np.array([0.55, 0.30, 0.78]) / np.linalg.norm([0.55, 0.30, 0.78])
# a folha da roseta mais voltada para a câmera
alvo_f = max(folhas, key=lambda f: float(np.dot(cent[f], LADO)))
print("toque na folha %d (pecíolo %d); %d folhas na roseta"
      % (alvo_f, seg[alvo_f].pai, len(folhas)))


def mira(alvo, de):
    alvo, de = np.asarray(alvo, float), np.asarray(de, float)
    f = alvo - de
    f /= np.linalg.norm(f)
    a.cam.pos = de
    a.cam.yaw = float(np.degrees(np.arctan2(f[2], f[0])))
    a.cam.pitch = float(np.degrees(np.arcsin(f[1])))


# de cima e um pouco de lado, para ver a lâmina e os tentáculos
s_alvo = seg[alvo_f]
c = s_alvo.ini + (s_alvo.fim - s_alvo.ini) * 0.5
dfol = (s_alvo.fim - s_alvo.ini) / np.linalg.norm(s_alvo.fim - s_alvo.ini)
de = c + dfol * 0.014 + np.array([0.0, 0.024, 0.0]) + LADO * 0.006
mira(c, de)


def quadro():
    a.ctx.clear(0.07, 0.09, 0.11)
    a.cena.desenha(a.cam.matriz(L / H), np.eye(4), a.dados_render(), None,
                   a.cam.pos, LUZ, a.anim_render())
    glfw.poll_events()
    d = a.ctx.screen.read(components=3, alignment=1)
    glfw.swap_buffers(a.win)
    return Image.frombytes("RGB", (L, H), d).transpose(Image.FLIP_TOP_BOTTOM)


def anda(seg_s):
    for _ in range(int(round(seg_s * 30))):
        a.passo_fisica(1 / 30)
        a.anima(1 / 30)


anda(1.0)
mv = a.movimento
k_alvo = list(mv.folhas).index(alvo_f)
fotos = [("antes do toque", quadro())]
a._tecla(None, ord(A.TECLAS_FERR[1]), 0, glfw.PRESS, 0)
a.alvo = alvo_f
t_toque = a.fisio.t / 1000.0
a._usa_evento()

marcos = [(2.0, "2 s: tentáculos se curvando da base para a ponta"),
          (6.0, "6 s: tentáculos fechados, lâmina começando a enrolar"),
          (25.0, "25 s: lâmina enrolada"),
          (75.0, "75 s: reabrindo"),
          (125.0, "125 s: aberta de novo")]
historico = []
pri_ap = np.full(len(mv.folhas), np.nan)
pri_mexe = np.full(len(mv.folhas), np.nan)
for t_marco, rot in marcos:
    while a.fisio.t / 1000.0 - t_toque < t_marco:
        anda(0.2)
        t = a.fisio.t / 1000.0 - t_toque
        ud = a.fisio.ultimo_disparo
        disp = np.maximum(ud[mv.folhas], ud[mv.pais]) / 1000.0 - t_toque
        novo = np.isnan(pri_ap) & (disp >= -1e-6)
        pri_ap[novo] = disp[novo]
        novo = np.isnan(pri_mexe) & ((mv.c > 0.02) | (mv.qd > 0.02))
        pri_mexe[novo] = t
        historico.append((t, mv.c[k_alvo], mv.qd[k_alvo]))
    fotos.append((rot, quadro()))
h = np.array(historico)
ap = pri_ap[k_alvo]
print("AP na folha tocada %.2f s depois do toque" % ap)
t90 = h[h[:, 1] > 0.9]
diz("tentáculos da folha tocada fecham em até 6 s depois do AP",
    len(t90) and t90[0, 0] - ap <= 6.0,
    "c > 0,9 em %.1f s" % (t90[0, 0] if len(t90) else -1))
l90 = h[h[:, 2] > 0.9]
diz("a lâmina enrola em até 25 s depois do AP",
    len(l90) and l90[0, 0] - ap <= 25.0,
    "lâmina > 0,9 em %.1f s" % (l90[0, 0] if len(l90) else -1))
com_ap = ~np.isnan(pri_ap)
cedo = com_ap & ~np.isnan(pri_mexe) & (pri_mexe < pri_ap - 0.21)
diz("cada folha só se mexe depois que o AP chega nela; sem AP fica aberta",
    not cedo.any() and np.all(np.isnan(pri_mexe[~com_ap])),
    "%d de %d folhas receberam o AP; %d sem AP ficaram abertas"
    % (com_ap.sum(), len(mv.folhas), (~com_ap).sum()))
diz("reabriu no fim (tentáculos e lâmina < 0,05)",
    mv.c.max() < 0.05 and mv.qd.max() < 0.05,
    "c máx %.2f, lâmina máx %.2f" % (mv.c.max(), mv.qd.max()))

w, hh = L // 2, H // 2
img = Image.new("RGB", (w * len(fotos) + 6 * (len(fotos) - 1), hh), (10, 12, 14))
for k, (rot, im) in enumerate(fotos):
    img.paste(im.resize((w, hh), Image.LANCZOS), (k * (w + 6), 0))
    im.save(os.path.join(SAIDA, "drosera_t%d.png" % k))
    print("  painel %d: %s" % (k, rot))
caminho = os.path.join(SAIDA, "drosera_toque.png")
img.save(caminho)
print(caminho)

# o movimento só lê a fisiologia: duas plantas iguais, uma com o movimento
# atualizado a cada passo e outra sem, têm de dar o mesmo Em
import fisiologia as fis
arv2 = A.pl.gera(semente=5, **A.pl.ESPECIES[vi.IDX_DROSERA]["geo"])
kw = dict(n=len(arv2.segmentos), vizinhos=arv2.grafo(), pos=arv2.centros(), semente=1)
p1, p2 = fis.Planta(**kw), fis.Planta(**kw)
mov = vi.MovimentoDrosera(arv2)
fol = [k for k, s in enumerate(arv2.segmentos) if s.folha][0]
p1.estimulo_mecanico(fol)
p2.estimulo_mecanico(fol)
for _ in range(8000):
    p1.passo(1.0)
    p2.passo(1.0)
    mov.atualiza(p2)
    mov.dados()
diz("o movimento não escreve na fisiologia", np.array_equal(p1.Em, p2.Em)
    and np.array_equal(p1.ultimo_disparo, p2.ultimo_disparo),
    "tentáculos máx %.2f" % mov.c.max())
glfw.terminate()
print("TUDO OK" if ok else "HOUVE FALHA")
sys.exit(0 if ok else 1)
