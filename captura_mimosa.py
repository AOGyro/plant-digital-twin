"""Sequência da Mimosa pudica fechando depois de um toque.

Roda sem janela visível: carrega a mimosa pelo menu do app, enquadra um ramo
com folhas, toca (ferramenta mão, mesmo caminho do clique) a base de uma
folha e fotografa antes, durante o fechamento, fechada e reabrindo. A física
anda com o passo normal do app (tempo ×1), então os instantes das fotos são
segundos simulados depois do toque.

Também confere, sem desenhar, que:
  * as folhas do ramo tocado fecham (c > 0,9) em até ~3 s depois do AP;
  * folhas longe do toque só fecham depois que o AP chega nelas;
  * reabrem: c volta abaixo de 0,1 depois do tempo de reabertura;
  * a fisiologia não foi escrita pelo movimento (mesmo Em com e sem ele).

Grava capturas/mimosa_toque.png (painel) e capturas/mimosa_t*.png.

Uso:  python captura_mimosa.py
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image, ImageDraw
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
a._aplica_menu("especie:%d" % vi.IDX_MIMOSA)
diz("a mimosa tem movimento de folha", a.movimento is not None)
arv = a.arv
cent = arv.centros()
folhas = [k for k, s in enumerate(arv.segmentos) if s.folha]
seg = arv.segmentos

# folha bem visível: na metade de cima, quase horizontal, do lado de fora
alto = np.median(cent[folhas, 1])
LADO = np.array([0.55, 0.30, 0.78]) / np.linalg.norm([0.55, 0.30, 0.78])


def nota(f):
    d = seg[f].fim - seg[f].ini
    d = d / np.linalg.norm(d)
    return (cent[f, 1] >= alto, abs(d[1]) < 0.55, float(np.dot(cent[f], LADO)))


alvo_f = max(folhas, key=nota)
ramo = seg[alvo_f].pai
print("toque na folha %d (ramo %d)" % (alvo_f, ramo))


def mira(alvo, de):
    alvo, de = np.asarray(alvo, float), np.asarray(de, float)
    f = alvo - de
    f /= np.linalg.norm(f)
    a.cam.pos = de
    a.cam.yaw = float(np.degrees(np.arctan2(f[2], f[0])))
    a.cam.pitch = float(np.degrees(np.arcsin(f[1])))


# câmera de lado e de cima da folha (de lado só se via a lâmina de perfil)
s_alvo = seg[alvo_f]
dfol = (s_alvo.fim - s_alvo.ini) / np.linalg.norm(s_alvo.fim - s_alvo.ini)
lado = np.cross(dfol, [0.0, 1.0, 0.0])
if np.dot(lado, LADO) < 0:
    lado = -lado
lado = lado / np.linalg.norm(lado) + np.array([0.0, 0.85, 0.0])
c = s_alvo.ini + (s_alvo.fim - s_alvo.ini) * 0.45 - np.array([0.0, 0.025, 0.0])
mira(c, c + lado / np.linalg.norm(lado) * 0.19)
_m = a.cam.matriz(L / H)
for _p in (s_alvo.ini, s_alvo.fim):
    _v = _m @ np.array([*_p, 1.0])
    print("folha na tela: (%.0f, %.0f) a %.2f m" % ((_v[0] / _v[3] * 0.5 + 0.5) * L,
                                                    (0.5 - _v[1] / _v[3] * 0.5) * H, _v[3]))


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
idx_mov = {f: k for k, f in enumerate(a.movimento.folhas)}
fotos = [("antes do toque", quadro())]
# toque com a mão na folha (mesmo caminho do clique)
a._tecla(None, ord(A.TECLAS_FERR[1]), 0, glfw.PRESS, 0)
a.alvo = alvo_f
t_toque = a.fisio.t / 1000.0
a._usa_evento()


marcos = [(0.8, "0,8 s: fechando"), (3.0, "3 s: fechada, pecíolo caído"),
          (25.0, "25 s: reabrindo"), (60.0, "60 s: a tocada reabriu; o AP chegou a outras folhas")]
historico = []
mv = a.movimento
pri_ap = np.full(len(mv.folhas), np.nan)      # 1º AP (folha ou ramo) depois do toque
pri_fecha = np.full(len(mv.folhas), np.nan)   # 1º instante com c > 0,05
for t_marco, rot in marcos:
    while a.fisio.t / 1000.0 - t_toque < t_marco:
        anda(0.2)
        t = a.fisio.t / 1000.0 - t_toque
        ud = a.fisio.ultimo_disparo
        disp = np.maximum(ud[mv.folhas], ud[mv.pais]) / 1000.0 - t_toque
        novo = np.isnan(pri_ap) & (disp >= -1e-6)
        pri_ap[novo] = disp[novo]
        novo = np.isnan(pri_fecha) & (mv.c > 0.05)
        pri_fecha[novo] = t
        historico.append((t, mv.c[idx_mov[alvo_f]], mv.qd[idx_mov[alvo_f]]))
    fotos.append((rot, quadro()))
h = np.array(historico)
ap = (a.fisio.ultimo_disparo[alvo_f] / 1000.0) - t_toque
print("AP na folha tocada %.2f s depois do toque" % ap)
fech = h[h[:, 1] > 0.9]
diz("a folha tocada fecha em até 3 s depois do AP",
    len(fech) and fech[0, 0] - ap <= 3.0,
    "fechou (c>0,9) em %.1f s" % (fech[0, 0] if len(fech) else -1))
diz("e o pecíolo caiu", h[:, 2].max() > 0.9, "queda máx %.2f" % h[:, 2].max())
com_ap = ~np.isnan(pri_ap)
sem_ap = np.isnan(pri_ap)
cedo = com_ap & ~np.isnan(pri_fecha) & (pri_fecha < pri_ap - 0.21)
diz("cada folha só começa a fechar depois que o AP chega nela",
    not cedo.any() and np.all(np.isnan(pri_fecha[sem_ap])),
    "%d de %d folhas receberam o AP (a última aos %.0f s); %d sem AP ficaram abertas"
    % (com_ap.sum(), len(mv.folhas), np.nanmax(pri_ap), sem_ap.sum()))
diz("reabriu (c < 0,1 aos 60 s)", h[-1, 1] < 0.1, "c = %.2f" % h[-1, 1])

# painel
w, hh = L // 2, H // 2
# sem texto dentro da figura: os instantes estão na legenda e no nome
img = Image.new("RGB", (w * len(fotos) + 6 * (len(fotos) - 1), hh), (10, 12, 14))
for k, (rot, im) in enumerate(fotos):
    img.paste(im.resize((w, hh), Image.LANCZOS), (k * (w + 6), 0))
    print("  painel %d: %s" % (k, rot))
    im.save(os.path.join(SAIDA, "mimosa_t%d.png" % k))
caminho = os.path.join(SAIDA, "mimosa_toque.png")
img.save(caminho)
print(caminho)

# o movimento só lê a fisiologia: duas plantas iguais, uma com o movimento
# atualizado a cada passo e outra sem, têm de dar o mesmo Em
import fisiologia as fis
arv2 = A.pl.gera(semente=5, **A.pl.ESPECIES[3]["geo"])
p1 = fis.Planta(n=len(arv2.segmentos), vizinhos=arv2.grafo(), pos=arv2.centros(), semente=1)
p2 = fis.Planta(n=len(arv2.segmentos), vizinhos=arv2.grafo(), pos=arv2.centros(), semente=1)
mov = vi.MovimentoMimosa(arv2)
fol = [k for k, s in enumerate(arv2.segmentos) if s.folha][0]
p1.estimulo_mecanico(fol)
p2.estimulo_mecanico(fol)
for _ in range(6000):
    p1.passo(1.0)
    p2.passo(1.0)
    mov.atualiza(p2)
    mov.dados()
diz("o movimento não escreve na fisiologia", np.array_equal(p1.Em, p2.Em)
    and np.array_equal(p1.ultimo_disparo, p2.ultimo_disparo),
    "fechamento máx %.2f" % mov.c.max())
glfw.terminate()
print("TUDO OK" if ok else "HOUVE FALHA")
sys.exit(0 if ok else 1)
