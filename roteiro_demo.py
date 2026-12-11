"""Captura de demonstração do gêmeo digital.

Enquadra a planta, encosta o dedo numa folha, e depois aplica a chama;
grava a imagem com o osciloscópio mostrando o que a cadeia mediu.
"""
import sys
import numpy as np
from app import App


def monta(app, segundos=9.0, saida="captura.png", ferramenta=0, gaiola=False):
    # mira numa folha a meia altura, e põe o eletrodo na base do caule
    centros = app.arv.centros()
    folhas = np.where(app.arv.eh_folha())[0]
    alvo = int(folhas[np.argsort(np.abs(centros[folhas, 1] - 0.45))[0]])
    app.alvo_fixo = alvo
    app.ferramenta_idx = ferramenta
    app.gaiola = gaiola
    # câmera olhando para a folha escolhida, a um metro de distância
    p = centros[alvo]
    app.cam.pos = np.array([p[0] + 0.62, p[1] + 0.22, p[2] + 0.72])
    d = p - app.cam.pos
    app.cam.yaw = float(np.degrees(np.arctan2(d[2], d[0])))
    app.cam.pitch = float(np.degrees(np.arcsin(d[1] / np.linalg.norm(d))))

    def roteiro(a, t):
        a.alvo = alvo                      # o alvo é fixo nesta demonstração
        if abs(t - 1.0) < 0.02:
            a.fisio.estimulo_mecanico(alvo, forca=1.0)
        if abs(t - 4.5) < 0.02:
            a.fisio.estimulo_termico(alvo, delta=28.0)
        if abs(t - (segundos - 0.45)) < 0.02:
            a.fisio.estimulo_mecanico(alvo, forca=1.0)

    return app.captura(segundos, saida, roteiro)


if __name__ == "__main__":
    app = App(1280, 720, "media", visivel=False)
    app.v_div = 4.0
    print(monta(app, 9.0, sys.argv[1] if len(sys.argv) > 1 else "captura.png"))
