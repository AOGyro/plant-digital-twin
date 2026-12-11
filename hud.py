"""
Interface na tela: osciloscópio, inventário de ferramentas, ambiente e log.

É desenhada com PIL numa imagem RGBA e enviada como uma textura só. Evita
escrever um motor de texto em OpenGL e custa pouco: a imagem é refeita umas
quinze vezes por segundo, não a cada quadro.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FUNDO = (12, 16, 20, 205)
BORDA = (70, 90, 105, 255)
TXT = (222, 232, 238, 255)
FRACO = (140, 158, 170, 255)
VERDE = (90, 230, 140, 255)
AMBAR = (255, 190, 70, 255)
VERM = (240, 95, 85, 255)
AZUL = (110, 180, 255, 255)


def _fonte(tam):
    for nome in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(nome, tam)
        except OSError:
            continue
    return ImageFont.load_default()


class Hud:
    """Desenha a interface numa imagem RGBA.

    `escala` < 1 significa que a imagem é menor que a janela e será esticada
    pela GPU; fontes e painéis encolhem junto, para que o resultado na tela
    tenha o tamanho pretendido.
    """

    def __init__(self, larg, alt, escala=1.0):
        self.larg, self.alt = larg, alt
        self.e = escala
        self.f = _fonte(max(9, int(15 * escala)))
        self.fb = _fonte(max(10, int(17 * escala)))
        self.fp = _fonte(max(8, int(13 * escala)))

    def px(self, v):
        return int(round(v * self.e))

    # ------------------------------------------------------------------
    # grandezas do ambiente: (chave, rótulo, unidade, min, max, min_taxa, max_taxa)
    AMBIENTE = [
        ("temp", "temperatura", "°C", 0.0, 50.0, 0.05, 5.0),
        ("luz", "luz", "%", 0.0, 1.0, 0.02, 2.0),
        ("vento", "vento", "%", 0.0, 1.0, 0.05, 2.0),
        ("umid", "umidade", "%", 0.05, 1.0, 0.01, 0.5),
    ]

    def desenha(self, est):
        img = Image.new("RGBA", (self.larg, self.alt), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        self.rects = {}
        self.rects_menu = {}
        self.paineis = []
        self._osciloscopio(d, est)
        self._ferramentas(d, est)
        self._ambiente(d, est)
        self._mira(d, est)
        self._log(d, est)
        if est.get("menu"):
            self._menu(d, est)
        return np.asarray(img)

    # ------------------------------------------------------------------
    def _painel(self, d, x, y, w, h, titulo=None):
        # o app usa estes retângulos para saber se um clique caiu na
        # interface ou na cena
        self.paineis.append((x, y, w, h))
        d.rectangle([x, y, x + w, y + h], fill=FUNDO, outline=BORDA)
        if titulo:
            d.text((x + self.px(10), y + self.px(7)), titulo, font=self.fb, fill=TXT)

    def _osciloscopio(self, d, est):
        w, h = int(self.larg * 0.52), self.px(232)
        x, y = self.larg - w - self.px(16), self.alt - h - self.px(16)
        self._painel(d, x, y, w, h)
        gx, gy = x + self.px(54), y + self.px(34)
        gw, gh = w - self.px(70), h - self.px(62)
        # grade: 10 divisões horizontais, 8 verticais
        for i in range(11):
            px = gx + gw * i / 10
            d.line([px, gy, px, gy + gh], fill=(40, 52, 60, 255))
        for i in range(9):
            py = gy + gh * i / 8
            d.line([gx, py, gx + gw, py], fill=(40, 52, 60, 255))
        d.line([gx, gy + gh / 2, gx + gw, gy + gh / 2], fill=(70, 88, 100, 255))
        d.rectangle([gx, gy, gx + gw, gy + gh], outline=BORDA)

        lo, hi = est["traco_bruto"]        # envelope mínimo/máximo do sinal cru
        adc = est["traco_adc"]
        escala = est["v_div"]          # mV por divisão
        meio = gy + gh / 2
        k = (gh / 8) / escala          # pixels por mV

        def alt_px(v):
            return meio - float(np.clip(v, -escala * 4, escala * 4)) * k

        # sinal cru: faixa entre o mínimo e o máximo de cada coluna, como um
        # osciloscópio de verdade. Sem isso o traço subamostrado esconde os
        # 60 Hz da rede, que é justamente o que a demonstração quer mostrar.
        if len(lo) > 1:
            n = len(lo)
            sup = [(gx + gw * i / (n - 1), alt_px(hi[i])) for i in range(n)]
            inf = [(gx + gw * i / (n - 1), alt_px(lo[i])) for i in range(n - 1, -1, -1)]
            d.polygon(sup + inf, fill=(70, 190, 110, 150))

        if len(adc) > 1:
            n = len(adc)
            d.line([(gx + gw * i / (n - 1), alt_px(adc[i])) for i in range(n)],
                   fill=AMBAR, width=max(1, self.px(2)))

        d.text((x + self.px(10), y + self.px(7)),
               f"OSCILOSCÓPIO   {escala:.3g} mV/div   {est['t_div']:.3g} s/div",
               font=self.fb, fill=TXT)
        d.text((x + w - self.px(205), y + self.px(9)),
               "verde: cru · âmbar: após SINC³", font=self.fp, fill=FRACO)
        # eixo vertical
        for i in (-4, -2, 0, 2, 4):
            py = meio - i * (gh / 8)
            d.text((x + self.px(8), py - self.px(8)), f"{i*escala:+.3g}",
                   font=self.fp, fill=FRACO)
        # leituras
        leitura = (f"cru {est['v_bruto']*1e3:8.1f} µV     "
                   f"ADC {est['v_adc']*1e3:8.1f} µV     "
                   f"ruído {est['ruido']*1e3:5.2f} µVrms")
        d.text((gx, y + h - self.px(24)), leitura, font=self.f, fill=TXT)

    def _ferramentas(self, d, est):
        ferr = est["ferramentas"]
        teclas = est.get("teclas_ferr", "0123456789-=")
        linha = self.px(23)
        h = self.px(30) + len(ferr) * linha + self.px(46)
        w = self.px(330)
        x, y = self.px(16), self.alt - h - self.px(16)
        self._painel(d, x, y, w, h, "FERRAMENTAS")
        yy = y + self.px(28)
        for i, (nome, intens) in enumerate(ferr):
            sel = (i == est["ferramenta_idx"])
            if sel:
                d.rectangle([x + self.px(6), yy - self.px(2),
                             x + w - self.px(6), yy + self.px(19)],
                            fill=(45, 62, 72, 255), outline=AMBAR)
            tecla = teclas[i] if i < len(teclas) else " "
            d.text((x + self.px(12), yy), tecla, font=self.fp,
                   fill=AMBAR if sel else FRACO)
            d.text((x + self.px(30), yy), nome, font=self.f,
                   fill=AMBAR if sel else TXT)
            if intens:
                lw = d.textlength(intens, font=self.fp)
                d.text((x + w - self.px(12) - lw, yy + self.px(2)), intens,
                       font=self.fp, fill=VERDE if sel else FRACO)
            yy += linha
        d.text((x + self.px(10), y + h - self.px(40)), est.get("dica", ""),
               font=self.fp, fill=AMBAR)
        d.text((x + self.px(10), y + h - self.px(22)),
               "roda do mouse: intensidade    Esc: menu", font=self.fp, fill=FRACO)

    def _barra(self, d, chave, x, y, w, frac, cor, rotulo):
        """Uma barra deslizante. Guarda o retângulo para o app testar o clique."""
        h = self.px(13)
        d.rectangle([x, y, x + w, y + h], fill=(26, 34, 40, 255), outline=BORDA)
        d.rectangle([x, y, x + w * float(np.clip(frac, 0, 1)), y + h], fill=cor)
        cx = x + w * float(np.clip(frac, 0, 1))
        d.rectangle([cx - self.px(3), y - self.px(2), cx + self.px(3), y + h + self.px(2)],
                    fill=(235, 242, 248, 255), outline=BORDA)
        d.text((x + w + self.px(8), y - self.px(1)), rotulo, font=self.fp, fill=TXT)
        self.rects[chave] = (x, y - self.px(3), w, h + self.px(6))

    def _ambiente(self, d, est):
        w, h = self.px(372), self.px(306)
        x, y = self.px(16), self.px(16)
        self._painel(d, x, y, w, h, "AMBIENTE")
        d.text((x + w - self.px(150), y + self.px(10)),
               "alvo e taxa de variação", font=self.fp, fill=FRACO)
        lx = x + self.px(12)
        bw = self.px(176)
        for i, (ch, rot, uni, lo, hi, tlo, thi) in enumerate(self.AMBIENTE):
            yy = y + self.px(38) + i * self.px(62)
            atual = est[ch]
            alvo = est["alvo_" + ch]
            taxa = est["taxa_" + ch]
            esc = 1.0 if uni == "°C" else 100.0
            d.text((lx, yy), f"{rot}", font=self.f, fill=TXT)
            d.text((lx + self.px(104), yy),
                   f"{atual*esc:5.1f} {uni}", font=self.f, fill=VERDE)
            d.text((lx + self.px(196), yy),
                   f"alvo {alvo*esc:5.1f}", font=self.fp, fill=FRACO)
            self._barra(d, "alvo_" + ch, lx, yy + self.px(21), bw,
                        (alvo - lo) / (hi - lo), (70, 120, 170, 255),
                        f"{taxa:.2f} {uni}/s" if uni == "°C" else f"{taxa*100:.0f} %/s")
            self._barra(d, "taxa_" + ch, lx + bw + self.px(96), yy + self.px(21),
                        self.px(60), (taxa - tlo) / (thi - tlo), (170, 110, 60, 255), "")
        esc = est.get("escala_tempo", 1)
        d.text((lx, y + h - self.px(26)),
               f"gaiola {'sim' if est['gaiola'] else 'não'} (G)    "
               f"eletrodo seg. {est['eletrodo']}    {est['fps']:.0f} fps",
               font=self.fp, fill=FRACO)
        if esc > 1:
            d.text((x + w - self.px(96), y + h - self.px(26)),
                   f"tempo ×{esc}", font=self.f, fill=AMBAR)

    def _faixa(self, d, texto, topo, cor=AMBAR):
        """Aviso centralizado no alto da tela."""
        cx = self.larg // 2
        tw = d.textlength(texto, font=self.f)
        d.rectangle([cx - tw / 2 - self.px(10), topo,
                     cx + tw / 2 + self.px(10), topo + self.px(28)],
                    fill=FUNDO, outline=cor)
        d.text((cx - tw / 2, topo + self.px(5)), texto, font=self.f, fill=cor)

    def _mira(self, d, est):
        if est.get("mira_mouse"):
            self._faixa(d, "clique no ponto — Ctrl ou botão direito gira a câmera",
                        self.px(16))
        elif est.get("modo_mouse"):
            self._faixa(d, "cursor solto — clique na cena para voltar a olhar",
                        self.px(16))
        if est.get("aviso"):
            self._faixa(d, est["aviso"], self.px(50), VERDE)
        # com o cursor solto a mira acompanha o ponteiro; preso, fica no centro
        pos = est.get("mira")
        cx, cy = (int(pos[0]), int(pos[1])) if pos else (self.larg // 2,
                                                         self.alt // 2)
        c = AMBAR if est["alvo"] is not None else FRACO
        r1, r2 = self.px(9), self.px(3)
        lw = max(1, self.px(2))
        if pos:
            d.ellipse([cx - r1, cy - r1, cx + r1, cy + r1], outline=c, width=lw)
        else:
            d.line([cx - r1, cy, cx - r2, cy], fill=c, width=lw)
            d.line([cx + r2, cy, cx + r1, cy], fill=c, width=lw)
            d.line([cx, cy - r1, cx, cy - r2], fill=c, width=lw)
            d.line([cx, cy + r2, cx, cy + r1], fill=c, width=lw)
        if est["alvo_txt"]:
            cy = min(cy, self.alt - self.px(60))
            tw = d.textlength(est["alvo_txt"], font=self.f)
            d.rectangle([cx - tw / 2 - self.px(8), cy + self.px(20),
                         cx + tw / 2 + self.px(8), cy + self.px(44)],
                        fill=FUNDO, outline=BORDA)
            d.text((cx - tw / 2, cy + self.px(24)), est["alvo_txt"],
                   font=self.f, fill=TXT)

    def _botao(self, d, x, y, w, h, texto, chave, ligado=False):
        """Opção clicável do menu. Guarda o retângulo para o app testar."""
        d.rectangle([x, y, x + w, y + h],
                    fill=(48, 70, 58, 255) if ligado else (24, 32, 38, 255),
                    outline=VERDE if ligado else BORDA)
        tw = d.textlength(texto, font=self.f)
        d.text((x + (w - tw) / 2, y + self.px(5)), texto, font=self.f,
               fill=VERDE if ligado else TXT)
        self.rects_menu[chave] = (x, y, w, h)

    def _menu(self, d, est):
        """Menu do Esc: a planta e o método de captura."""
        w, h = self.px(560), self.px(430)
        x = (self.larg - w) // 2
        y = (self.alt - h) // 2
        # escurece o fundo, para o menu ficar legível no projetor
        d.rectangle([0, 0, self.larg, self.alt], fill=(6, 8, 10, 170))
        self._painel(d, x, y, w, h, "MENU — planta e método de captura")
        lx = x + self.px(16)
        yy = y + self.px(38)

        d.text((lx, yy), "PLANTA", font=self.fp, fill=FRACO)
        yy += self.px(18)
        bw, bh = self.px(255), self.px(26)
        for i, nome in enumerate(est.get("especies", [])):
            self._botao(d, lx + (i % 2) * (bw + self.px(12)),
                        yy + (i // 2) * (bh + self.px(6)), bw, bh, nome,
                        "especie:%d" % i, ligado=(i == est.get("especie_idx")))
        linhas = (len(est.get("especies", [])) + 1) // 2
        yy += linhas * (bh + self.px(6)) + self.px(14)

        cap = est.get("captura_estado", {})
        d.text((lx, yy), "CAPTURA", font=self.fp, fill=FRACO)
        yy += self.px(18)
        grupos = [
            ("material", [("prata", "prata (Ag/AgCl)"), ("cobre", "cobre"),
                          ("ouro", "ouro")], cap.get("material")),
            ("gel", [("sim", "com gel"), ("nao", "sem gel")],
             "sim" if cap.get("gel") else "nao"),
            ("fios", [("3", "3 fios (ref. ativa)"), ("2", "2 fios")],
             str(cap.get("fios"))),
            ("medida", [("super", "superficial"), ("intra", "intracelular")],
             "intra" if cap.get("intra") else "super"),
        ]
        for grupo, opcoes, atual in grupos:
            bx = lx
            lw = self.px(168) if len(opcoes) == 3 else self.px(255)
            for valor, rotulo in opcoes:
                self._botao(d, bx, yy, lw, bh, rotulo,
                            "%s:%s" % (grupo, valor), ligado=(valor == atual))
                bx += lw + self.px(12)
            yy += bh + self.px(8)

        d.text((lx, y + h - self.px(54)), est.get("captura", ""),
               font=self.f, fill=TXT)
        d.text((lx, y + h - self.px(34)), est.get("captura_detalhe", ""),
               font=self.fp, fill=VERDE)
        self._botao(d, x + w - self.px(120), y + h - self.px(44),
                    self.px(104), bh, "fechar (Esc)", "fechar:")

    # ------------------------------------------------------------------
    # tela de carregamento (troca de planta)
    # ------------------------------------------------------------------
    def desenha_carga(self, info):
        """Tela de carregamento por cima da cena.

        `info` traz o nome da planta, a fração total (0 a 1), as etapas
        (rótulos) e o índice da etapa em andamento. A barra é a soma das
        etapas já feitas mais a fração medida da etapa atual: não é animação.
        Letras grandes e contraste alto, por causa do projetor.
        """
        if getattr(self, "_fc_tit", None) is None:
            self._fc_tit = _fonte(max(14, self.px(36)))
            self._fc_txt = _fonte(max(12, self.px(26)))
            self._fc_peq = _fonte(max(11, self.px(22)))
        img = Image.new("RGBA", (self.larg, self.alt), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        # escurece a cena: a planta antiga fica ao fundo, claramente parada
        d.rectangle([0, 0, self.larg, self.alt], fill=(6, 8, 10, 215))
        etapas = info["etapas"]
        atual = info["etapa"]
        frac = float(np.clip(info["frac"], 0.0, 1.0))
        w = min(self.px(820), self.larg - self.px(32))
        h = self.px(150) + len(etapas) * self.px(36) + self.px(40)
        x, y = (self.larg - w) // 2, (self.alt - h) // 2
        d.rectangle([x, y, x + w, y + h], fill=(12, 16, 20, 245), outline=BORDA,
                    width=max(1, self.px(2)))
        m = self.px(24)
        titulo = "Carregando %s… %d %%" % (info["nome"], int(frac * 100))
        d.text((x + m, y + self.px(18)), titulo, font=self._fc_tit, fill=TXT)
        # barra grossa, verde sobre fundo escuro
        bx, by = x + m, y + self.px(76)
        bw, bh = w - 2 * m, self.px(34)
        d.rectangle([bx, by, bx + bw, by + bh], fill=(26, 34, 40, 255),
                    outline=BORDA, width=max(1, self.px(2)))
        if frac > 0:
            d.rectangle([bx + self.px(3), by + self.px(3),
                         bx + self.px(3) + (bw - self.px(6)) * frac,
                         by + bh - self.px(3)], fill=VERDE)
        # lista das etapas: feita (verde), em andamento (âmbar), por vir
        yy = by + bh + self.px(24)
        r = self.px(8)
        for i, rot in enumerate(etapas):
            cy = yy + self.px(19)
            cx = x + m + r
            if i < atual:
                cor = VERDE
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=VERDE)
            elif i == atual:
                cor = AMBAR
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=AMBAR)
            else:
                cor = FRACO
                d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=FRACO,
                          width=max(1, self.px(2)))
            d.text((x + m + 3 * r, yy), rot, font=self._fc_txt, fill=cor)
            yy += self.px(36)
        d.text((x + m, y + h - self.px(36)),
               "aguarde: a planta fica parada até terminar   ·   Shift+Esc sai",
               font=self._fc_peq, fill=TXT)
        return np.asarray(img)

    def _log(self, d, est):
        w, h = self.px(344), self.px(156)
        x, y = self.larg - w - self.px(16), self.px(16)
        self._painel(d, x, y, w, h, "EVENTOS")
        for i, (t, tipo, no) in enumerate(est["eventos"][-5:]):
            cor = {"mecânico": VERDE, "térmico": VERM, "elétrico": AZUL,
                   "corte": VERM, "VP": AMBAR}.get(tipo, TXT)
            d.text((x + self.px(12), y + self.px(36) + i * self.px(22)),
                   f"{t:7.1f} s   {tipo:<10s} seg. {no}", font=self.f, fill=cor)
