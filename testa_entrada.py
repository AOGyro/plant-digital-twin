"""Confere a entrada de teclado e de mouse sem precisar clicar na janela.

Roda sem janela visível: chama os próprios callbacks do app e verifica os
dois jeitos de soltar o cursor (Esc fixo, Ctrl enquanto pressionado), o
arraste das barras do painel AMBIENTE e a volta ao modo de olhar.

Uso:  python testa_entrada.py
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glfw
import app as A

a = A.App(960, 540, "baixa", visivel=False)
P, R = glfw.PRESS, glfw.RELEASE
ok = True


def diz(rot, cond):
    global ok
    ok = ok and cond
    print(("ok   " if cond else "FALHA") + "  " + rot)


diz("comeca com a mao na mao e o cursor solto",
    a.modo_mouse and A.FERRAMENTAS[a.ferramenta_idx]["nome"] == "mão")
a._tecla(None, ord(A.TECLAS_FERR[0]), 0, P, 0)   # ferramenta 0 = olhar
diz("sem ferramenta o cursor fica preso", not a.modo_mouse)
a._tecla(None, glfw.KEY_M, 0, P, 0)
diz("M solta e fica solto", a.modo_mouse and a.cursor_livre)
a._tecla(None, glfw.KEY_M, 0, R, 0)
diz("soltar o M nao reprende", a.modo_mouse)

# clique sobre uma barra do painel AMBIENTE: ajusta e continua solto
a.hud.desenha(a.estado_hud())
x, y, w, h = a.hud.rects["alvo_temp"]
e = a.hud_escala
a._mx, a._my = (x + w * 0.8) / e, (y + h / 2) / e
a._botao(None, glfw.MOUSE_BUTTON_LEFT, P, 0)
diz("clique na barra arrasta", a._arrastando == "alvo_temp" and a.modo_mouse)
diz("barra mexeu o alvo de temperatura (%.1f C)" % a.fisio.amb.alvo_temp,
    a.fisio.amb.alvo_temp > 35)
a._botao(None, glfw.MOUSE_BUTTON_LEFT, R, 0)
diz("soltar o botao para de arrastar", a._arrastando is None and a.modo_mouse)

# clique no meio da tela (fora dos paineis): reprende
a._mx, a._my = 480, 270
diz("centro da tela nao e painel", not a._sobre_painel(a._mx, a._my))
a._botao(None, glfw.MOUSE_BUTTON_LEFT, P, 0)
diz("clique na cena prende de volta", not a.modo_mouse)

# Ctrl solta so enquanto pressionado
a._tecla(None, glfw.KEY_LEFT_CONTROL, 0, P, 0)
diz("Ctrl pressionado solta", a.modo_mouse and not a.cursor_livre)
a._tecla(None, glfw.KEY_LEFT_CONTROL, 0, R, 0)
diz("Ctrl liberado prende", not a.modo_mouse)
diz("Ctrl nao desce a camera", not a.teclas.get("baixo"))
a._tecla(None, glfw.KEY_Q, 0, P, 0)
diz("Q desce a camera", a.teclas.get("baixo") is True)

# M com o cursor solto por Ctrl: fixa o modo solto
a._tecla(None, glfw.KEY_LEFT_CONTROL, 0, P, 0)
a._tecla(None, glfw.KEY_M, 0, P, 0)
a._tecla(None, glfw.KEY_LEFT_CONTROL, 0, R, 0)
diz("M durante o Ctrl mantem solto", a.modo_mouse and a.cursor_livre)
a._tecla(None, glfw.KEY_ESCAPE, 0, P, 0)
diz("Esc abre o menu", a.menu)
a._tecla(None, glfw.KEY_ESCAPE, 0, P, 0)
diz("Esc de novo fecha o menu", not a.menu)

# o giro de camera nao acontece com o cursor solto
ant = (a.cam.yaw, a.cam.pitch)
a._mouse(None, 700.0, 300.0)
a._mouse(None, 740.0, 320.0)
diz("cursor solto nao gira a camera", (a.cam.yaw, a.cam.pitch) == ant)
a._botao(None, glfw.MOUSE_BUTTON_LEFT, P, 0)   # centro? _mx virou 740,320
a._mx, a._my = 480, 270
a._solta_cursor(False)
a._mouse(None, 480.0, 270.0)
a._mouse(None, 520.0, 290.0)
diz("cursor preso gira a camera", (a.cam.yaw, a.cam.pitch) != ant)

print("TUDO OK" if ok else "HOUVE FALHA")
sys.exit(0 if ok else 1)
