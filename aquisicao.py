"""
Cadeia de medição em tempo real: do eletrodo ao número de 24 bits.

É a mesma cadeia da monografia, com os mesmos valores:

  eletrodo (Randles)  ->  proteção 100 kΩ  ->  INA333 G = 11
    ->  filtro RC de 10 Hz  ->  ADS122C04 (PGA 4, 24 bits, SINC³ a 20 SPS)

O que cada ferramenta muda
--------------------------
O corpo humano é uma antena para a rede de 60 Hz. Quem decide o ruído que
entra não é o sinal da planta, e sim como a mão está acoplada:

  dedo            o dedo toca a folha: acoplamento máximo da mão (o corpo
                  injeta modo comum), e ainda estimula a planta mecanicamente;
  probe (mão)     a mão segura a ponta de prova metálica: mesmo acoplamento de
                  rede, mas o sinal depende de onde a ponta encosta — num ramo
                  não estimulado ele chega atenuado pela distância elétrica;
  bastão          haste plástica: a mão fica longe do ponto de medição e o
                  acoplamento de rede cai mais de uma ordem de grandeza.

O modo comum vira diferencial pelo CMRR efetivo de 59,4 dB medido na Seção
4.2.1 — não pelos 100 dB de catálogo.

Tudo em milivolts referidos à entrada, salvo onde indicado.
"""
from dataclasses import dataclass, field
import numpy as np

# --- parâmetros da monografia ---------------------------------------------
GANHO_INA = 11.0
PGA_ADC = 4.0
V_REF_ADC = 2.048
BITS = 24
F_FILTRO = 10.0                 # Hz, RC anti-aliasing (16 kΩ, 1 µF)
RUIDO_RTI = 0.741e-3            # mV rms, 1 mHz a 10 Hz, com proteção de 100 kΩ
# densidade equivalente: o piso acima integrado na banda útil de 10 Hz
RUIDO_DENS = RUIDO_RTI / np.sqrt(3.0)           # mV/√Hz
# erro de rede medido na Seção 5.6 para a placa presa à terra, com 127 V:
# 11,55 µV por volt de rede. É a referência para calibrar o acoplamento.
ERRO_REDE_PICO = 1.467 * np.sqrt(2)             # mV de pico, acoplamento de 100 pF
CMRR_DB = 59.4
V_REDE = 127.0                  # Vrms
F_REDE = 60.0
TAXA_SINC = 20.0                # amostras por segundo na saída
MEIA_CELULA = 10.0              # mV, diferença de potencial dos dois eletrodos
# fração do potencial de membrana que um eletrodo de superfície vê; tem de ser
# a mesma de fisiologia.Planta.potencial_extracelular
K_E_SUPERFICIE = 0.092

# ---------------------------------------------------------------------------
# Método de captura
# ---------------------------------------------------------------------------
# A cadeia da monografia (eletrodo de Ag/AgCl, com gel, três fios, medida de
# superfície) é a referência: todos os multiplicadores abaixo valem 1 nela.
# Os demais casos são ESTIMATIVAS DECLARADAS, de ordem de grandeza, não
# medidas neste trabalho — servem para a simulação mostrar a consequência de
# cada escolha, não para substituir uma caracterização.
#
#   prata (Ag/AgCl)  eletrodo reversível: a troca de Cl⁻ fixa o potencial de
#                    meia-célula, então a deriva e o ruído 1/f são os menores;
#   cobre            meia-célula mal definida sobre tecido vegetal, com
#                    corrosão: deriva de ordens de grandeza maior e mais 1/f;
#   ouro             inerte, mas polarizável: pouca deriva e impedância alta
#                    em frequência baixa, o que aumenta o 1/f.
MATERIAIS = {
    "prata": {"rotulo": "prata (Ag/AgCl)", "f_1f": 1.0, "f_deriva": 1.0, "f_rs": 1.0},
    "cobre": {"rotulo": "cobre", "f_1f": 2.6, "f_deriva": 12.0, "f_rs": 1.4},
    "ouro": {"rotulo": "ouro", "f_1f": 1.6, "f_deriva": 2.0, "f_rs": 1.1},
}


@dataclass
class Captura:
    """Como o sinal é captado. Muda ruído, deriva, rede e amplitude."""
    material: str = "prata"
    gel: bool = True
    fios: int = 3                   # 3 = referência ativa (guarda/RLD)
    intracelular: bool = False

    @property
    def f_rs(self):
        """Impedância de contato, em múltiplos da cadeia de referência."""
        m = MATERIAIS[self.material]["f_rs"]
        # o gel molha a interface e derruba a resistência de espalhamento
        m *= 1.0 if self.gel else 3.0
        # o microeletrodo intracelular é uma ponta fina: impedância altíssima
        return m * (40.0 if self.intracelular else 1.0)

    @property
    def f_ruido(self):
        """Ruído total: térmico (vai com a raiz de R) vezes o 1/f do material."""
        return np.sqrt(self.f_rs) * MATERIAIS[self.material]["f_1f"]

    @property
    def f_deriva(self):
        return MATERIAIS[self.material]["f_deriva"] * (1.0 if self.gel else 2.0)

    @property
    def f_rede(self):
        """Acoplamento de 60 Hz. Três fios = referência ativa, 20 dB a menos."""
        f = 1.0 if self.fios >= 3 else 10.0
        f *= 1.0 if self.gel else 1.3       # contato pior, mais modo comum
        return f * (1.5 if self.intracelular else 1.0)

    @property
    def k_e(self):
        """Fração do potencial de membrana que chega ao amplificador.

        Na superfície o eletrodo vê alguns por cento do que a célula faz; o
        microeletrodo intracelular vê o potencial de membrana inteiro.
        """
        return 1.0 if self.intracelular else K_E_SUPERFICIE

    def resumo(self):
        m = MATERIAIS[self.material]["rotulo"]
        return "%s, %s gel, %d fios, %s" % (
            m, "com" if self.gel else "sem", self.fios,
            "intracelular" if self.intracelular else "superficial")

    def detalhe(self):
        return ("ruído ×%.1f   deriva ×%.0f   rede ×%.1f   sinal ×%.0f"
                % (self.f_ruido, self.f_deriva, self.f_rede,
                   self.k_e / K_E_SUPERFICIE))


# acoplamento de modo comum de cada ferramenta, em pF equivalentes de corpo
ACOPLAMENTO = {
    "dedo": 100.0,
    "probe": 85.0,
    "bastao": 4.0,
    "nenhum": 0.0,
}


@dataclass
class Eletrodo:
    """Interface eletrodo–tecido (Randles), com os valores do Capítulo 3."""
    rs: float = 1.0e6
    rct: float = 50e6
    cdl: float = 100e-9

    def __post_init__(self):
        self.v_cdl = 0.0

    def passo(self, v_in, dt):
        """A interface quase não filtra na banda útil.

        A constante Rct·Cdl vale 5 s (0,03 Hz), e a cadeia é acoplada em
        corrente contínua: o sinal passa inteiro. O estado da dupla camada é
        mantido porque é ele que governa o transitório de religamento da
        Seção 5.5.
        """
        tau = self.rct * self.cdl
        self.v_cdl += (v_in - self.v_cdl) * (dt / tau)
        return v_in


class Cadeia:
    """Cadeia completa, avançada em passos de dt segundos."""

    def __init__(self, dt=0.001, semente=3, captura=None):
        self.dt = dt
        self.captura = captura or Captura()
        self.rng = np.random.default_rng(semente)
        self.e1 = Eletrodo(1.0e6, 50e6, 100e-9)
        self.e2 = Eletrodo(1.3e6, 65e6, 80e-9)        # 30 % de diferença
        self.t = 0.0
        self.y_rc = 0.0            # saída do filtro RC
        self.ruido_1f = 0.0
        # SINC³ decimado: N amostras de entrada por amostra de saída (20 SPS).
        # O núcleo é a convolução de três janelas retangulares de N, ou seja,
        # (1 − z⁻ᴺ)³ / (N(1 − z⁻¹))³ — nulos em todos os múltiplos de 20 Hz.
        self.n_sinc = max(1, int(round(1.0 / (TAXA_SINC * dt))))
        caixa = np.ones(self.n_sinc) / self.n_sinc
        self.nucleo = np.convolve(np.convolve(caixa, caixa), caixa)
        self.janela = np.zeros(len(self.nucleo))    # últimas 3N−2 amostras
        self.cont_sinc = 0
        self.ultimo_adc = 0.0
        # ruído sorteado em blocos: três sorteios escalares por passo eram
        # uma parte grande do custo da cadeia
        self._bloco = 4096
        self._ruido = None
        self._k_ruido = self._bloco
        self.deriva_eletrodo = 0.0

    # ------------------------------------------------------------------
    def passo(self, v_planta_mV, ferramenta="nenhum", gaiola=False, umidade=0.6):
        """Avança um passo. Devolve (sinal bruto RTI, amostra do ADC em mV).

        `umidade` entra porque ar seco aumenta a impedância de contato do
        eletrodo, e com ela o ruído térmico que a Seção 4.3 identificou como
        dominante.
        """
        dt = self.dt
        self.t += dt

        # --- interferência da rede, acoplada pela mão/ferramenta --------
        # O caminho é: rede -> capacitância do corpo -> planta -> eletrodo.
        # Em vez de recalcular o divisor, a amplitude é calibrada pelo valor
        # que a Seção 5.6 mediu (1,47 mV RTI com a placa presa à terra) e
        # escalada pelo acoplamento da ferramenta. O CMRR efetivo de 59,4 dB
        # já está embutido nesse número medido.
        c_corpo = ACOPLAMENTO.get(ferramenta, 0.0) * self.captura.f_rede
        if gaiola:
            c_corpo *= 0.04                     # gaiola de Faraday aterrada
        v_dif_rede = (ERRO_REDE_PICO * (c_corpo / 100.0)
                      * np.sin(2 * np.pi * F_REDE * self.t))

        # --- ruído do eletrodo: branco + 1/f ---------------------------
        f_umid = 1.0 + 1.6 * (0.6 - min(umidade, 0.6)) / 0.55
        f_cap = self.captura.f_ruido
        if self._k_ruido >= self._bloco:
            self._ruido = self.rng.standard_normal((self._bloco, 3))
            self._k_ruido = 0
        z = self._ruido[self._k_ruido]
        self._k_ruido += 1
        branco = z[0] * RUIDO_DENS * f_umid * f_cap * np.sqrt(0.5 / dt)
        self.ruido_1f += (z[1] * RUIDO_RTI * 1.4 * f_cap
                          - self.ruido_1f) * (dt / 2.5)
        # --- deriva lenta do eletrodo (meia-célula que caminha) --------
        self.deriva_eletrodo += z[2] * 2e-4 * self.captura.f_deriva * dt
        self.deriva_eletrodo *= (1 - dt / 600.0)

        # --- sinal da planta pela interface ----------------------------
        v = self.e1.passo(v_planta_mV, dt)
        v_rti = v + v_dif_rede + branco + self.ruido_1f + self.deriva_eletrodo

        # --- filtro RC de 10 Hz ----------------------------------------
        a = dt / (dt + 1.0 / (2 * np.pi * F_FILTRO))
        self.y_rc += (v_rti - self.y_rc) * a

        # --- conversor: ganho, quantização e SINC³ ---------------------
        v_adc = self.y_rc * GANHO_INA * PGA_ADC * 1e-3          # V na entrada
        lsb = 2 * V_REF_ADC / (2 ** BITS)
        v_q = np.round(v_adc / lsb) * lsb
        # janela deslizante das últimas 3N−2 amostras quantizadas
        self.janela[:-1] = self.janela[1:]
        self.janela[-1] = v_q
        self.cont_sinc += 1
        if self.cont_sinc >= self.n_sinc:
            # uma amostra de saída a cada N de entrada: é isto que faz o
            # conversor entregar 20 amostras por segundo. Entre uma e outra o
            # valor fica mantido, como num conversor real lido a 1 kHz.
            self.cont_sinc = 0
            y = float(np.dot(self.nucleo[::-1], self.janela))
            self.ultimo_adc = y / (GANHO_INA * PGA_ADC) * 1e3
        return v_rti, self.ultimo_adc

    # ------------------------------------------------------------------
    def processa(self, v_planta, acopl_pf, gaiola=False, umidade=0.6):
        """A cadeia inteira de uma vez, sobre uma série (para a bateria).

        Mesma física do `passo`, vetorizada: como a cadeia não realimenta a
        planta, dá para simular a fisiologia primeiro e passar o sinal todo
        pela cadeia depois. `acopl_pf` é o acoplamento de rede em pF em cada
        amostra (a mão só acopla durante o contato); `umidade` pode ser
        escalar ou série.

        Devolve (bruto RTI, saída do conversor mantida), em mV.
        """
        from scipy.signal import lfilter
        dt = self.dt
        n = len(v_planta)
        t = self.t + dt * np.arange(1, n + 1)
        self.t = float(t[-1])
        c = np.asarray(acopl_pf, dtype=float) * self.captura.f_rede
        if gaiola:
            c = c * 0.04
        rede = ERRO_REDE_PICO * (c / 100.0) * np.sin(2 * np.pi * F_REDE * t)
        umid = np.broadcast_to(np.asarray(umidade, dtype=float), (n,))
        f_umid = 1.0 + 1.6 * (0.6 - np.minimum(umid, 0.6)) / 0.55
        f_cap = self.captura.f_ruido
        z = self.rng.standard_normal((n, 3))
        branco = z[:, 0] * RUIDO_DENS * f_umid * f_cap * np.sqrt(0.5 / dt)
        # 1/f: o mesmo filtro de um polo do passo a passo, com estado inicial
        a1 = dt / 2.5
        r1f, _ = lfilter([a1], [1.0, -(1.0 - a1)],
                         z[:, 1] * RUIDO_RTI * 1.4 * f_cap,
                         zi=[(1.0 - a1) * self.ruido_1f])
        self.ruido_1f = float(r1f[-1])
        # deriva: passeio aleatório com fuga de 600 s
        b1 = 1.0 - dt / 600.0
        # o passo a passo faz (d + incremento)·b, por isso b no numerador
        der, _ = lfilter([b1], [1.0, -b1],
                         z[:, 2] * 2e-4 * self.captura.f_deriva * dt,
                         zi=[b1 * self.deriva_eletrodo])
        self.deriva_eletrodo = float(der[-1])
        v_rti = np.asarray(v_planta, dtype=float) + rede + branco + r1f + der
        # filtro RC de 10 Hz
        a = dt / (dt + 1.0 / (2 * np.pi * F_FILTRO))
        y_rc, _ = lfilter([a], [1.0, -(1.0 - a)], v_rti,
                          zi=[(1.0 - a) * self.y_rc])
        self.y_rc = float(y_rc[-1])
        # conversor: quantização e SINC³ decimado, com o valor mantido
        lsb = 2 * V_REF_ADC / (2 ** BITS)
        v_q = np.round(y_rc * GANHO_INA * PGA_ADC * 1e-3 / lsb) * lsb
        cheio = np.convolve(v_q, self.nucleo)[:n]
        N = self.n_sinc
        saida = np.empty(n)
        idx = np.arange(N - 1, n, N)                # instantes de conversão
        vals = cheio[idx] / (GANHO_INA * PGA_ADC) * 1e3
        anterior = self.ultimo_adc
        pos = 0
        for i, v in zip(idx, vals):
            saida[pos:i] = anterior
            anterior = v
            pos = i
        saida[pos:] = anterior
        self.ultimo_adc = float(anterior)
        return v_rti, saida

    # ------------------------------------------------------------------
    def escala_sinal(self):
        """Quanto o método de captura amplia o sinal da planta."""
        return self.captura.k_e / K_E_SUPERFICIE

    def info(self, ferramenta):
        """Texto curto para o HUD: o que esta ferramenta faz com o ruído."""
        return {
            "dedo": "dedo na folha: acoplamento de rede máximo, estimula a planta",
            "probe": "ponta de prova na mão: mesmo ruído de rede, sinal do ponto tocado",
            "bastao": "bastão plástico: mão isolada, ruído de rede 25x menor",
            "nenhum": "sem contato",
        }.get(ferramenta, "")
