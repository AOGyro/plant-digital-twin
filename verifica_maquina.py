"""
Confere se esta máquina roda o gêmeo digital e recomenda a qualidade.

Mede o que importa: versão do OpenGL, qual GPU o driver entregou (em
notebooks com duas placas isso decide o desempenho), e quanto tempo levam a
física e o desenho. No fim diz qual `--qualidade` usar.

Uso:  python verifica_maquina.py
"""
import platform
import sys
import time


def main():
    print("=" * 66)
    print("GÊMEO DIGITAL — verificação da máquina")
    print("=" * 66)
    print(f"Python      {sys.version.split()[0]}  ({platform.machine()})")
    print(f"Sistema     {platform.system()} {platform.release()}")

    faltando = []
    for mod in ("numpy", "scipy", "moderngl", "glfw", "PIL"):
        try:
            __import__(mod)
        except ImportError:
            faltando.append(mod)
    if faltando:
        print("\nFALTAM dependências:", ", ".join(faltando))
        print("Rode:  pip install -r requisitos.txt")
        return 1
    print("Pacotes     todos presentes")

    import numpy as np
    import moderngl

    # --- GPU e OpenGL ---------------------------------------------------
    try:
        ctx = moderngl.create_standalone_context(require=330)
    except Exception as e:
        print("\nNÃO foi possível criar um contexto OpenGL 3.3:", e)
        print("Atualize o driver de vídeo. Em notebook com duas placas, abra o")
        print("Painel de Controle NVIDIA > Gerenciar configurações 3D > "
              "Configurações de programa e associe o python.exe à GPU dedicada.")
        return 1
    gpu = ctx.info.get("GL_RENDERER", "?")
    print(f"OpenGL      {ctx.info.get('GL_VERSION', '?')}")
    print(f"GPU         {gpu}")
    integrada = any(p in gpu.lower() for p in ("intel", "uhd", "iris", "vega", "radeon graphics"))

    # --- desempenho da física -------------------------------------------
    sys.path.insert(0, __file__.rsplit("\\", 1)[0] if "\\" in __file__ else ".")
    import planta as pl
    import fisiologia as fis
    import aquisicao as aq

    arv = pl.gera(semente=7, altura=0.55, profundidade=4)
    f = fis.Planta(n=len(arv.segmentos), vizinhos=arv.grafo(), pos=arv.centros())
    c = aq.Cadeia(dt=0.001)
    t0 = time.perf_counter()
    for _ in range(600):
        f.passo(1.0)
        c.passo(f.potencial_extracelular(0), "dedo")
    dt_fis = (time.perf_counter() - t0) / 0.6
    print(f"Física      {dt_fis:.2f} s de CPU por segundo simulado "
          f"({1/max(dt_fis,1e-9):.1f}x tempo real, {len(arv.segmentos)} segmentos)")

    # --- desempenho do desenho da interface ------------------------------
    from hud import Hud
    h = Hud(768, 432, 0.6)
    est = {"traco_bruto": (np.zeros(460), np.zeros(460)), "traco_adc": np.zeros(460),
           "v_bruto": 0.0, "v_adc": 0.0, "ruido": 0.0, "v_div": 2.0, "t_div": 1.0,
           "ferramentas": [("dedo", "contato"), ("ponta", "contato"),
                           ("bastão", "contato"), ("sacudir", "evento"),
                           ("molhar", "evento"), ("arrancar", "evento"),
                           ("isqueiro", "evento"), ("taser", "evento")],
           "ferramenta_idx": 0, "ferramenta_info": "", "dica": "",
           "aviso": "", "mira_mouse": False, "mira": None,
           "temp": 22.0, "luz": 1.0,
           "vento": 0.0, "umid": 0.6, "alvo_temp": 22.0, "alvo_luz": 1.0,
           "alvo_vento": 0.0, "alvo_umid": 0.6, "taxa_temp": 0.5, "taxa_luz": 0.2,
           "taxa_vento": 0.3, "taxa_umid": 0.1, "modo_mouse": False,
           "gaiola": False, "eletrodo": 0, "fps": 60.0, "t": 0.0,
           "alvo": None, "alvo_txt": "", "eventos": []}
    t0 = time.perf_counter()
    for _ in range(8):
        h.desenha(est)
    dt_hud = (time.perf_counter() - t0) / 8
    print(f"Interface   {dt_hud*1000:.1f} ms por redesenho (acontece ~11 vezes por segundo)")

    # --- recomendação ----------------------------------------------------
    print("-" * 66)
    if dt_fis < 0.35 and not integrada:
        q = "alta"
    elif dt_fis < 0.7:
        q = "media"
    else:
        q = "baixa"
    print(f"RECOMENDAÇÃO:  executar.bat --qualidade {q}")
    if integrada:
        print("Esta é a GPU integrada. Se a máquina tiver uma GPU dedicada,")
        print("associe o python.exe a ela no painel do driver para ganhar quadros.")
    if dt_fis > 1.0:
        print("A física está mais lenta que o tempo real: use --qualidade baixa,")
        print("que reduz o número de segmentos da planta.")
    print("=" * 66)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
