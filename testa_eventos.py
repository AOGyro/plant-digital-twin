"""Exercita as cinco ferramentas de evento sem abrir janela.

Cada ferramenta e aplicada pelos proprios callbacks do app, e o teste
confere as duas metades: a resposta eletrica (o AP ou o VP que o
estimulo deve produzir) e a animacao (balanco com inercia,
carbonizacao, faisca, queda e rebrota da folha).

Uso:  python testa_eventos.py
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import glfw
import app as A

ok = True


def diz(rot, cond, extra=""):
    global ok
    ok = ok and bool(cond)
    print(("ok   " if cond else "FALHA") + "  " + rot + ("  " + extra if extra else ""))


a = A.App(960, 540, "baixa", visivel=False)
P, R = glfw.PRESS, glfw.RELEASE
nomes = [f["nome"] for f in A.FERRAMENTAS]


def seleciona(nome):
    i = nomes.index(nome)
    a._tecla(None, ord(A.TECLAS_FERR[i]), 0, P, 0)
    return i


def avanca(seg, dt=1 / 30):
    for _ in range(int(seg / dt)):
        a.passo_fisica(dt)
        a.anima(dt)


def pico_em(seg, no=None):
    """Maior desvio do Em (mV) num intervalo."""
    m = 0.0
    for _ in range(int(seg * 30)):
        a.passo_fisica(1 / 30)
        a.anima(1 / 30)
        desv = a.fisio.Em - a.fisio.em0
        m = max(m, float(np.max(desv)) if no is None else float(desv[no]))
    return m


# --- a ferramenta de evento solta o cursor sozinha ---------------------
seleciona("taser")
diz("ferramenta na mao solta o cursor", a.modo_mouse and a.mira_mouse)
a._tecla(None, glfw.KEY_LEFT_CONTROL, 0, P, 0)
diz("Ctrl prende para girar a camera", not a.modo_mouse)
a._tecla(None, glfw.KEY_LEFT_CONTROL, 0, R, 0)
seleciona("olhar (sem ferramenta)")
diz("sem ferramenta, o cursor fica preso", not a.modo_mouse)

# --- roda do mouse muda a intensidade ---------------------------------
i = seleciona("taser")
antes_int = a.intensidade[i]
a._roda(None, 0.0, 3.0)
diz("roda aumenta a intensidade", a.intensidade[i] > antes_int,
    "%.0f -> %.0f uA/cm2" % (antes_int, a.intensidade[i]))
a._roda(None, 0.0, -50.0)
lo = A.FERRAMENTAS[i]["faixa"][0]
diz("roda respeita o minimo", abs(a.intensidade[i] - lo) < 1e-9)
a.intensidade[i] = 400.0

# --- taser -------------------------------------------------------------
folhas = [i for i, s in enumerate(a.arv.segmentos) if s.folha]
alvo = folhas[len(folhas) // 2]
seleciona("taser")
a.alvo = alvo
a._usa_evento()
diz("taser registrou o evento", a.fisio.registro[-1][1] == "taser")
diz("faisca acesa nos vizinhos", a.choque.sum() > 1.0, "soma %.1f" % a.choque.sum())
p = pico_em(3.0)
diz("taser despolarizou o ponto", p > 40, "pico %.0f mV" % p)
avanca(3.0)
diz("faisca apaga depois", a.choque.max() < 0.02)

# --- sacudir -----------------------------------------------------------
seleciona("sacudir")
a._usa_evento()
diz("sacudida registrada", a.fisio.registro[-1][1] == "sacudida")
amp, trocas = 0.0, 0
ant = a.balanco[0]
for _ in range(150):
    a.anima(1 / 30)
    amp = max(amp, float(np.linalg.norm(a.balanco)))
    if np.sign(a.balanco[0]) != np.sign(ant) and abs(a.balanco[0]) > 1e-4:
        trocas += 1
    ant = a.balanco[0]
diz("balanco tem amplitude visivel", 0.01 < amp < 0.12, "%.0f mm" % (amp * 1000))
diz("oscila (inercia, nao um salto)", trocas >= 2, "%d inversoes" % trocas)
avanca(6.0)
diz("balanco assenta", float(np.linalg.norm(a.balanco)) < 0.004)

# --- regador -----------------------------------------------------------
a.fisio.amb.umidade = 0.3
a.fisio.amb.alvo_umid = 0.3
seleciona("regador")
a._usa_evento()
diz("rega registrada", a.fisio.registro[-1][1] == "rega")
diz("terra fica molhada no desenho", a.solo_molhado > 0.9)
u0 = a.fisio.amb.umidade
avanca(8.0)
diz("umidade sobe depois de regar", a.fisio.amb.umidade > u0 + 0.05,
    "%.2f -> %.2f" % (u0, a.fisio.amb.umidade))

# --- isqueiro ----------------------------------------------------------
queima = [i for i, s in enumerate(a.arv.segmentos) if s.folha][0]
seleciona("isqueiro")
a.alvo = queima
a._mx, a._my = 480, 270
a._botao(None, glfw.MOUSE_BUTTON_LEFT, P, 0)
diz("isqueiro acende ao segurar", a.queimando == queima)
p = pico_em(2.5, queima)
diz("queimadura despolariza o ponto", p > 30, "pico %.0f mV" % p)
diz("segmento escurece", a.queimado[queima] > 0.3,
    "carbonizacao %.2f" % a.queimado[queima])
diz("a chama lambe o vizinho", max(a.queimado[v] for v in a.vizinhanca[queima]) > 0.02)
a._botao(None, glfw.MOUSE_BUTTON_LEFT, R, 0)
diz("solta o botao, apaga", a.queimando is None)
antes = a.queimado[queima]
avanca(2.0)
diz("carbonizacao fica (nao desfaz)", abs(a.queimado[queima] - antes) < 1e-6)

# --- arrancar uma folha ------------------------------------------------
seleciona("arrancar folha")
a.alvo = None
a._usa_evento()
diz("sem folha apontada, avisa", "folha" in a.aviso)
a.alvo = [i for i, s in enumerate(a.arv.segmentos) if s.folha][-1]
folha = a.alvo
ferida = a.arv.segmentos[folha].pai
a._usa_evento()
diz("arranque registrado", a.fisio.registro[-1][1] == "arranque")
diz("folha sai do circuito eletrico",
    a.fisio.g_ar[(a.fisio.vi == folha) | (a.fisio.vj == folha)].max() == 0.0)
diz("folha fora da mira", folha in a.ausentes())
def ate_folha(t_alvo):
    """Avanca ate o cronometro da folha arrancada chegar em t_alvo."""
    while a.folhas_fora and a.folhas_fora[0]["t"] < t_alvo:
        a.passo_fisica(1 / 30)
        a.anima(1 / 30)

ate_folha(1.0)
diz("folha esta caindo", 0.0 < a.estado[folha] < 1.0, "estado %.2f" % a.estado[folha])
p = 0.0
for _ in range(45):
    a.passo_fisica(1 / 30)
    a.anima(1 / 30)
    p = max(p, float(a.fisio.Em[ferida] - a.fisio.em0[ferida]))
diz("ferida despolariza o ramo", p > 20, "pico %.0f mV" % p)
ate_folha(A.T_QUEDA + 1.0)
diz("folha invisivel depois de cair", a.estado[folha] <= -0.999)
ate_folha(A.T_QUEDA + A.T_FORA + 1.5)
diz("folha rebrotando", -1.0 < a.estado[folha] < 0.0, "estado %.2f" % a.estado[folha])
avanca(A.T_REBROTA)
diz("folha voltou ao normal", a.estado[folha] == 0.0 and not a.folhas_fora)
diz("folha religada no circuito",
    a.fisio.g_ar[(a.fisio.vi == folha) | (a.fisio.vj == folha)].max() > 0.0)
diz("rebrota no log", any(e[1] == "rebrota" for e in a.fisio.registro))

# --- ferramentas de ambiente -------------------------------------------
seleciona("ventilador")
a.intensidade[nomes.index("ventilador")] = 0.8
a._usa_evento()
diz("ventilador define o alvo de vento", abs(a.fisio.amb.alvo_vento - 0.8) < 1e-6)
seleciona("lampada" if "lampada" in nomes else "lâmpada")
a.intensidade[nomes.index("lâmpada")] = 0.2
a._usa_evento()
diz("lampada define o alvo de luz", abs(a.fisio.amb.alvo_luz - 0.2) < 1e-6)
u0 = a.fisio.amb.alvo_umid
seleciona("borrifador")
a._usa_evento()
diz("borrifador sobe a umidade do ar", a.fisio.amb.alvo_umid > u0)

# --- agulha -------------------------------------------------------------
seleciona("agulha")
a.alvo = [i for i, s in enumerate(a.arv.segmentos) if s.folha][2]
q0 = a.queimado[a.alvo]
a._usa_evento()
diz("agulha registra perfuracao", a.fisio.registro[-1][1] == "perfuração")
diz("agulha deixa marca", a.queimado[a.alvo] > q0)

# --- menu do Esc --------------------------------------------------------
a._tecla(None, glfw.KEY_ESCAPE, 0, P, 0)
diz("Esc abre o menu", a.menu and a.modo_mouse)
a.hud.desenha(a.estado_hud())
diz("menu tem opcoes clicaveis", len(a.hud.rects_menu) >= 10,
    "%d opcoes" % len(a.hud.rects_menu))
r0 = a.cadeia.captura.f_ruido
a._aplica_menu("material:cobre")
diz("cobre aumenta o ruido", a.cadeia.captura.f_ruido > r0,
    "x%.1f -> x%.1f" % (r0, a.cadeia.captura.f_ruido))
a._aplica_menu("gel:nao")
diz("sem gel aumenta mais", a.cadeia.captura.f_ruido > r0 * 1.5)
a._aplica_menu("fios:2")
diz("2 fios aumentam o acoplamento de rede", a.cadeia.captura.f_rede > 5)
a._aplica_menu("medida:intra")
diz("intracelular amplia o sinal", a.metodo.k_e > 0.5)
a._aplica_menu("material:prata")
a._aplica_menu("gel:sim")
a._aplica_menu("fios:3")
a._aplica_menu("medida:super")
diz("volta a cadeia de referencia", abs(a.cadeia.captura.f_ruido - 1.0) < 1e-6)
n_antes = a.n_seg
a._aplica_menu("especie:2")
diz("trocar de especie regenera a planta", a.especie_idx == 2)
diz("a especie traz a velocidade medida",
    abs(a.fisio.v_ap - A.pl.ESPECIES[2]["v_ap"]) < 1e-9,
    "%.1f mm/s" % (a.fisio.v_ap * 1000))
a._aplica_menu("fechar:")
diz("fechar sai do menu", not a.menu)

# --- dados mandados para a GPU ----------------------------------------
d = a.dados_render()
diz("dados por segmento tem 4 canais", d.shape == (a.n_seg, 4), str(d.shape))
diz("dados sem NaN", np.isfinite(d).all())
an = a.anim_render()
diz("uniforms de animacao completos",
    set(an) == set(A.rd.Cena.ANIM_PADRAO), str(sorted(an)))

print("TUDO OK" if ok else "HOUVE FALHA")
sys.exit(0 if ok else 1)
