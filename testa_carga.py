"""Confere a tela de carregamento da troca de planta, com a janela de verdade.

Abre o app visível, roda o laço principal e, por um roteiro chamado a cada
quadro, abre o menu do Esc e clica numa espécie. Durante a carga confere que
a janela continua desenhando (intervalo entre quadros), que o Windows não a
marca como "Não respondendo" (IsHungAppWindow, consultado de outra thread),
que cliques de ferramenta e teclas são ignorados, e fotografa a tela de
carregamento. No fim confere a planta nova e aplica um estímulo nela.

Uso:  python testa_carga.py            (troca de planta completa)
      python testa_carga.py fecha      (fecha a janela no meio da carga)
"""
import ctypes
import os
import sys
import threading
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import glfw
from PIL import Image
import app as A

AQUI = os.path.dirname(os.path.abspath(__file__))
L, H = 1280, 720
P, R = glfw.PRESS, glfw.RELEASE
ESPECIE = 3                                    # Mimosa pudica
modo = sys.argv[1] if len(sys.argv) > 1 else "troca"
ok = True


def diz(rot, cond, extra=""):
    global ok
    ok = ok and bool(cond)
    print(("ok   " if cond else "FALHA") + "  " + rot + ("  " + extra if extra else ""))


t_abre = time.perf_counter()
a = A.App(L, H, "media", visivel=True)
print("abertura (com tela de carga): %.2f s" % (time.perf_counter() - t_abre))
diz("a primeira planta foi carregada", hasattr(a, "fisio") and a.carga is None)

# --- vigia de "Não respondendo", numa thread à parte ---------------------
hwnd = glfw.get_win32_window(a.win)
travou = []
vigiando = [True]


def vigia():
    while vigiando[0]:
        if ctypes.windll.user32.IsHungAppWindow(hwnd):
            travou.append(time.perf_counter())
        time.sleep(0.05)


threading.Thread(target=vigia, daemon=True).start()

# --- roteiro do teste ----------------------------------------------------
st = {"fase": "espera", "t0": time.perf_counter(), "quadros": [],
      "fotos": {}, "alvos_foto": [0.15, 0.45, 0.80], "progresso": []}


def foto():
    d = a.ctx.screen.read(components=3, alignment=1)
    return Image.frombytes("RGB", (a.larg, a.alt), d).transpose(Image.FLIP_TOP_BOTTOM)


def roteiro(app):
    agora = time.perf_counter()
    t = agora - st["t0"]
    f = st["fase"]
    if f == "espera" and t > 1.0:
        app._tecla(None, glfw.KEY_ESCAPE, 0, P, 0)           # abre o menu
        st["fase"] = "menu"
    elif f == "menu" and t > 1.6 and "especie:%d" % ESPECIE in app.hud.rects_menu:
        st["fisio_antiga"] = app.fisio
        st["n_antigo"] = app.n_seg
        st["reg_antigo"] = len(app.fisio.registro)
        x, y, w, h = app.hud.rects_menu["especie:%d" % ESPECIE]
        e = app.hud_escala
        app._mx, app._my = (x + w / 2) / e, (y + h / 2) / e
        st["t_clique"] = agora
        app._botao(None, glfw.MOUSE_BUTTON_LEFT, P, 0)       # clica na espécie
        app._botao(None, glfw.MOUSE_BUTTON_LEFT, R, 0)
        st["fase"] = "carga"
        st["ult"] = agora
    elif f == "carga":
        st["quadros"].append(agora - st["ult"])
        st["ult"] = agora
        if app.carga is not None:
            prog = app.carga
            st["progresso"].append((agora - st["t_clique"], prog.etapa, prog.frac))
            for alvo in list(st["alvos_foto"]):
                if prog.frac >= alvo:
                    st["fotos"][alvo] = foto()
                    st["alvos_foto"].remove(alvo)
            if not st.get("cutucou") and prog.frac > 0.3:
                # tenta mexer na planta antiga: tudo deve ser ignorado
                st["cutucou"] = True
                app._tecla(None, ord(A.TECLAS_FERR[3]), 0, P, 0)   # taser
                app._mx, app._my = L / 2, H / 2
                app._botao(None, glfw.MOUSE_BUTTON_LEFT, P, 0)
                app._botao(None, glfw.MOUSE_BUTTON_LEFT, R, 0)
                app._tecla(None, glfw.KEY_E, 0, P, 0)
                app._tecla(None, glfw.KEY_R, 0, P, 0)
                app._roda(None, 0.0, 5.0)
                st["ferr_durante"] = app.ferramenta_idx
            if modo == "fecha" and prog.frac > 0.4 and "t_fecha" not in st:
                st["t_fecha"] = agora
                glfw.set_window_should_close(app.win, True)  # = botão X
        else:
            st["t_fim"] = agora
            st["fase"] = "nova"
    elif f == "nova":
        app._aplica_menu("fechar:")
        st["foto_nova"] = None
        # estímulo na planta nova: a mão toca uma folha
        app._tecla(None, ord(A.TECLAS_FERR[1]), 0, P, 0)
        folhas = [i for i, s in enumerate(app.arv.segmentos) if s.folha]
        st["toque"] = folhas[len(folhas) // 2]
        app.alvo = st["toque"]
        app._usa_evento()
        st["t_toque"] = agora
        st["pico"] = 0.0
        st["fase"] = "observa"
    elif f == "observa":
        no = st["toque"]
        st["pico"] = max(st["pico"], float(app.fisio.Em[no] - app.fisio.em0[no]))
        if agora - st["t_toque"] > 3.0:
            st["foto_nova"] = foto()
            glfw.set_window_should_close(app.win, True)
            st["fase"] = "fim"


t_laco = time.perf_counter()
a.roda(limite_s=40.0, roteiro=roteiro)
t_sai = time.perf_counter()
vigiando[0] = False

q = np.array(st["quadros"]) * 1000
dur = st.get("t_fim", t_sai) - st["t_clique"]
print("carga: %.2f s, %d quadros desenhados, intervalo médio %.0f ms, máximo %.0f ms"
      % (dur, len(q), q.mean(), q.max()))
prog = a.ultima_carga
if prog is not None:
    print("etapas medidas: " + ", ".join("%s %.0f ms" % (k, v * 1000)
                                         for k, v in prog.tempos.items()))
etapas_vistas = sorted({e for _, e, _ in st["progresso"]})
print("etapas vistas na tela: %s" % [A.ETAPAS[e][0] for e in etapas_vistas])
fr = [p for _, _, p in st["progresso"]]
diz("a barra só avança", all(b >= a_ - 1e-9 for a_, b in zip(fr, fr[1:])))
diz("o Windows não marcou a janela como travada", not travou)
diz("a janela desenhou durante a carga", len(q) >= 10, "%d quadros" % len(q))
diz("nenhum quadro demorou mais de 250 ms", q.max() < 250, "máx %.0f ms" % q.max())
diz("teclas e cliques na carga foram ignorados",
    st.get("ferr_durante") == 1 and len(st["fisio_antiga"].registro) == st["reg_antigo"])

if modo == "fecha":
    diz("fechar no meio da carga sai na hora", t_sai - st["t_fecha"] < 0.5,
        "%.0f ms" % ((t_sai - st["t_fecha"]) * 1000))
else:
    # gerar a árvore leva ~20 ms, menos que um quadro: pode não aparecer
    diz("as etapas longas apareceram (assentar e enviar para a GPU)",
        A.E_ASSENTA in etapas_vistas and A.E_GPU in etapas_vistas)
    diz("a planta nova está no ar", a.fisio is not st["fisio_antiga"]
        and a.especie_idx == ESPECIE)
    diz("com a velocidade da espécie",
        abs(a.fisio.v_ap - A.pl.ESPECIES[ESPECIE]["v_ap"]) < 1e-9,
        "%.1f mm/s" % (a.fisio.v_ap * 1000))
    diz("o toque na planta nova respondeu", st.get("pico", 0) > 5 and
        any(ev[1] == "mecânico" or "toque" in str(ev[1]) for ev in a.fisio.registro),
        "pico %.0f mV no seg. %d" % (st.get("pico", 0), st.get("toque", -1)))
    # monta a figura: três momentos da carga e a planta nova
    fotos = [st["fotos"][k] for k in sorted(st["fotos"])] + [st["foto_nova"]]
    st["fotos"][sorted(st["fotos"])[1]].save(os.path.join(AQUI, "carga.png"))
    w = 640
    hh = int(H * w / L)
    img = Image.new("RGB", (w * 2 + 8, hh * 2 + 8), (10, 12, 14))
    for i, im in enumerate(fotos[:4]):
        img.paste(im.resize((w, hh), Image.LANCZOS),
                  ((i % 2) * (w + 8), (i // 2) * (hh + 8)))
    img.save(os.path.join(AQUI, "carga_etapas.png"))
    print(os.path.join(AQUI, "carga.png"))
    print(os.path.join(AQUI, "carga_etapas.png"))

print("TUDO OK" if ok else "HOUVE FALHA")
sys.exit(0 if ok else 1)
