"""
Gêmeo digital da interface planta–máquina — aplicação principal.

Controles
---------
  movimento      W A S D, Shift corre, Espaço sobe, Q desce, mouse olha
  cursor         Esc solta e mantém solto, Ctrl solta enquanto pressionado
  ferramentas    0 olhar (sem ferramenta, prende o cursor para a câmera),
                 1 mão, 2 bastão isolante, 3 taser, 4 isqueiro, 5 agulha,
                 6 ventilador, 7 borrifador, 8 regador, 9 lâmpada,
                 - sacudir, = arrancar folha
  intensidade    roda do mouse, na ferramenta selecionada
  menu           Esc: planta e método de captura (eletrodo, gel, fios,
                 superficial ou intracelular)
  usar           botão esquerdo no ponto apontado; com uma ferramenta na mão
                 o cursor fica solto, e Ctrl (ou o botão direito) gira a câmera
  eletrodo       botão do meio: fixa onde o eletrodo de medida está preso
  estímulos      F chama, E choque elétrico, X corte (atalhos pela cruz)
  ambiente       T/Shift+T temperatura, L/Shift+L luz, V/Shift+V vento
  gaiola         G liga e desliga a gaiola de Faraday
  escala         Z e C mudam os mV por divisão do osciloscópio
  outros         R regenera a planta, Tab pausa, Shift+Esc sai

Uso:  python app.py  [--qualidade baixa|media|alta] [--largura 1280] [--altura 720]
"""
import argparse, sys, threading, time
import numpy as np
import glfw
import moderngl

import planta as pl
import fisiologia as fis
import aquisicao as aq
import render as rd
import visual as vi
import eletrodos
from hud import Hud

from ferramentas import FERRAMENTAS, TECLAS_FERR

# animação da folha arrancada, em segundos
T_QUEDA, T_FORA, T_REBROTA = 3.0, 15.0, 3.0

# Aceleração do tempo. O sinal vegetal caminha a milímetros por segundo, então
# um estímulo a 30 cm do eletrodo leva um minuto para chegar: sem acelerar, a
# apresentação para. Acelerar é aumentar o passo de integração (estável até
# 5 ms, verificado) e dar mais passos por quadro.
#              escala, passo de integração em ms
ESCALAS = [(1, 1.0), (2, 1.0), (5, 2.5), (10, 5.0), (20, 5.0)]
T_DIVS = [0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0]      # s/div do osciloscópio


# ---------------------------------------------------------------------------
# Carga de planta (troca de espécie, R, abertura)
# ---------------------------------------------------------------------------
# Medido no desktop (qualidade média): gerar a árvore leva ~10 ms, a malha
# de 6 a 64 ms e o envio para a GPU 1 a 3 ms; quase tudo — 1,2 a 2,2 s — é a
# fisiologia assentando o repouso (20 s simulados dentro do construtor da
# Planta). Por isso a parte de CPU roda numa thread e o laço principal segue
# desenhando a tela de carregamento; os objetos OpenGL só são criados na
# thread principal, que é a dona do contexto.
#
# Os pesos dão a cada etapa a sua parte da barra, na proporção do tempo
# medido (a etapa da GPU aparece de fato: é desenhada antes de acontecer).
ETAPAS = [("gerando a planta", 0.03),
          ("montando a física", 0.03),
          ("assentando o repouso", 0.86),
          ("montando a malha 3D", 0.05),
          ("enviando para a placa de vídeo", 0.03)]
E_GERA, E_FISICA, E_ASSENTA, E_MALHA, E_GPU = range(len(ETAPAS))


class Progresso:
    """Estado de uma carga, compartilhado entre a thread e o laço principal.

    A thread só escreve aqui (etapa, fração da etapa, resultado ou erro); o
    laço principal só lê. São atribuições simples, sem precisar de trava.
    """

    def __init__(self, nome):
        self.nome = nome
        self.etapa = 0
        self.frac_etapa = 0.0
        self.resultado = None
        self.erro = None
        self.pronto = False          # a thread terminou (com ou sem erro)
        self.gpu_mostrada = False    # o quadro "enviando para a GPU" já saiu
        self.t0 = time.perf_counter()
        self.tempos = {}             # duração de cada etapa, para o relatório
        self._t_etapa = self.t0

    def entra(self, etapa):
        agora = time.perf_counter()
        self.tempos[ETAPAS[self.etapa][0]] = agora - self._t_etapa
        self._t_etapa = agora
        self.etapa, self.frac_etapa = etapa, 0.0

    @property
    def frac(self):
        feito = sum(p for _, p in ETAPAS[:self.etapa])
        return feito + ETAPAS[self.etapa][1] * min(self.frac_etapa, 1.0)


def _ms_de_assentamento(args, kwargs):
    """Quantos ms simulados o assentamento vai rodar, lidos da assinatura.

    Não depende do corpo da fisiologia: usa os argumentos da chamada ou os
    padrões declarados. Se não der para saber, devolve None e a barra fica
    parada no começo da etapa (o rótulo continua dizendo o que está rodando).
    """
    import inspect
    try:
        sig = inspect.signature(fis.Planta.assenta)
        b = sig.bind_partial(None, *args, **kwargs)
        b.apply_defaults()
        return float(b.arguments["segundos"]) * 1000.0
    except Exception:
        return None


def _cria_fisiologia(prog, **kw):
    """Cria a fis.Planta contando os passos do assentamento para a barra.

    O assentamento roda dentro do construtor, então a contagem é feita por
    uma subclasse descartável que embrulha `passo` só enquanto `assenta`
    roda. Pronta a planta, ela volta a ser uma fis.Planta comum: nada muda
    na física, nem no custo dos passos depois.
    """
    class _Acompanhada(fis.Planta):
        def assenta(self, *args, **kwargs):
            prog.entra(E_ASSENTA)
            total = _ms_de_assentamento(args, kwargs)
            original = self.passo
            feito = [0.0]

            def passo(*pa, **pk):
                r = original(*pa, **pk)
                if total:
                    dt = pa[0] if pa else pk.get("dt", 1.0)
                    feito[0] += float(dt)
                    prog.frac_etapa = feito[0] / total
                return r
            self.passo = passo
            try:
                return super().assenta(*args, **kwargs)
            finally:
                del self.passo
    p = _Acompanhada(**kw)
    p.__class__ = fis.Planta
    return p


def _placa():
    """Placa do front-end, ao lado do vaso.

    Representação: o projeto não tem layout de PCB (só esquemático), então
    a placa é montada por aqui — retângulo com os blocos dos componentes
    nas posições do esquemático.
    """
    V, I = [], []

    def caixa(cx, cy, cz, sx, sy, sz):
        base = len(V)
        for dx in (-1, 1):
            for dy in (-1, 1):
                for dz in (-1, 1):
                    V.append((cx + dx * sx / 2, cy + dy * sy / 2, cz + dz * sz / 2,
                              dx * 0.57, dy * 0.57, dz * 0.57, -1.0,
                              0.0, 0.0, 0.0))
        faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
                 (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        for a, b, c, dd in faces:
            I.extend([base + a, base + b, base + c,
                      base + a, base + c, base + dd])

    caixa(0.26, 0.004, 0.0, 0.16, 0.0016, 0.11)         # placa
    for (dx, dz, sx, sz, h) in ((-0.05, -0.03, 0.012, 0.009, 0.004),
                                (-0.01, -0.03, 0.010, 0.008, 0.003),
                                (0.03, -0.02, 0.016, 0.012, 0.004),
                                (0.045, 0.03, 0.022, 0.018, 0.005),
                                (-0.045, 0.03, 0.020, 0.014, 0.006)):
        caixa(0.26 + dx, 0.004 + h / 2 + 0.001, dz, sx, h, sz)
    return (np.array(V, dtype="f4").reshape(-1, 10), np.array(I, dtype="i4"))


def prepara_planta(pedido, prog):
    """Toda a parte de CPU de uma carga. Roda fora da thread principal.

    Não toca no App nem no OpenGL: devolve um dicionário que a thread
    principal instala (ver App._instala).
    """
    prog.entra(E_GERA)
    arv = pedido.get("arv")
    if arv is None:
        arv = pl.gera(semente=pedido["semente"], **pedido["geo"])
    prog.entra(E_FISICA)
    centros = arv.centros()
    # parâmetros biológicos e elétricos próprios da espécie (planta.ESPECIES)
    idx = pedido.get("especie_idx")
    prm = pl.ESPECIES[idx].get("fisiologia") if idx is not None else None
    # cada planta é um indivíduo (fisiologia.VARIAB_PADRAO): a velocidade da
    # espécie entra no construtor, para o fator do indivíduo valer sobre ela
    extra = {"v_ap": pedido["v_ap"]} if pedido.get("v_ap") is not None else {}
    fisio = _cria_fisiologia(prog, n=len(arv.segmentos), vizinhos=arv.grafo(),
                             pos=centros, prm=prm, variab=fis.VARIAB_PADRAO, **extra)
    prog.entra(E_MALHA)
    n = len(arv.segmentos)
    # vizinhança no desenho (pai e filhos), para a chama lamber ao lado
    vizinhanca = [[] for _ in range(n)]
    for i, seg in enumerate(arv.segmentos):
        if seg.pai >= 0:
            vizinhanca[i].append(seg.pai)
            vizinhanca[seg.pai].append(i)
    # visual próprio da espécie (visual.py): só desenho, lê a árvore sem
    # alterá-la. "visual_idx" separado de "especie_idx" porque remontar a
    # cena (_monta_cena) não deve mudar os parâmetros da fisiologia.
    vis = pedido.get("visual_idx", idx)
    malhas = [(vi.malha_especie(arv, vis, pedido.get("qualidade", "media")), 0)]
    prog.frac_etapa = 0.8
    malhas += [(pl.vaso(), 1), (_placa(), 2)]
    return {"arv": arv, "fisio": fisio, "malhas": malhas,
            "vizinhanca": vizinhanca,
            "eletrodo": int(np.argmin(centros[:, 1] + 1e3 * arv.eh_folha())),
            "altura": pl.altura(arv), "especie_idx": pedido.get("especie_idx"),
            "visual_idx": vis, "movimento": vi.movimento_para(arv, vis),
            "aviso": pedido.get("aviso")}


def _trabalha(pedido, prog):
    """Corpo da thread de carga: guarda o resultado ou o erro."""
    try:
        prog.resultado = prepara_planta(pedido, prog)
    except Exception as e:                       # mostrado na tela depois
        import traceback
        traceback.print_exc()
        prog.erro = e
    prog.pronto = True


class App:
    def __init__(self, larg=1280, alt=720, qualidade="media", visivel=True):
        if not glfw.init():
            raise SystemExit("GLFW não inicializou")
        if not visivel:
            glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
        glfw.window_hint(glfw.SAMPLES, 4 if qualidade != "baixa" else 0)
        self.win = glfw.create_window(larg, alt, "Gêmeo digital — PMI", None, None)
        if not self.win:
            glfw.terminate()
            raise SystemExit("Não foi possível criar a janela OpenGL 3.3")
        glfw.make_context_current(self.win)
        glfw.swap_interval(1)
        self.ctx = moderngl.create_context()
        self.larg, self.alt = larg, alt
        self.qualidade = qualidade
        self.carga = None             # Progresso da troca de planta em andamento
        self._no_laco = False         # o laço principal está rodando?
        self._roteiro = None          # gancho de teste, chamado antes de cada swap
        self.ultima_carga = None      # Progresso da última carga concluída
        self._ultimo_carga = 0.0
        self._txt_carga = None
        # cena vazia, só para desenhar a tela de carregamento da abertura
        self.cena = rd.Cena(self.ctx, 1)

        self.cam = rd.Camera(pos=(0.0, 0.55, 1.25))
        # o HUD é desenhado em resolução menor e esticado pela GPU: desenhar
        # texto em tamanho cheio custava 14 ms por quadro, o que estouraria o
        # orçamento no notebook da apresentação
        self.hud_escala = {"alta": 1.0, "media": 0.6, "baixa": 0.45}[qualidade]
        self.hud = Hud(int(larg * self.hud_escala), int(alt * self.hud_escala),
                       self.hud_escala)
        self.hud_hz = 15 if qualidade == "alta" else 11
        self.teclas = {}
        self.ferramenta_idx = 1          # começa com a mão
        self.intensidade = [f["val"] for f in FERRAMENTAS]
        self.menu = False
        self.metodo = aq.Captura()
        self.especie_idx = 0
        self.alvo = None
        self.alvo_pt = None
        self.pausado = False
        self.gaiola = False
        self.v_div = 2.0
        self.escala_idx = 0
        self.t_div_idx = 4            # 5 s/div: a escala dos eventos reais
        self.auto_escala = True
        self.fps = 0.0
        self._ultimo_hud = 0.0
        self._img_hud = None
        self._primeiro_mouse = True
        self._mx = self._my = 0.0
        # Com o cursor preso na janela não há como pegar as barras do
        # painel AMBIENTE, então existem dois jeitos de soltá-lo: Esc
        # solta e mantém solto até um clique na cena, e Ctrl solta só
        # enquanto a tecla está pressionada.
        self.cursor_livre = False
        self.cursor_temp = False
        self._arrastando = None
        self._girando = False         # botão direito gira a câmera com o cursor solto
        self.visivel = visivel
        self.aviso = ""
        self.aviso_t = 0.0
        self._aplica_cursor()
        glfw.set_key_callback(self.win, self._tecla)
        glfw.set_cursor_pos_callback(self.win, self._mouse)
        glfw.set_mouse_button_callback(self.win, self._botao)
        glfw.set_scroll_callback(self.win, self._roda)
        glfw.set_framebuffer_size_callback(self.win, self._resize)

        # a primeira planta: com a janela à vista, já com a tela de
        # carregamento (eram ~2 s de janela preta e parada)
        prof = {"baixa": 3, "media": 4, "alta": 5}[qualidade]
        pedido = {"nome": "o gêmeo digital", "semente": 7,
                  "geo": {"altura": 0.55, "profundidade": prof,
                          "segs_por_ramo": 4 if qualidade == "baixa" else 5}}
        if visivel:
            self._inicia_carga(pedido, em_thread=True)
            while self.carga is not None:
                glfw.poll_events()
                if glfw.window_should_close(self.win):
                    break        # fechou durante a abertura: roda() sai já
                self._quadro_carga()
                glfw.swap_buffers(self.win)
        else:
            self._inicia_carga(pedido, em_thread=False)

    # ------------------------------------------------------------------
    @property
    def ferramenta(self):
        return FERRAMENTAS[self.ferramenta_idx]

    @property
    def mira_mouse(self):
        """Há ferramenta na mão: o ponto vem do clique, não da cruz."""
        return self.ferramenta["efeito"] != "olhar"

    @property
    def modo_mouse(self):
        """O cursor está solto?

        Com uma ferramenta de evento na mão ele fica solto por padrão, para
        escolher onde aplicar, e o Ctrl inverte: enquanto pressionado, prende
        o cursor para girar a câmera. Com as ferramentas de medida é o
        contrário: preso por padrão, solto por Esc ou enquanto o Ctrl segura.
        """
        if self.menu:
            return True
        if self.mira_mouse:
            return not self.cursor_temp
        return self.cursor_livre or self.cursor_temp

    def _aplica_cursor(self):
        if not self.visivel:
            return
        glfw.set_input_mode(self.win, glfw.CURSOR,
                            glfw.CURSOR_NORMAL if self.modo_mouse
                            else glfw.CURSOR_DISABLED)
        # ao reprender o cursor, o primeiro movimento não vira giro de câmera
        self._primeiro_mouse = True

    def _solta_cursor(self, livre, temporario=False):
        if temporario:
            if livre == self.cursor_temp:
                return
            self.cursor_temp = livre
        else:
            if livre == self.cursor_livre:
                return
            self.cursor_livre = livre
        if not self.modo_mouse:
            self._arrastando = None
        self._aplica_cursor()

    # ------------------------------------------------------------------
    # carga de planta
    # ------------------------------------------------------------------
    def _monta_cena(self):
        """Remonta tudo a partir de self.arv, de uma vez (sem tela de carga)."""
        prog = Progresso("planta")
        self._instala(prepara_planta({"arv": self.arv,
                                      "visual_idx": getattr(self, "visual_idx", None),
                                      "qualidade": self.qualidade}, prog))

    def _inicia_carga(self, pedido, em_thread=None):
        """Começa a trocar a planta.

        Com o laço principal rodando, a parte de CPU vai para uma thread e o
        laço desenha a tela de carregamento até ela acabar. Fora do laço
        (scripts e testes que dirigem o app chamando os métodos) a carga é
        feita na hora, como antes, para quem chamou já encontrar a planta nova.
        """
        if self.carga is not None:
            return                       # já há uma carga em andamento
        pedido.setdefault("qualidade", self.qualidade)   # detalhe da malha
        if em_thread is None:
            em_thread = self._no_laco
        prog = Progresso(pedido.get("nome", "planta"))
        if not em_thread:
            self._instala(prepara_planta(pedido, prog))
            return
        # a planta antiga congela: nada de isqueiro aceso nem barra presa
        self.queimando = None
        self._arrastando = None
        self._girando = False
        self.carga = prog
        self._txt_carga = None
        self._ultimo_carga = 0.0
        threading.Thread(target=_trabalha, args=(pedido, prog), daemon=True,
                         name="carga-planta").start()

    def _quadro_carga(self):
        """Um quadro durante a carga: tela de carregamento por cima da cena.

        Quando a thread acaba, mostra a etapa da GPU num quadro e, no quadro
        seguinte, cria os objetos OpenGL (aqui, na thread principal).
        """
        prog = self.carga
        if prog.pronto and prog.erro is None:
            if prog.gpu_mostrada:
                self._instala(prog.resultado)
                prog.entra(E_GPU)        # fecha a contagem da etapa da GPU
                self.carga = None
                self.ultima_carga = prog
                self._ultimo_hud = 0.0   # o HUD normal volta já no próximo quadro
                self._desenha_cena()
                return
            prog.entra(E_GPU)
            prog.gpu_mostrada = True
        elif prog.pronto:
            if not hasattr(self, "fisio"):
                raise prog.erro          # nem a primeira planta saiu
            self.carga = None
            self._ultimo_hud = 0.0
            self._diz("falha ao carregar %s: %s — a planta anterior continua"
                      % (prog.nome, prog.erro), segundos=6.0)
            self._desenha_cena()
            return
        # refaz a imagem só quando o texto ou a barra mudam, e no máximo
        # 20 vezes por segundo: a thread de carga precisa da CPU
        agora = time.perf_counter()
        chave = (prog.etapa, int(prog.frac * 200))
        if chave != self._txt_carga and agora - self._ultimo_carga > 0.05:
            info = {"nome": prog.nome, "frac": prog.frac, "etapa": prog.etapa,
                    "etapas": [rot for rot, _ in ETAPAS]}
            self.cena.hud(self.hud.desenha_carga(info))
            self._txt_carga = chave
            self._ultimo_carga = agora
        self._desenha_cena()

    def _desenha_cena(self):
        """Desenha a cena como está, sem avançar nada (usado na carga)."""
        self.ctx.clear(0.07, 0.09, 0.11)
        tem_planta = hasattr(self, "fisio")
        self.cena.desenha(self.cam.matriz(self.larg / self.alt), np.eye(4),
                          self.dados_render() if tem_planta
                          else np.zeros((1, 4), "f4"),
                          None, self.cam.pos, np.array([0.4, 1.0, 0.5]),
                          self.anim_render() if tem_planta else None)

    def _instala(self, r):
        """Põe no ar uma planta preparada. Só na thread principal (OpenGL)."""
        self.arv = r["arv"]
        self.fisio = r["fisio"]
        self.n_seg = len(self.arv.segmentos)
        self.dt_passo = ESCALAS[getattr(self, "escala_idx", 0)][1] / 1000.0
        self.cadeia = aq.Cadeia(dt=self.dt_passo,
                                captura=getattr(self, "metodo", None))
        self.eletrodo = r["eletrodo"]                 # base do caule
        antiga = getattr(self, "cena", None)
        self.cena = rd.Cena(self.ctx, self.n_seg)
        for (v, i), tipo in r["malhas"]:
            self.cena.adiciona(v, i, tipo)
        self.n_triangulos = self.cena.n_triangulos
        if antiga is not None:
            antiga.libera()              # devolve a memória da planta anterior
        # visual da espécie e movimento da folha (só a mimosa tem): lê o
        # estado da fisiologia a cada quadro, nunca escreve nela
        self.visual_idx = r.get("visual_idx")
        self.movimento = r.get("movimento")
        # --- estado visual dos eventos ---------------------------------
        n = self.n_seg
        self.queimado = np.zeros(n)      # carbonização acumulada (isqueiro)
        self.choque = np.zeros(n)        # faísca do taser, decai rápido
        self.estado = np.zeros(n)        # folha: 0 normal, >0 caindo, <0 rebrotando
        self.folhas_fora = []            # folhas arrancadas em animação
        self.balanco = np.zeros(3)       # deslocamento do topo (sacudida)
        self.balanco_v = np.zeros(3)     # velocidade: é ela que dá a inércia
        self.solo_molhado = 0.0
        self.vigor = 0.0
        self.brasa = 0.0
        self.queimando = None            # segmento sob o isqueiro, se preso
        self.contato_ate = 0.0           # até quando a mão está na planta
        self.altura_planta = r["altura"]
        self.vizinhanca = r["vizinhanca"]
        # 24 000 amostras: 24 s com passo de 1 ms, 2 min com passo de 5 ms —
        # o suficiente para um evento inteiro chegar pela planta
        self.buf_n = 24000
        self.buf_bruto = np.zeros(self.buf_n)
        self.buf_adc = np.zeros(self.buf_n)
        self.buf_i = 0
        self.ruido = 0.0
        self.alvo = self.alvo_pt = None  # o segmento apontado era da planta antiga
        if r.get("especie_idx") is not None:
            self.especie_idx = r["especie_idx"]
        if r.get("aviso"):
            self._diz(r["aviso"], segundos=4.0)

    def _placa(self):
        return _placa()

    # ------------------------------------------------------------------
    def _tecla(self, win, key, sc, acao, mods):
        # Ctrl deixou de descer a câmera (agora é Q) porque passou a ser a
        # tecla que solta o cursor enquanto está pressionada.
        nome = {glfw.KEY_W: "w", glfw.KEY_A: "a", glfw.KEY_S: "s", glfw.KEY_D: "d",
                glfw.KEY_SPACE: "space", glfw.KEY_LEFT_SHIFT: "shift",
                glfw.KEY_Q: "baixo"}.get(key)
        if self.carga is not None:
            # carregando: nada mexe na planta antiga. Soltar teclas ainda
            # vale (para não ficar andando sozinho depois) e Shift+Esc sai.
            if nome and acao == glfw.RELEASE:
                self.teclas[nome] = False
            if (key in (glfw.KEY_LEFT_CONTROL, glfw.KEY_RIGHT_CONTROL)
                    and acao == glfw.RELEASE):
                self._solta_cursor(False, temporario=True)
            if (key == glfw.KEY_ESCAPE and acao == glfw.PRESS
                    and mods & glfw.MOD_SHIFT):
                glfw.set_window_should_close(win, True)
            return
        if nome:
            self.teclas[nome] = acao != glfw.RELEASE
        if key in (glfw.KEY_LEFT_CONTROL, glfw.KEY_RIGHT_CONTROL):
            self._solta_cursor(acao != glfw.RELEASE, temporario=True)
            return
        if acao != glfw.PRESS:
            return
        sh = mods & glfw.MOD_SHIFT
        amb = self.fisio.amb
        if key == glfw.KEY_ESCAPE:
            if sh:
                glfw.set_window_should_close(win, True)   # Shift+Esc sai
            else:
                self.menu = not self.menu
                self._arrastando = None
                self._aplica_cursor()
        elif 32 <= key < 127 and chr(key) in TECLAS_FERR:
            idx = TECLAS_FERR.index(chr(key))
            if idx < len(FERRAMENTAS):
                self.ferramenta_idx = idx
                self.queimando = None
                self._arrastando = None
                # ferramenta de evento solta o cursor; de medida, prende
                self._aplica_cursor()
        elif key == glfw.KEY_F and self.alvo is not None:
            self.fisio.estimulo_termico(self.alvo, delta=28.0)
            self._chegada(self.alvo, "chama no segmento %d" % self.alvo)
        elif key == glfw.KEY_E and self.alvo is not None:
            # 150 µA/cm² é o limiar do modelo: menos que isso só despolariza
            self.fisio.estimulo_eletrico(self.alvo, corrente=150.0)
            self._chegada(self.alvo, "choque no segmento %d" % self.alvo)
        elif key == glfw.KEY_X and self.alvo is not None:
            self.fisio.corte(self.alvo)
            self._chegada(self.alvo, "corte no segmento %d" % self.alvo)
        elif key == glfw.KEY_T:
            amb.alvo_temp = float(np.clip(amb.alvo_temp + (-2 if sh else 2), 0, 50))
        elif key == glfw.KEY_L:
            amb.alvo_luz = float(np.clip(amb.alvo_luz + (-0.15 if sh else 0.15), 0, 1))
        elif key == glfw.KEY_V:
            amb.alvo_vento = float(np.clip(amb.alvo_vento + (-0.15 if sh else 0.15), 0, 1))
        elif key == glfw.KEY_U:
            amb.alvo_umid = float(np.clip(amb.alvo_umid + (-0.1 if sh else 0.1), 0.05, 1))
        elif key == glfw.KEY_G:
            self.gaiola = not self.gaiola
        elif key == glfw.KEY_Z:
            self.auto_escala = False
            self.v_div = max(0.02, self.v_div / 2)
        elif key == glfw.KEY_C:
            self.auto_escala = False
            self.v_div = min(50.0, self.v_div * 2)
        elif key == glfw.KEY_B:
            self.auto_escala = not self.auto_escala
        elif key in (glfw.KEY_PERIOD, glfw.KEY_COMMA):
            d = 1 if key == glfw.KEY_PERIOD else -1
            self.muda_escala_tempo(int(np.clip(self.escala_idx + d,
                                               0, len(ESCALAS) - 1)))
        elif key in (glfw.KEY_LEFT_BRACKET, glfw.KEY_RIGHT_BRACKET):
            d = 1 if key == glfw.KEY_RIGHT_BRACKET else -1
            self.t_div_idx = int(np.clip(self.t_div_idx + d, 0, len(T_DIVS) - 1))
        elif key == glfw.KEY_TAB:
            self.pausado = not self.pausado
        elif key == glfw.KEY_M:                 # atalho igual ao Esc
            self._solta_cursor(not self.cursor_livre)
        elif key == glfw.KEY_R:
            self._inicia_carga({
                "nome": "uma planta nova",
                "semente": np.random.randint(1, 9999),
                "geo": {"altura": 0.55, "profundidade":
                        {"baixa": 3, "media": 4, "alta": 5}[self.qualidade]}})

    def _mouse(self, win, x, y):
        if self.carga is not None:
            # carregando: só acompanha o ponteiro, sem girar a câmera
            self._mx, self._my = x, y
            self._primeiro_mouse = True
            return
        if self.modo_mouse:
            dx, dy = x - self._mx, y - self._my
            self._mx, self._my = x, y
            if self._arrastando:
                self._ajusta_barra(self._arrastando, x, y)
            elif self._girando:
                self.cam.olha(dx, dy)     # botão direito gira sem prender o cursor
            return
        if self._primeiro_mouse:
            self._mx, self._my = x, y
            self._primeiro_mouse = False
        dx, dy = x - self._mx, y - self._my
        self._mx, self._my = x, y
        self.cam.olha(dx, dy)

    def _botao(self, win, botao, acao, mods):
        if self.carga is not None:
            # carregando: clique de ferramenta ou de menu é ignorado
            if acao == glfw.RELEASE:
                self._girando = False
                self._arrastando = None
                self.queimando = None
            return
        if botao == glfw.MOUSE_BUTTON_RIGHT:
            # girar a câmera sem prender o cursor
            self._girando = acao == glfw.PRESS
            return
        if botao == glfw.MOUSE_BUTTON_MIDDLE:
            if acao == glfw.PRESS and self.alvo is not None:
                self.eletrodo = self.alvo
            return
        if botao != glfw.MOUSE_BUTTON_LEFT:
            return
        if self.modo_mouse:
            if acao != glfw.PRESS:
                self._arrastando = None
                self.queimando = None        # soltou o botão: apaga o isqueiro
                return
            if self.menu:
                self._clique_menu(self._mx, self._my)
                return
            alvo = self._barra_em(self._mx, self._my)
            if alvo:
                self._arrastando = alvo
                self._ajusta_barra(alvo, self._mx, self._my)
            elif self._sobre_painel(self._mx, self._my):
                pass                         # clique na interface, não na cena
            elif self.mira_mouse:
                self._usa_evento()           # aplica a ferramenta no ponto clicado
            else:
                self._solta_cursor(False)    # volta a prender o cursor
            return
        if acao != glfw.PRESS:
            self.queimando = None
            return
        if self.mira_mouse:
            self._usa_evento()               # Ctrl segurado + clique também aplica
        elif self.alvo is not None:
            # a mão toca: estímulo mecânico. O bastão também toca, mas sem
            # levar o ruído da mão (isso é tratado na cadeia de aquisição).
            forca = 1.0 if self.ferramenta_idx != 2 else 0.75
            self.fisio.estimulo_mecanico(self.alvo, forca=forca)
            self._chegada(self.alvo, "toque no segmento %d" % self.alvo)

    def _roda(self, win, dx, dy):
        """Roda do mouse: intensidade da ferramenta na mão."""
        if self.carga is not None:
            return
        lo, hi, passo = self.ferramenta["faixa"]
        if passo <= 0:
            return
        v = self.intensidade[self.ferramenta_idx] + dy * passo
        self.intensidade[self.ferramenta_idx] = float(np.clip(v, lo, hi))
        self._diz("%s: %s" % (self.ferramenta["nome"], self.texto_intensidade()),
                  segundos=1.2)

    def texto_intensidade(self, idx=None):
        f = FERRAMENTAS[self.ferramenta_idx if idx is None else idx]
        v = self.intensidade[self.ferramenta_idx if idx is None else idx]
        if f["faixa"][2] <= 0:
            return ""
        if f["uni"] == " %":
            return "%.0f %%" % (v * 100)
        return ("%.0f%s" % (v, f["uni"])) if v >= 10 else ("%.1f%s" % (v, f["uni"]))

    def _resize(self, win, w, h):
        self.larg, self.alt = max(w, 1), max(h, 1)
        self.ctx.viewport = (0, 0, self.larg, self.alt)
        self.hud = Hud(int(self.larg * self.hud_escala),
                       int(self.alt * self.hud_escala), self.hud_escala)
        self._txt_carga = None          # refaz a tela de carga no tamanho novo

    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    FAIXAS = {"temp": (0.0, 50.0, 0.05, 5.0), "luz": (0.0, 1.0, 0.02, 2.0),
              "vento": (0.0, 1.0, 0.05, 2.0), "umid": (0.05, 1.0, 0.01, 0.5)}

    def _barra_em(self, mx, my):
        """Qual barra está sob o cursor (coordenadas da janela)."""
        e = self.hud_escala
        cx, cy = mx * e, my * e
        for chave, (x, y, w, h) in getattr(self.hud, "rects", {}).items():
            if x <= cx <= x + w and y <= cy <= y + h:
                return chave
        return None

    # ------------------------------------------------------------------
    # menu do Esc
    # ------------------------------------------------------------------
    def _clique_menu(self, mx, my):
        """Trata o clique no menu. Devolve True se acertou alguma opção."""
        e = self.hud_escala
        cx, cy = mx * e, my * e
        for chave, (x, y, w, h) in getattr(self.hud, "rects_menu", {}).items():
            if x <= cx <= x + w and y <= cy <= y + h:
                self._aplica_menu(chave)
                return True
        return False

    def _aplica_menu(self, chave):
        grupo, _, valor = chave.partition(":")
        if grupo == "especie":
            idx = int(valor)
            esp = pl.ESPECIES[idx]
            geo = dict(esp["geo"])
            # a qualidade continua mandando no custo: limita a profundidade
            geo["profundidade"] = min(geo["profundidade"],
                                      {"baixa": 3, "media": 4, "alta": 5}[self.qualidade])
            # a troca leva ~2 s (a fisiologia assentando): com o laço rodando
            # ela vai para a thread de carga, com barra de progresso na tela
            self._inicia_carga({
                "nome": esp["nome"], "semente": np.random.randint(1, 9999),
                "geo": geo, "v_ap": esp["v_ap"], "especie_idx": idx,
                "aviso": "%s — condução de %.1f mm/s"
                         % (esp["nome"], esp["v_ap"] * 1000)})
        elif grupo == "material":
            self.metodo.material = valor
            self._refaz_cadeia()
        elif grupo == "gel":
            self.metodo.gel = valor == "sim"
            self._refaz_cadeia()
        elif grupo == "fios":
            self.metodo.fios = int(valor)
            self._refaz_cadeia()
        elif grupo == "medida":
            self.metodo.intracelular = valor == "intra"
            self._refaz_cadeia()
        elif grupo == "fechar":
            self.menu = False
            self._aplica_cursor()

    def _refaz_cadeia(self):
        """Remonta a cadeia com o método de captura escolhido."""
        self.cadeia = aq.Cadeia(dt=self.dt_passo, captura=self.metodo)
        self.buf_bruto[:] = 0.0
        self.buf_adc[:] = 0.0
        self._diz(self.metodo.resumo() + " — " + self.metodo.detalhe(),
                  segundos=4.0)

    def _sobre_painel(self, mx, my):
        """O cursor está sobre algum painel da interface?"""
        e = self.hud_escala
        cx, cy = mx * e, my * e
        return any(x <= cx <= x + w and y <= cy <= y + h
                   for x, y, w, h in getattr(self.hud, "paineis", []))

    def _ajusta_barra(self, chave, mx, my):
        e = self.hud_escala
        x, y, w, h = self.hud.rects[chave]
        frac = float(np.clip((mx * e - x) / max(w, 1), 0.0, 1.0))
        tipo, var = chave.split("_", 1)
        lo, hi, tlo, thi = self.FAIXAS[var]
        amb = self.fisio.amb
        if tipo == "alvo":
            setattr(amb, {"temp": "alvo_temp", "luz": "alvo_luz",
                          "vento": "alvo_vento", "umid": "alvo_umid"}[var],
                    lo + frac * (hi - lo))
        else:
            setattr(amb, {"temp": "taxa_temp", "luz": "taxa_luz",
                          "vento": "taxa_vento", "umid": "taxa_umid"}[var],
                    tlo + frac * (thi - tlo))

    # ------------------------------------------------------------------
    # ferramentas de evento
    # ------------------------------------------------------------------
    @property
    def t_div(self):
        return T_DIVS[self.t_div_idx]

    @property
    def escala_tempo(self):
        return ESCALAS[self.escala_idx][0]

    def muda_escala_tempo(self, idx):
        """Troca a aceleração do tempo; a cadeia é refeita no novo passo."""
        if idx == self.escala_idx:
            return
        self.escala_idx = idx
        novo = ESCALAS[idx][1] / 1000.0
        if abs(novo - self.dt_passo) > 1e-12:
            self.dt_passo = novo
            # os filtros e o SINC³ dependem do passo: a cadeia é remontada
            self.cadeia = aq.Cadeia(dt=novo)
            self.buf_bruto[:] = 0.0
            self.buf_adc[:] = 0.0
        self._diz("tempo ×%d (passo %.1f ms)" % (self.escala_tempo, novo * 1000))

    def _chegada(self, no, texto):
        """Avisa quanto tempo a frente leva do ponto estimulado ao eletrodo.

        Sem isto a espera parece travamento: o sinal vegetal anda a
        milímetros por segundo, então um ramo a 30 cm demora um minuto.
        """
        t = self.fisio.tempo_ate(no, self.eletrodo)
        if np.isfinite(t) and t > 1.5:
            cm = t * self.fisio.v_ap * 100.0
            self._diz("%s — %.0f cm de caminho: chega ao eletrodo em ~%.0f s"
                      % (texto, cm, t), segundos=4.0)
        else:
            self._diz(texto)

    def _diz(self, texto, segundos=2.5):
        """Aviso curto na tela (o que a ferramenta esperava, o que aconteceu)."""
        self.aviso = texto
        self.aviso_t = time.perf_counter() + segundos

    def _usa_evento(self):
        """Aplica a ferramenta no ponto apontado pelo mouse."""
        f = self.ferramenta
        efeito = f["efeito"]
        inten = self.intensidade[self.ferramenta_idx]
        amb = self.fisio.amb
        no = self.alvo
        agora = time.perf_counter()
        if efeito == "toque":
            if no is None:
                self._diz("aponte a planta")
                return
            self.fisio.estimulo_mecanico(no, forca=inten)
            self.contato_ate = agora + 0.5
            self._chegada(no, "%s no segmento %d (%s)"
                          % (f["nome"], no, self.texto_intensidade()))
        elif efeito == "perfura":
            if no is None:
                self._diz("aponte a planta")
                return
            self.fisio.perfura(no, profundidade=inten)
            # marca de necrose no ponto perfurado
            self.queimado[no] = min(1.0, self.queimado[no] + 0.3 * inten)
            self.choque[no] = 0.5
            self.contato_ate = agora + 0.5
            self._chegada(no, "perfuração no segmento %d" % no)
        elif efeito == "vento":
            amb.alvo_vento = float(inten)
            amb.taxa_vento = 0.4
            self._diz("ventilador em %s: a resposta vem da variação"
                      % self.texto_intensidade())
        elif efeito == "umidade":
            amb.alvo_umid = float(np.clip(amb.umidade + inten, 0.05, 1.0))
            amb.taxa_umid = 0.12
            self._diz("borrifador: umidade sobe para %.0f %%"
                      % (amb.alvo_umid * 100))
        elif efeito == "luz":
            amb.alvo_luz = float(inten)
            amb.taxa_luz = 0.6
            self._diz("lâmpada em %s" % self.texto_intensidade())
        elif efeito == "sacode":
            self.fisio.sacode(forca=inten)
            self._chegada(int(np.argmax(self.arv.centros()[:, 1])),
                          "planta sacudida")
            # empurrão lateral em relação à câmera: a planta oscila e volta
            fr = self.cam.frente()
            lado = np.cross([fr[0], 0.0, fr[2]], [0.0, 1.0, 0.0])
            lado /= np.linalg.norm(lado) + 1e-9
            # 0,5 m/s de impulso dá ~45 mm no topo, visível sem virar caricatura
            self.balanco_v += lado * 0.5 * inten + np.array([0.0, 0.05, 0.0])
            self.contato_ate = agora + 0.8
        elif efeito == "agua":
            self.fisio.molha_terra(inten)
            self.solo_molhado = 1.0
            self.vigor = 1.0
            self._diz("regador: %s de água, a onda sai da raiz"
                      % self.texto_intensidade())
        elif efeito == "arranca":
            if no is None or not self.arv.segmentos[no].folha:
                self._diz("aponte uma folha")
                return
            seg = self.arv.segmentos[no]
            ferida = seg.pai if seg.pai >= 0 else no
            self.fisio.arranca_folha(no, ferida)
            self.folhas_fora.append({"folha": no, "ferida": ferida, "t": 0.0})
            self.contato_ate = agora + 0.6
            self._chegada(ferida, "folha arrancada (rebrota em %.0f s)"
                          % (T_QUEDA + T_FORA))
        elif efeito == "chama":
            if no is None:
                self._diz("aponte a planta e segure o botão")
                return
            self.queimando = no              # queima enquanto o botão ficar preso
            self._chegada(no, "queimando o segmento %d" % no)
        elif efeito == "choque":
            if no is None:
                self._diz("aponte a planta")
                return
            # o limiar medido no modelo é 150 µA/cm² por 250 ms; abaixo disso
            # a descarga só despolariza o ponto, sem disparar AP
            corr = float(inten)
            self.fisio.estimulo_eletrico(no, corrente=corr, dur_ms=250.0,
                                         rotulo="taser")
            d = np.linalg.norm(self.arv.centros() - self.arv.centros()[no], axis=1)
            self.choque[d < 0.12] = 1.0      # a faísca pega os vizinhos próximos
            self.contato_ate = agora + 0.5
            self._chegada(no, "descarga de %.0f µA/cm² no segmento %d%s"
                          % (corr, no, "" if corr >= 150 else " (abaixo do limiar)"))

    def anima(self, dt):
        """Avança as animações: balanço, queimadura, faísca, folha arrancada."""
        # --- sacudida: oscilador massa-mola amortecido (a inércia vem daqui)
        w = 2 * np.pi * 1.7            # ~1,7 Hz, da ordem de uma haste herbácea
        z = 0.09                       # amortecimento: oscila e acalma em ~6 s
        acel = -w * w * self.balanco - 2 * z * w * self.balanco_v
        self.balanco_v += acel * dt
        self.balanco += self.balanco_v * dt

        # --- isqueiro: carboniza o ponto e lambe os vizinhos
        if self.queimando is not None:
            no = self.queimando
            self.brasa = min(1.0, self.brasa + dt * 4.0)
            self.queimado[no] = min(1.0, self.queimado[no] + dt * 0.45)
            for v in self.vizinhanca[no]:
                self.queimado[v] = min(0.75, self.queimado[v] + dt * 0.12)
            self.fisio.queima(no, dt * 1000.0,
                              intensidade=self.intensidade[self.ferramenta_idx]
                              if self.ferramenta["efeito"] == "chama" else 1.0)
            self.contato_ate = time.perf_counter() + 0.3
        else:
            self.brasa = max(0.0, self.brasa - dt * 2.5)

        # --- mimosa: folíolos fecham e pecíolo cai quando o AP chega
        if getattr(self, "movimento", None) is not None:
            self.movimento.atualiza(self.fisio)

        # --- faísca do taser e rastros do ambiente
        self.choque *= np.exp(-dt / 0.25)
        self.solo_molhado = max(0.0, self.solo_molhado - dt / 45.0)
        self.vigor = max(0.0, self.vigor - dt / 60.0)

        # --- folhas arrancadas: cai, fica fora, rebrota
        for ev in list(self.folhas_fora):
            ev["t"] += dt
            t, folha = ev["t"], ev["folha"]
            if t < T_QUEDA:
                self.estado[folha] = t / T_QUEDA
            elif t < T_QUEDA + T_FORA:
                self.estado[folha] = -1.0
            elif t < T_QUEDA + T_FORA + T_REBROTA:
                self.estado[folha] = -(1.0 - (t - T_QUEDA - T_FORA) / T_REBROTA)
            else:
                self.estado[folha] = 0.0
                self.fisio.religa(folha)
                self.fisio.registro.append((self.fisio.t / 1000.0, "rebrota",
                                            int(folha)))
                self.folhas_fora.remove(ev)

    def ausentes(self):
        """Folhas que não estão no lugar: não podem ser clicadas nem medidas."""
        return {ev["folha"] for ev in self.folhas_fora}

    def dados_render(self):
        """(n, 4) por segmento: ativação, carbonização, faísca, estado."""
        self._sincroniza_eletrodos()
        d = np.zeros((self.n_seg, 4), dtype="f4")
        d[:, 0] = self.fisio.instantaneo()
        d[:, 1] = self.queimado
        d[:, 2] = self.choque
        d[:, 3] = self.estado
        return d

    def _sincroniza_eletrodos(self):
        """Refaz a malha 3D dos eletrodos e fios só quando algo muda: lugar do
        eletrodo, nº de fios, material, gel, tipo de medida ou a cena."""
        cena = getattr(self, "cena", None)
        if cena is None or not hasattr(self, "arv"):
            return
        m = self.metodo
        chave = (id(cena), id(self.arv), self.eletrodo, m.fios, m.material,
                 m.gel, m.intracelular)
        if chave == getattr(self, "_chave_eletr", None):
            return
        self._chave_eletr = chave
        v, i = eletrodos.malha(self.arv, self.eletrodo, m.fios, m.material,
                               m.gel, m.intracelular)
        cena.define_eletrodos(v, i)

    def anim_render(self):
        return {"tempo": self.fisio.t / 1000.0, "balanco": self.balanco,
                "vento": self.fisio.amb.vento, "altura": self.altura_planta,
                "brasa_seg": -1 if self.queimando is None else self.queimando,
                "brasa": self.brasa, "solo": self.solo_molhado,
                "vigor": self.vigor,
                "movimento": (self.movimento.dados()
                              if getattr(self, "movimento", None) is not None
                              else None)}

    def passo_fisica(self, dt_s):
        """Avança a planta e a cadeia de medição em passos de 1 ms."""
        # quanto tempo simulado cabe neste quadro, já com a aceleração
        ms_sim = min(dt_s * 1000.0, 25.0) * self.escala_tempo
        n = int(np.clip(round(ms_sim / (self.dt_passo * 1000.0)), 1, 140))
        ferr = self.ferramenta["acopl"]
        # a ferramenta só acopla ruído durante o contato: a mão que toca ou
        # sacode, o isqueiro enquanto está encostado
        em_contato = (self.queimando is not None
                      or time.perf_counter() < self.contato_ate)
        ferr_ativa = ferr if em_contato else "nenhum"
        for _ in range(n):
            self.fisio.passo(self.dt_passo * 1000.0)
            v = self.fisio.potencial_extracelular(self.eletrodo,
                                                  k_e=self.metodo.k_e)
            bruto, adc = self.cadeia.passo(v, ferramenta=ferr_ativa,
                                           gaiola=self.gaiola,
                                           umidade=self.fisio.amb.umidade)
            self.buf_bruto[self.buf_i] = bruto
            self.buf_adc[self.buf_i] = adc
            self.buf_i = (self.buf_i + 1) % self.buf_n
        self.ruido = float(np.std(self.janela(self.buf_adc,
                                               int(2.0 / self.dt_passo))))

    def janela(self, buf, n):
        """Últimas n amostras do buffer circular, em ordem cronológica."""
        n = min(n, self.buf_n)
        if self.buf_i >= n:
            return buf[self.buf_i - n:self.buf_i]
        return np.concatenate([buf[self.buf_i - n:], buf[:self.buf_i]])

    def estado_hud(self):
        n = int(self.t_div * 10 / self.dt_passo)
        colunas = 460
        jb = self.janela(self.buf_bruto, n)
        corte = (len(jb) // colunas) * colunas
        if corte >= colunas:
            blocos = jb[:corte].reshape(colunas, -1)
            bruto = (blocos.min(axis=1), blocos.max(axis=1))
        else:
            bruto = (jb, jb)
        adc = self.janela(self.buf_adc, n)[::max(1, n // colunas)]
        if self.auto_escala:
            pico = max(float(np.max(np.abs(bruto[0]))), float(np.max(np.abs(bruto[1]))),
                       float(np.max(np.abs(adc))) if len(adc) else 0.0, 1e-4)
            # escolhe a escala 1-2-5 imediatamente acima do pico
            alvo = pico / 3.5
            exp = np.floor(np.log10(alvo))
            for m in (1, 2, 5, 10):
                if m * 10 ** exp >= alvo:
                    # piso de 2 µV/div: abaixo disso a tela só mostraria o
                    # buffer ainda vazio, com uma escala sem sentido
                    self.v_div = max(float(m * 10 ** exp), 0.002)
                    break
        alvo_txt = ""
        if self.alvo is not None:
            s = self.arv.segmentos[self.alvo]
            tipo = "folha" if s.folha else f"ramo (ordem {s.ordem})"
            d = np.linalg.norm(self.arv.centros()[self.alvo]
                               - self.arv.centros()[self.eletrodo])
            alvo_txt = f"{tipo} · seg. {self.alvo} · {d*100:.0f} cm do eletrodo"
        amb = self.fisio.amb
        return {
            "traco_bruto": bruto, "traco_adc": adc,
            "v_bruto": float(self.buf_bruto[self.buf_i - 1]),
            "v_adc": float(self.buf_adc[self.buf_i - 1]),
            "ruido": self.ruido, "v_div": self.v_div, "t_div": self.t_div,
            "ferramentas": [(f["nome"], self.texto_intensidade(i))
                            for i, f in enumerate(FERRAMENTAS)],
            "teclas_ferr": TECLAS_FERR,
            "ferramenta_idx": self.ferramenta_idx,
            "ferramenta_info": self.cadeia.info(self.ferramenta["acopl"]),
            "dica": self.ferramenta["dica"],
            "menu": self.menu,
            "especies": [e["nome"] for e in pl.ESPECIES],
            "especie_idx": self.especie_idx,
            "captura": self.metodo.resumo(),
            "captura_detalhe": self.metodo.detalhe(),
            "captura_estado": {"material": self.metodo.material,
                               "gel": self.metodo.gel,
                               "fios": self.metodo.fios,
                               "intra": self.metodo.intracelular},
            "mira_mouse": self.mira_mouse,
            "mira": ((self._mx * self.hud_escala, self._my * self.hud_escala)
                     if self.modo_mouse else None),
            "aviso": self.aviso if time.perf_counter() < self.aviso_t else "",
            "temp": amb.temperatura, "luz": amb.luz, "vento": amb.vento,
            "umid": amb.umidade,
            "alvo_temp": amb.alvo_temp, "alvo_luz": amb.alvo_luz,
            "alvo_vento": amb.alvo_vento, "alvo_umid": amb.alvo_umid,
            "taxa_temp": amb.taxa_temp, "taxa_luz": amb.taxa_luz,
            "taxa_vento": amb.taxa_vento, "taxa_umid": amb.taxa_umid,
            "escala_tempo": self.escala_tempo,
            "modo_mouse": self.modo_mouse,
            "gaiola": self.gaiola, "eletrodo": self.eletrodo,
            "fps": self.fps, "t": self.fisio.t / 1000.0,
            "alvo": self.alvo, "alvo_txt": alvo_txt,
            "eventos": self.fisio.registro,
        }

    # ------------------------------------------------------------------
    def roda(self, limite_s=0.0, roteiro=None):
        """Laço principal. `roteiro(app)`, se dado, é chamado em todo quadro
        logo antes do swap (com o quadro já desenhado): serve aos testes que
        dirigem o app sem mãos e leem o framebuffer."""
        self._roteiro = roteiro
        self._no_laco = True
        t_ant = time.perf_counter()
        t_ini = t_ant
        quadro = 0
        while not glfw.window_should_close(self.win):
            if limite_s and time.perf_counter() - t_ini > limite_s:
                break
            agora = time.perf_counter()
            dt = min(agora - t_ant, 0.05)
            t_ant = agora
            self.fps = 0.9 * self.fps + 0.1 / max(dt, 1e-6)
            glfw.poll_events()
            if self.carga is not None:
                # trocando de planta: a física fica parada e o quadro é a
                # tela de carregamento; a janela segue respondendo
                self._quadro_carga()
                if self._roteiro:
                    self._roteiro(self)
                glfw.swap_buffers(self.win)
                quadro += 1
                continue
            self.cam.move(self.teclas, dt)

            # mira: a cada 2 quadros, para não pesar. Com o cursor solto o
            # ponto vem do mouse; preso, da cruz no centro da tela.
            if quadro % 2 == 0:
                if self.modo_mouse:
                    mx, my = self._mx, self._my
                else:
                    mx, my = self.larg / 2, self.alt / 2
                d = self.cam.raio(mx, my, self.larg, self.alt)
                self.alvo, self.alvo_pt = pl.raio_segmento(
                    self.cam.pos, d, self.arv, ignorar=self.ausentes())

            if not self.pausado:
                self.passo_fisica(dt)
                self.anima(dt)

            if agora - self._ultimo_hud > 1 / self.hud_hz:
                self._img_hud = self.hud.desenha(self.estado_hud())
                self.cena.hud(self._img_hud)
                self._ultimo_hud = agora

            self.ctx.clear(0.07, 0.09, 0.11)
            mvp = self.cam.matriz(self.larg / self.alt)
            self.cena.desenha(mvp, np.eye(4), self.dados_render(),
                              self.alvo, self.cam.pos,
                              np.array([0.4, 1.0, 0.5]), self.anim_render())
            if self._roteiro:
                self._roteiro(self)
            glfw.swap_buffers(self.win)
            quadro += 1
        self._no_laco = False
        n = max(quadro, 1)
        print(f"{quadro} quadros, {self.fps:.0f} fps no fim")
        glfw.terminate()


    def captura(self, segundos=6.0, saida="captura.png", roteiro=None):
        """Roda sem janela visível e grava um PNG. Serve para conferir o
        resultado sem abrir a aplicação, e para gerar figuras."""
        from PIL import Image
        self.cam.pos = np.array([1.05, 0.78, 1.35])
        self.cam.yaw, self.cam.pitch = -138.0, -14.0
        t = 0.0
        dt = 1 / 30
        while t < segundos:
            if roteiro:
                roteiro(self, t)
            if getattr(self, "alvo_fixo", None) is None:
                d = self.cam.raio(self.larg / 2, self.alt / 2, self.larg, self.alt)
                self.alvo, self.alvo_pt = pl.raio_segmento(
                    self.cam.pos, d, self.arv, ignorar=self.ausentes())
            else:
                self.alvo = self.alvo_fixo
            self.passo_fisica(dt)
            self.anima(dt)
            self._img_hud = self.hud.desenha(self.estado_hud())
            self.cena.hud(self._img_hud)
            self.ctx.clear(0.07, 0.09, 0.11)
            mvp = self.cam.matriz(self.larg / self.alt)
            self.cena.desenha(mvp, np.eye(4), self.dados_render(), self.alvo,
                              self.cam.pos, np.array([0.4, 1.0, 0.5]),
                              self.anim_render())
            glfw.poll_events()
            # a leitura vem ANTES do swap: depois dele o buffer da frente é o
            # quadro anterior, e a imagem sairia atrasada
            dados = self.ctx.screen.read(components=3, alignment=1)
            glfw.swap_buffers(self.win)
            t += dt
        img = Image.frombytes("RGB", (self.larg, self.alt), dados).transpose(
            Image.FLIP_TOP_BOTTOM)
        img.save(saida)
        glfw.terminate()
        return saida


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--qualidade", default="media", choices=["baixa", "media", "alta"])
    p.add_argument("--largura", type=int, default=1280)
    p.add_argument("--altura", type=int, default=720)
    p.add_argument("--captura", type=float, default=0.0,
                   help="roda N segundos sem janela e grava captura.png")
    p.add_argument("--segundos", type=float, default=0.0,
                   help="fecha sozinho depois de N segundos (teste rápido)")
    a = p.parse_args()
    app = App(a.largura, a.altura, a.qualidade, visivel=a.captura <= 0)
    if a.captura > 0:
        print(app.captura(a.captura))
    else:
        app.roda(a.segundos)


if __name__ == "__main__":
    main()
