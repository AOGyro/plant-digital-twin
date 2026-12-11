"""
Eletrofisiologia da planta — núcleo do gêmeo digital.

Mecanismo (Seção 2.1 da monografia; Sukhov e Vodeneev; Fromm e Lautner, 2007)
----------------------------------------------------------------------------
  1. a despolarização abre canais de Ca²⁺ dependentes de voltagem;
  2. o Ca²⁺ que entra eleva a concentração citosólica;
  3. o Ca²⁺ citosólico abre canais de Cl⁻ e inibe a H⁺-ATPase — esse par produz
     a grande despolarização do potencial de ação vegetal;
  4. canais de K⁺ retificadores de saída, lentos, repolarizam;
  5. enquanto o Ca²⁺ não volta ao repouso, a célula fica refratária.

Duas decisões de modelagem vêm de Sukhov et al. (2011), e são o que faz o
modelo funcionar:

  * **A H⁺-ATPase é eletrogênica.** Ela não é uma condutância para E_H: é uma
    bomba cujo potencial de equilíbrio vale E_P = ΔG_ATP/F + E_H ≈ −575 mV.
    É isso que mantém a célula vegetal em torno de −160 mV, muito abaixo do
    repouso animal. (Modelá-la como condutância para −57 mV impede qualquer
    potencial de repouso abaixo disso — erro cometido e corrigido aqui.)
  * **O potencial de membrana é resolvido na forma estacionária** (Eq. 1 e 4
    do artigo): Em = Σ(g·E) / Σ(g). A constante de tempo da membrana vegetal é
    de 0,1 a 2 ms, mas os eventos duram segundos; integrar a equação
    diferencial exigiria passos de microssegundos. Com os vizinhos entrando na
    mesma equação (Eq. 4), o sistema linear é resolvido por algumas varreduras
    de Jacobi a cada passo.

Condutâncias máximas e potenciais de equilíbrio: tabela de um modelo
Hodgkin-Huxley de AP vegetal (arXiv:2512.15236), divididas por 100 para dar
uma resistência de membrana compatível com célula vegetal. As cinéticas de
abertura não são publicadas em forma fechada; foram ajustadas para reproduzir
as durações e velocidades da Seção 2.2 da monografia.

Simplificações declaradas
-------------------------
  * fluxos passivos por lei de Ohm, não pela equação de Goldman-Hodgkin-Katz;
  * só o Ca²⁺ citosólico é dinâmico (K⁺, Cl⁻ e H⁺ ficam fixos);
  * sem difusão de íons pelo apoplasto (Eq. 5 do artigo);
  * um nó por segmento de ramo, não uma malha de células de 100 µm;
  * **a frente do AP é transportada por um agendador, não pelo acoplamento.**
    A velocidade de condução medida em planta é de milímetros por segundo
    (2 a 9 mm/s em Madariaga et al., 2024), o que corresponde a um atraso de
    dezenas de milissegundos entre células de 100 µm. Como aqui um nó tem
    centímetros, o acoplamento elétrico entre nós vizinhos levaria a frente
    de um nó ao outro quase instantaneamente — e foi o que aconteceu na
    primeira versão, que propagava a ~1 m/s. O acoplamento ficou então abaixo
    do limiar de propagação (serve só para o espalhamento eletrotônico
    subliminar, que o eletrodo enxerga) e a frente é agendada nó a nó com
    atraso igual à distância dividida por `v_ap`.

Unidades: mV, ms, µM, mS/cm².
"""
from dataclasses import dataclass, field
import math
import numpy as np
from scipy import sparse
from scipy.special import expit

# --- potenciais de equilíbrio (mV) -----------------------------------------
E_K, E_CA, E_CL, E_H, E_L = -65.0, 43.0, -25.0, -57.4, 9.0
# bomba de prótons: ΔG_ATP ≈ −50 kJ/mol  ->  ΔG/F ≈ −518 mV
E_P = -518.0 + E_H

# --- condutâncias máximas (mS/cm²), tabela publicada ÷ 100 -----------------
G_K, G_CA, G_CL, G_L = 0.90, 1.20, 0.31, 0.06
G_K0 = 0.25              # fuga basal de K⁺: segura o repouso quando a bomba cai
G_P = 0.076              # H⁺-ATPase em plena atividade

EM_REPOUSO = -158.0      # resultado do balanço acima, não um valor imposto
CA_REPOUSO = 0.10        # µM
CA_MEIA_CL = 0.85        # µM: meia ativação dos canais de Cl⁻ pelo Ca²⁺
CA_MEIA_PUMP = 0.90      # µM: meia inibição da H⁺-ATPase pelo Ca²⁺
Q10 = 3.0
T_REF = 22.0

TAU_M = 11.0             # ms, ativação do canal de Ca²⁺ (define a velocidade)
TAU_HCA_FECHA = 800.0   # ms, inativação do canal de Ca²⁺ (encerra o AP).
                         # É esta constante que fixa a largura do AP: 700 ms
                         # dão 0,9 s e 2200 ms dão 3,5 s. 1600 ms dão 2,3 s,
                         # que é a mediana das 171 respostas medidas na
                         # Libreria de Madariaga et al. (2024).
TAU_HCA_ABRE = 3500.0    # ms, recuperação da inativação (período refratário)
TAU_N = 950.0            # ms, ativação do canal de K⁺ (repolarização)
TAU_CA = 900.0           # ms, remoção do Ca²⁺ citosólico (refratariedade).
                         # Com 2300 ms o Ca²⁺ segurava o Cl⁻ aberto e o pico
                         # virava platô: o traço descia em penhasco, e não na
                         # curva de decaimento que se mede.
V_AP = 0.005             # m/s, velocidade de condução do AP (2 a 9 mm/s,
                         # Madariaga et al., 2024; sundew 3,2, tomate ~9,
                         # mimosa ~8 mm/s)
V_VP = 0.0025            # m/s, velocidade da onda hidráulica do VP
VP_BOMBA = 0.8           # quanto o VP inibe a H⁺-ATPase. Com 3,0 o VP
                         # despolarizava mais de 130 mV em qualquer distância
                         # e disparava um AP em cada nó por onde passava — era
                         # o trem de picos a cada 14 s visto na validação. Com
                         # 0,8 ele despolariza algumas dezenas de mV longe da
                         # ferida, que é a faixa descrita na literatura, e só
                         # dispara AP perto dela.
LIMIAR_DISPARO = -40.0   # mV: acima disso o nó está mesmo disparando. Fica
                         # bem acima do que o espalhamento eletrotônico de um
                         # vizinho consegue produzir (~-125 mV), senão a frente
                         # se autopropagaria de novo pelo acoplamento
REFRATARIO = 8000.0      # ms sem poder ser reexcitado pela frente
T_RECRUTA = 1200.0       # ms que a frente leva para recrutar um nó inteiro.
                         # Um nó representa centímetros de tecido, e a frente
                         # varre esse tecido célula a célula: a excitação
                         # entra em rampa, não em degrau. É isso que dá ao
                         # traço no eletrodo a subida de ~1,3 s que se mede
                         # nas gravações reais (um degrau dava 0,1 s).
RECRUTA_TOTAL = 2.6      # quanto de `mec` a rampa entrega ao todo
E_MEC = 0.0              # mV: reversão dos canais mecanossensíveis (catiônicos
                         # não seletivos). Antes `mec` entrava como corrente
                         # sem reversão (55·mec), e o nó tocado ia a +20..+30 mV,
                         # com 175 mV de amplitude: acima da faixa de AP vegetal
                         # (achado por validacao/depura_cadeia.py, etapa E2).
G_MEC = 0.55             # mS/cm² por unidade de `mec`: mesma corrente de antes
                         # em Em = -100 mV
VISTA_DT = 10.0          # ms entre amostras da vista do eletrodo
VISTA_FATOR = 1.0        # fração do tempo de travessia usada como janela
VISTA_MIN = 200.0        # ms: limites da janela de travessia
VISTA_MAX = 6000.0
LAM_ELETRODO = 0.01      # m: alcance do eletrodo de pino (ver potencial_extracelular)

# --- variabilidade biológica (versão 0.4) ------------------------------------
# Na planta real nada se repete: a mesma planta, com o mesmo estímulo, dá
# respostas diferentes (a Libreria tem repetições na mesma planta). Por isso o
# gêmeo é probabilístico em todos os níveis, cada um com sua fonte física:
#   CV_INDIVIDUO  cada planta é um indivíduo: cinéticas, bomba, VP e
#                 recrutamento sorteados em torno do valor da espécie
#                 (lognormal, coeficiente de variação CV);
#   CV_VEL        velocidade de condução do indivíduo (2 a 9 mm/s medidos);
#   CV_ELETRODO   contato do eletrodo (alcance e acoplamento elétrico);
#   CV_TECIDO     cada nó é um pedaço de tecido diferente: densidade de
#                 canais e de bombas varia de nó para nó;
#   CV_ARESTA     a frente não anda igual em todo trecho (feixes, nós do
#                 caule, junções): atraso de cada trecho sorteado;
#   CV_RECRUTA    quanto a frente leva para recrutar cada nó, a cada passagem;
#   RUIDO_MV      flutuação intrínseca da membrana (abertura aleatória de
#                 canais, metabolismo), processo de Ornstein-Uhlenbeck com
#                 constante de tempo TAU_RUIDO;
#   CELULAS       grupos de células que o eletrodo soma em cada nó. Cada
#                 grupo dispara com um atraso próprio dentro da travessia da
#                 frente e contribui com a polaridade +1 ou −1 (orientação e
#                 estado metabólico, que é assimétrico na planta). ASSIMETRIA
#                 é a polaridade média: com 1 todas apontam igual (a média
#                 simples da 0.3); com 0 metade de cada lado e o sinal se
#                 anula. Numa execução a planta pode ter "sorte" de pegar a
#                 maioria no mesmo sentido e dar sinal forte, ou dividida e
#                 dar sinal fraco, como no real.
#   CV_ESTADO     estado da planta naquela execução (hora do dia, água,
#                 recuperação do estímulo anterior, temperatura): os mesmos
#                 parâmetros do indivíduo e a velocidade variam de novo a
#                 cada execução, em torno dos valores do indivíduo;
#   CV_ESTIMULO   intensidade do estímulo (chama encostada mais ou menos
#                 tempo, toque mais ou menos forte);
#   CV_LOCAL      o ponto estimulado muda entre repetições (outra folha):
#                 distância ao eletrodo por execução. Usado por quem monta o
#                 ensaio (validação e gerador), não pela Planta.
#
# Dois níveis de acaso: o do INDIVÍDUO (semente_individuo: parâmetros da
# planta, tecido, trechos do caule) e o de cada EXECUÇÃO (semente: ruído de
# membrana, recrutamento, estado de polarização dos grupos de células). A
# mesma planta rodada várias vezes repete o indivíduo e varia a execução.
# Os valores vêm da calibração probabilística (validacao/calibra_faixa.py).
# variab=None mantém o modelo determinístico da versão 0.3 (testes).
# calibrado (v0.4d, validacao/faixa_v04d/calibrado.json); RUIDO_ALFA e o ruído de
# medida por espécie ficam só na validação, porque imitam o Plant SpikerBox
VARIAB_PADRAO = {"CV_INDIVIDUO": 0.125, "CV_VEL": 0.3, "CV_ELETRODO": 0.3, "CV_TECIDO": 0.075,
                 "CV_ARESTA": 0.25, "CV_RECRUTA": 0.3, "RUIDO_MV": 1.5, "TAU_RUIDO": 150.0,
                 "CELULAS": 8, "ASSIMETRIA": 1.0, "CV_ESTADO": 0.25, "CV_ESTIMULO": 0.3,
                 "CV_LOCAL": 0.4}
VARIA_INDIVIDUO = ("VP_BOMBA", "TAU_VP_SOBE", "TAU_VP_CAI", "TAU_HCA_FECHA",
                   "TAU_N", "TAU_CA", "T_RECRUTA", "G_P", "VISTA_FATOR")
VARIA_TECIDO = ("TAU_HCA_FECHA", "TAU_N", "TAU_CA", "G_P")


def _lognormal(rng, cv, tamanho=None):
    """Fator multiplicativo de média 1 e coeficiente de variação cv."""
    if cv <= 0:
        return 1.0 if tamanho is None else np.ones(tamanho)
    s = math.sqrt(math.log(1.0 + cv * cv))
    return np.exp(rng.normal(-0.5 * s * s, s, tamanho))

# Parâmetros que podem ser próprios de cada espécie (planta.ESPECIES[...]
# ["fisiologia"]). Os valores acima são o padrão; cada Planta guarda a sua
# cópia em `self.prm`, lida na hora de criar a planta. Biológicos: canais,
# bomba de prótons, potencial de variação, recrutamento. Elétricos: alcance do
# eletrodo (LAM_ELETRODO), janela de leitura (VISTA_FATOR) e acoplamento
# elétrico entre células vizinhas (o campo g_acopl da Planta, chave G_ACOPL).
PARAMS_ESPECIE = ("VP_BOMBA", "TAU_VP_SOBE", "TAU_VP_CAI", "TAU_HCA_FECHA",
                  "TAU_HCA_ABRE", "TAU_N", "TAU_CA", "TAU_M", "T_RECRUTA",
                  "RECRUTA_TOTAL", "VISTA_FATOR", "V_VP", "G_P", "LAM_ELETRODO")


def parametros_padrao():
    """Os valores do módulo NESTE instante (a calibração pode alterá-los)."""
    g = globals()
    return {k: g[k] for k in PARAMS_ESPECIE}
TAU_VP_SOBE = 5000.0     # ms, subida do potencial de variação
TAU_VP_CAI = 40000.0     # ms, decaimento do potencial de variação


def _sig(x):
    # expit é a mesma logística, feita em C e sem estouro: dispensa o clip
    # que antes protegia o np.exp (e custava uma chamada a mais por passo)
    return expit(x)


@dataclass
class Ambiente:
    """Condições externas, com valor atual, valor desejado e taxa.

    A planta não responde só ao valor: responde à VARIAÇÃO. Um resfriamento
    rápido dispara potencial de ação (é o estímulo que Sukhov et al. simulam),
    e o acender e apagar da luz produz transitórios. Por isso cada grandeza
    tem um alvo e uma taxa, e o modelo usa a derivada.
    """
    temperatura: float = 22.0
    luz: float = 1.0
    vento: float = 0.0
    umidade: float = 0.6

    alvo_temp: float = 22.0
    alvo_luz: float = 1.0
    alvo_vento: float = 0.0
    alvo_umid: float = 0.6

    taxa_temp: float = 0.5        # °C por segundo
    taxa_luz: float = 0.2         # fração por segundo
    taxa_vento: float = 0.3
    taxa_umid: float = 0.1

    # derivadas do último passo (por segundo)
    d_temp: float = 0.0
    d_luz: float = 0.0

    def atualiza(self, dt_ms):
        """Caminha para os alvos nas taxas pedidas. dt em ms."""
        dt = dt_ms / 1000.0

        def anda(atual, alvo, taxa):
            passo = taxa * dt
            if abs(alvo - atual) <= passo:
                return alvo, (alvo - atual) / max(dt, 1e-9)
            d = taxa if alvo > atual else -taxa
            return atual + d * dt, d

        self.temperatura, self.d_temp = anda(self.temperatura, self.alvo_temp,
                                             self.taxa_temp)
        self.luz, self.d_luz = anda(self.luz, self.alvo_luz, self.taxa_luz)
        self.vento, _ = anda(self.vento, self.alvo_vento, self.taxa_vento)
        self.umidade, _ = anda(self.umidade, self.alvo_umid, self.taxa_umid)
        self.temperatura = min(max(self.temperatura, 0.0), 50.0)
        self.luz = min(max(self.luz, 0.0), 1.0)
        self.vento = min(max(self.vento, 0.0), 1.0)
        self.umidade = min(max(self.umidade, 0.05), 1.0)

    def fator_pump(self):
        """Atividade da H⁺-ATPase.

        Q10 = 3 sobre a temperatura (Sukhov e Vodeneev) e dependência da luz.
        A raiz e os limites evitam que 10 °C a mais levem o repouso a valores
        que a planta não apresenta: na prática a bomba satura.
        """
        q = Q10 ** ((self.temperatura - T_REF) / 10.0)
        return min(max(math.sqrt(q) * (0.82 + 0.18 * self.luz), 0.62), 1.55)


@dataclass
class Planta:
    n: int
    vizinhos: np.ndarray            # (M, 2) pares de segmentos conectados
    pos: np.ndarray                 # (n, 3) posição de cada segmento, metros
    amb: Ambiente = field(default_factory=Ambiente)
    # 0,08 mS/cm²: abaixo do limiar de propagação de propósito (medido: com
    # 0,2 a frente ainda anda sozinha, com 0,1 já não anda). Com 3,0 o AP
    # passava de nó a nó sozinho, o que dava ~1 m/s — cem vezes mais rápido
    # que o medido. Agora o acoplamento só espalha o sinal subliminar para os
    # vizinhos (que é o que o eletrodo de superfície mede) e quem leva a
    # frente é o agendador de `_propaga_frente`.
    g_acopl: float = 0.08
    v_ap: float = V_AP              # m/s, velocidade de condução medida
    jacobi: int = 4                 # varreduras do sistema linear por passo
    # Semente do acaso DA PLANTA (rajadas de vento, disparo por choque frio).
    # Antes estes sorteios usavam o gerador global do NumPy, sem semente: a
    # mesma configuração dava resultados diferentes conforme o que o processo
    # já tinha sorteado antes (TASKS 15.15). Com semente, cada simulação é
    # reproduzível; None = acaso de verdade (uso interativo no app).
    semente: object = None
    # parâmetros próprios da espécie (ver PARAMS_ESPECIE); o que faltar vem
    # do padrão do módulo
    prm: object = None
    # variabilidade biológica: None = determinístico (0.3); True = padrão
    # (VARIAB_PADRAO); dict = os valores dados (o que faltar vem do padrão)
    variab: object = None
    # semente do INDIVÍDUO (parâmetros, tecido, trechos); None = a mesma
    # sorte da execução. Fixá-la e variar `semente` é rodar a mesma planta
    # várias vezes.
    semente_individuo: object = None
    # depuração: lista de nós a acompanhar. Com ela, cada passo guarda em
    # self.dbg as variáveis intermediárias desses nós (canais, Ca²⁺, VP,
    # condutâncias, inibição da bomba, Em). None = desligado, custo zero.
    depura: object = None

    def __post_init__(self):
        n = self.n
        self.rng = np.random.default_rng(self.semente)
        self.rng_ind = (self.rng if self.semente_individuo is None
                        else np.random.default_rng(self.semente_individuo))
        dado = dict(self.prm or {})
        if "G_ACOPL" in dado:
            self.g_acopl = float(dado.pop("G_ACOPL"))
        desconhecido = set(dado) - set(PARAMS_ESPECIE)
        if desconhecido:
            raise ValueError("parâmetros desconhecidos: %s" % sorted(desconhecido))
        self.prm = parametros_padrao()
        self.prm.update(dado)
        if self.variab is True:
            self.variab = dict(VARIAB_PADRAO)
        elif self.variab:
            v = dict(VARIAB_PADRAO)
            v.update(self.variab)
            self.variab = v
        else:
            self.variab = None
        self.individuo = {}
        if self.variab:
            self._sorteia_individuo()
        self.Em = np.full(n, EM_REPOUSO)
        self.ca = np.full(n, CA_REPOUSO)
        self.m = np.zeros(n)
        self.hca = np.ones(n)        # inativação do canal de Ca²⁺ (p_i de Sukhov)
        self.nk = np.zeros(n)
        self.vp = np.zeros(n)        # amplitude já chegada da onda de VP
        self.vp_alvo = np.zeros(n)   # amplitude que ainda vai subir
        self.deriva = np.zeros(n)
        self.i_ext = np.zeros(n)     # corrente injetada (µA/cm²)
        # condutância externa (mS/cm²) puxando o nó para e_ext (mV): ligação
        # com outra planta pelo solo (duas_plantas.py). None = desligada.
        self.g_ext = None
        self.e_ext = None
        self.mec = np.zeros(n)       # despolarização mecânica residual
        self.t = 0.0
        self.vi = self.vizinhos[:, 0].astype(np.int64)
        self.vj = self.vizinhos[:, 1].astype(np.int64)
        self._eventos_vp = []
        self._pendentes = []
        self.registro = []
        self.calor = np.zeros(n)     # dose térmica acumulada (isqueiro)
        self.disparando = np.zeros(n, dtype=bool)
        self.ultimo_disparo = np.full(n, -1e9)
        # Cada onda recebe um número. Um nó só é recrutado uma vez por onda,
        # senão a frente volta pelo caminho que veio e a planta fica
        # disparando para sempre (erro encontrado ao olhar o traço: um pico a
        # cada 14 s, que é o tempo de ida e volta entre dois nós).
        self.onda = np.zeros(n, dtype=np.int64)
        self._prox_onda = 1
        # marcado quando a frente recruta o nó; limpo quando ele dispara.
        # Antes isto era uma janela de 3 s, mas a rampa de recrutamento pode
        # demorar mais que isso: o nó disparava fora da janela, era tomado
        # como estímulo novo, nascia outra onda e a planta disparava uma
        # segunda vez (um segundo pico ~13 s depois, visto na validação).
        self._veio_de_frente = np.zeros(n, dtype=bool)
        self.recruta = np.zeros(n)   # ms restantes de rampa de recrutamento
        # O que o eletrodo enxerga de cada nó. Um nó representa uma faixa de
        # tecido, e a frente leva um tempo para atravessá-la: o eletrodo vê o
        # AP do nó espalhado por esse tempo, como a soma das células da faixa
        # disparando uma depois da outra. Sem isso a frente aparecia como um
        # pente de picos, um por nó (o AP de um nó, ~1 s, é mais curto que o
        # intervalo até o vizinho disparar), e não a onda contínua que um
        # eletrodo de superfície mede num caule. A membrana não é tocada: só a
        # leitura do eletrodo passa por este filtro.
        self.vista = np.zeros(n)
        self._frentes = []           # (chegada, nó a excitar, nº da onda)
        # lista de adjacência e distância entre nós, para a frente caminhar
        self.adj = [[] for _ in range(n)]
        for i, j in zip(self.vi, self.vj):
            d = float(np.linalg.norm(self.pos[i] - self.pos[j]))
            self.adj[i].append((int(j), d))
            self.adj[j].append((int(i), d))
        self.comp_no = np.array([np.mean([d for _, d in a]) if a else 0.01
                                 for a in self.adj])
        # atraso de cada trecho (fator sobre d / v_ap), igual nos dois sentidos
        cv_a = self.variab["CV_ARESTA"] if self.variab else 0.0
        f_ar = _lognormal(self.rng_ind, cv_a, len(self.vi))
        self.adj_fator = [[] for _ in range(n)]
        for k, (i, j) in enumerate(zip(self.vi, self.vj)):
            self.adj_fator[int(i)].append(float(f_ar[k]))
            self.adj_fator[int(j)].append(float(f_ar[k]))
        # rampa de recrutamento: taxa própria de cada nó, sorteada a cada passagem
        self.taxa_recruta = np.full(n, self.prm["RECRUTA_TOTAL"] / self.prm["T_RECRUTA"])
        # flutuação intrínseca da membrana (mV), desligada durante o assentamento
        self.ruido = np.zeros(n)
        self._ruido_ligado = False
        self._refaz_vista()
        # acoplamento aresta por aresta: arrancar uma folha é zerar as arestas
        # que chegam nela, e não mexer no resto da planta
        self.g_ar = np.full(len(self.vi), self.g_acopl)
        self._refaz_grau()
        self.em0 = np.full(n, EM_REPOUSO)
        self.assenta()

    def _sorteia_individuo(self):
        """Faz desta planta um indivíduo: sorteia os parâmetros em torno da espécie.

        Fatores lognormais (média 1): um por planta para cada parâmetro de
        VARIA_INDIVIDUO, para a velocidade de condução e para o contato do
        eletrodo; depois um por nó (tecido) para os canais e a bomba. Os
        fatores da planta ficam em self.individuo, para o registro do ensaio.
        """
        v, rng = self.variab, self.rng_ind
        for k in VARIA_INDIVIDUO:
            f = float(_lognormal(rng, v["CV_INDIVIDUO"]))
            self.prm[k] = self.prm[k] * f
            self.individuo[k] = f
        f = float(_lognormal(rng, v["CV_VEL"]))
        self.v_ap = float(np.clip(self.v_ap * f, 0.0015, 0.03))
        self.individuo["V_AP"] = f
        for k in ("LAM_ELETRODO",):
            f = float(_lognormal(rng, v["CV_ELETRODO"]))
            self.prm[k] = self.prm[k] * f
            self.individuo[k] = f
        f = float(_lognormal(rng, v["CV_ELETRODO"]))
        self.g_acopl = self.g_acopl * f
        self.individuo["G_ACOPL"] = f
        for k in VARIA_TECIDO:
            self.prm[k] = self.prm[k] * _lognormal(rng, v["CV_TECIDO"], self.n)
        # estado desta execução (sorteio da execução, não do indivíduo)
        cv_e = v.get("CV_ESTADO", 0.0)
        if cv_e > 0:
            for k in VARIA_INDIVIDUO:
                f = float(_lognormal(self.rng, cv_e))
                self.prm[k] = self.prm[k] * f
                self.individuo["estado_" + k] = f
            f = float(_lognormal(self.rng, cv_e))
            self.v_ap = float(np.clip(self.v_ap * f, 0.0015, 0.03))
            self.individuo["estado_V_AP"] = f

    def _refaz_vista(self):
        """Janela de cada nó = tempo que a frente leva para cruzá-lo.

        Só uma janela RETANGULAR desse comprimento faz a fileira de APs dos
        nós (todos iguais, espaçados exatamente pelo tempo de travessia) somar
        uma onda contínua no eletrodo; um filtro exponencial deixava uma
        ondulação no período de um nó. Fisicamente é a faixa de tecido do nó
        com as células disparando uma depois da outra durante a travessia.
        Refeita quando a velocidade de condução muda (troca de espécie).
        """
        janela_ms = np.clip(self.prm["VISTA_FATOR"] * self.comp_no / self.v_ap * 1000.0,
                            VISTA_MIN, VISTA_MAX)
        self._vista_L = np.maximum(1, np.round(janela_ms / VISTA_DT)).astype(int)
        self._vista_M = int(self._vista_L.max()) + 1
        self._vista_H = np.zeros((self.n, self._vista_M))
        self._vista_S = np.zeros(self.n)
        self._vista_k = 0
        self._vista_acc = 0.0
        self._v_ap_vista = self.v_ap
        self._idx_n = np.arange(self.n)
        # grupos de células (ver CELULAS): atraso e polaridade de cada grupo,
        # sorteados nesta execução
        K = int(self.variab["CELULAS"]) if self.variab else 0
        if K > 0:
            a = float(self.variab["ASSIMETRIA"])
            self._cel_D = (self.rng.random((self.n, K)) * self._vista_L[:, None]).astype(int)
            pol = np.where(self.rng.random((self.n, K)) < (1.0 + a) / 2.0, 1.0, -1.0)
            # dividido pela média esperada (a): em média, o mesmo sinal da 0.3
            self._cel_C = pol / (K * max(a, 0.05))
        else:
            self._cel_D = self._cel_C = None

    def _refaz_grau(self):
        """Grau de acoplamento e matriz de vizinhança, para o Jacobi.

        A matriz é esparsa e simétrica: A[i, j] = g da aresta (i, j). Montada
        uma vez, cada varredura do Jacobi vira um produto matriz-vetor, em vez
        de dois np.add.at — que era boa parte do custo do passo.
        """
        self.grau = np.zeros(self.n)
        np.add.at(self.grau, self.vi, self.g_ar)
        np.add.at(self.grau, self.vj, self.g_ar)
        lin = np.concatenate([self.vi, self.vj])
        col = np.concatenate([self.vj, self.vi])
        val = np.concatenate([self.g_ar, self.g_ar])
        self._A = sparse.csr_matrix((val, (lin, col)), shape=(self.n, self.n))

    def desliga(self, no):
        """Separa eletricamente um nó do resto (folha arrancada)."""
        self.g_ar[(self.vi == no) | (self.vj == no)] = 0.0
        self._refaz_grau()

    def religa(self, no):
        """Devolve o nó ao circuito (folha que rebrotou)."""
        self.g_ar[(self.vi == no) | (self.vj == no)] = self.g_acopl
        self._refaz_grau()

    def assenta(self, segundos=20.0, dt=2.0):
        """Relaxa até o repouso e guarda esse Em como referência do eletrodo.

        O repouso é resultado do balanço de condutâncias, não um valor imposto;
        sem esta referência o eletrodo mediria um degrau constante que não
        existe.
        """
        for _ in range(int(segundos * 1000 / dt)):
            self.passo(dt)
        self.em0 = self.Em.copy()
        # o repouso é o zero do eletrodo: a janela parte cheia dele
        self._vista_H[:] = self.deriva[:, None]
        self._vista_S = self.deriva * self._vista_L
        self.vista = (self.deriva.copy() if self._cel_C is None
                      else self.deriva * self._cel_C.sum(1))
        self.t = 0.0
        self.registro.clear()
        # a flutuação intrínseca só liga depois: o zero do eletrodo é o repouso
        self._ruido_ligado = bool(self.variab and self.variab["RUIDO_MV"] > 0)

    # ------------------------------------------------------------------
    # estímulos
    # ------------------------------------------------------------------
    def _intensidade(self):
        """Fator de intensidade do estímulo nesta aplicação (CV_ESTIMULO)."""
        if self.variab and self.variab.get("CV_ESTIMULO", 0.0) > 0:
            return float(_lognormal(self.rng, self.variab["CV_ESTIMULO"]))
        return 1.0

    def estimulo_mecanico(self, no, forca=1.0):
        """Toque, dobra, vento forte: canais mecanossensíveis."""
        forca = forca * self._intensidade()
        self.mec[no] += 1.4 * forca
        self.ca[no] += 0.05 * forca
        self.registro.append((self.t / 1000.0, "mecânico", int(no)))

    def estimulo_eletrico(self, no, corrente=25.0, dur_ms=150.0,
                          rotulo="elétrico"):
        """Choque elétrico: corrente injetada por tempo definido."""
        self.i_ext[no] += corrente
        self._pendentes.append((self.t + dur_ms, int(no), corrente))
        self.registro.append((self.t / 1000.0, rotulo, int(no)))

    def estimulo_termico(self, no, delta=25.0):
        """Chama ou calor local: dispara AP e lança a onda de VP."""
        f = self._intensidade()
        delta = delta * f
        self.mec[no] += 1.2 * f
        self.ca[no] += 0.35 * f
        self.lanca_vp(no, amplitude=float(np.clip(delta / 25.0, 0.1, 1.5)))
        self.registro.append((self.t / 1000.0, "térmico", int(no)))

    def corte(self, no):
        """Ferimento: VP forte, sem AP regenerativo garantido."""
        self.lanca_vp(no, amplitude=1.5)
        self.ca[no] += 0.6
        self.registro.append((self.t / 1000.0, "corte", int(no)))

    def sacode(self, forca=1.0):
        """Sacudir a planta inteira: canais mecanossensíveis em todo lugar.

        A deformação é maior na ponta dos ramos que na base, como em qualquer
        haste engastada, então o estímulo é pesado pela altura do segmento.
        """
        alt = self.pos[:, 1]
        w = np.clip(alt / max(alt.max(), 1e-6), 0.0, 1.0)
        # o peso vai de quase nada na base ao valor de um toque na ponta:
        # assim a sacudida dispara os extremos e o sinal desce pela planta,
        # em vez de acender tudo ao mesmo tempo
        self.mec += forca * (0.15 + 0.95 * w)
        self.ca += forca * 0.02 * (0.3 + w)
        self.registro.append((self.t / 1000.0, "sacudida",
                              int(np.argmax(alt))))

    def molha_terra(self, volume=1.0):
        """Regar: onda hidráulica subindo pelo xilema, a partir da base.

        O caminho é o oposto do estímulo foliar: a água entra pela raiz, a
        pressão sobe pelo xilema e o turgor recupera. A resposta elétrica é
        lenta — primeiro uma hiperpolarização de turgor, depois a deriva da
        umidade, que a cadeia de aquisição também sente como menos ruído de
        contato.
        """
        amb = self.amb
        amb.alvo_umid = float(min(1.0, max(amb.umidade, amb.alvo_umid)
                                  + 0.35 * volume))
        amb.taxa_umid = max(amb.taxa_umid, 0.08)
        base = int(np.argmin(self.pos[:, 1]))
        self.mec -= 0.18 * volume          # turgor: hiperpolariza um pouco
        self.lanca_vp(base, amplitude=0.45 * volume, v=0.02, lam=0.5)
        self.registro.append((self.t / 1000.0, "rega", base))
        return base

    def arranca_folha(self, folha, ferida):
        """Arrancar uma folha: ferimento no ramo e folha fora do circuito.

        `ferida` é o nó que fica na planta (o ramo que sustentava a folha); é
        nele que nasce o potencial de variação, porque é ali que o conteúdo
        celular vaza.
        """
        self.lanca_vp(ferida, amplitude=1.8)
        self.ca[ferida] += 0.7
        self.mec[ferida] += 1.6
        self.desliga(folha)
        self.registro.append((self.t / 1000.0, "arranque", int(folha)))

    def perfura(self, no, profundidade=1.0):
        """Agulha: ferimento pontual, menor que um corte.

        Rompe poucas células, então o conteúdo que vaza é pouco: dispara AP
        no ponto e lança um VP de amplitude proporcional à profundidade, bem
        abaixo do que um corte produz.
        """
        self.mec[no] += 1.5 * profundidade
        self.ca[no] += 0.25 * profundidade
        self.lanca_vp(no, amplitude=0.6 * profundidade, lam=0.25)
        self.registro.append((self.t / 1000.0, "perfuração", int(no)))

    def queima(self, no, dt_ms, intensidade=1.0):
        """Chama encostada: aquecimento progressivo enquanto durar.

        Diferente de `estimulo_termico`, que é um evento único: aqui a dose
        acumula enquanto o isqueiro fica no lugar, e cada dose completa lança
        uma nova onda de VP — é o que se vê em ferimento por queimadura, uma
        sequência de ondas, não uma só.
        """
        if self.calor[no] <= 0.0:
            self.registro.append((self.t / 1000.0, "queimadura", int(no)))
            self.mec[no] += 1.0
            self.ca[no] += 0.2
        antes = self.calor[no]
        self.calor[no] = antes + intensidade * dt_ms / 900.0
        self.mec[no] += intensidade * dt_ms * 1.2e-3
        self.ca[no] += intensidade * dt_ms * 1.5e-4
        if int(self.calor[no]) > int(antes):
            self.lanca_vp(no, amplitude=0.9 * intensidade)
        return float(self.calor[no])

    def _propaga_frente(self, dt):
        """Leva a frente do AP de nó em nó na velocidade de condução.

        Quem cruza o limiar agenda os vizinhos para daqui a d/v_ap. Um nó que
        acabou de disparar fica refratário e não é reexcitado, o que impede a
        onda de voltar por onde veio.
        """
        acima = self.Em > LIMIAR_DISPARO
        novos = np.where(acima & ~self.disparando)[0]
        self.disparando = acima
        for i in novos:
            i = int(i)
            if self.t - self.ultimo_disparo[i] < REFRATARIO:
                continue
            self.ultimo_disparo[i] = self.t
            if self._veio_de_frente[i]:
                self._veio_de_frente[i] = False   # herda a onda que o recrutou
            else:
                # Disparou sem a frente ter chegado. Se um vizinho disparou há
                # pouco, foi o acoplamento dele que o empurrou: é o mesmo
                # evento, e herda a onda. Antes nascia uma onda nova, que
                # reexcitava quem já tinha saído do refratário — um trem de
                # picos a cada ~10 s depois de um único toque.
                recente = [(self.ultimo_disparo[j], j) for j, _ in self.adj[i]
                           if self.t - self.ultimo_disparo[j] < 3000.0
                           and self.onda[j] > 0]
                if recente:
                    self.onda[i] = self.onda[max(recente)[1]]
                else:
                    # estímulo externo de verdade: nasce uma onda
                    self.onda[i] = self._prox_onda
                    self._prox_onda += 1
            onda = int(self.onda[i])
            for (j, d), fa in zip(self.adj[i], self.adj_fator[i]):
                if self.onda[j] == onda:
                    continue                      # já foi recrutado por esta onda
                if self.t - self.ultimo_disparo[j] < REFRATARIO:
                    continue
                atraso = d / self.v_ap * 1000.0
                if self.variab:
                    atraso *= fa
                self._frentes.append((self.t + atraso, j, onda))
        if self._frentes:
            pendentes = []
            for chegada, j, onda in self._frentes:
                if chegada > self.t:
                    pendentes.append((chegada, j, onda))
                    continue
                if self.onda[j] == onda:
                    continue
                if self.t - self.ultimo_disparo[j] < REFRATARIO:
                    continue
                # a frente chegou: excita o vizinho acima do limiar
                self.onda[j] = onda
                self._veio_de_frente[j] = True
                if self.variab:
                    dur = self.prm["T_RECRUTA"] * float(
                        _lognormal(self.rng, self.variab["CV_RECRUTA"]))
                    self.recruta[j] = dur
                    self.taxa_recruta[j] = self.prm["RECRUTA_TOTAL"] / dur
                else:
                    self.recruta[j] = self.prm["T_RECRUTA"]
                self.ca[j] += 0.02
            self._frentes = pendentes

    def tempo_ate(self, origem, destino):
        """Quanto a frente do AP demora de um nó ao outro, em segundos.

        Caminho mínimo pelo grafo (a frente anda pelo ramo, não em linha
        reta), dividido pela velocidade de condução.
        """
        import heapq
        dist = {int(origem): 0.0}
        fila = [(0.0, int(origem))]
        while fila:
            d, i = heapq.heappop(fila)
            if i == int(destino):
                return d / self.v_ap
            if d > dist.get(i, 1e18):
                continue
            for j, w in self.adj[i]:
                nd = d + w
                if nd < dist.get(j, 1e18):
                    dist[j] = nd
                    heapq.heappush(fila, (nd, j))
        return float("nan")

    def lanca_vp(self, origem, amplitude=1.0, v=None, lam=0.35):
        """Onda hidráulica do VP: viaja pelo xilema e perde amplitude.

        v em m/s (mm/s a cm/s na literatura), lam = constante de decaimento (m).
        """
        if v is None:
            # a onda é hidráulica: em ar seco a planta transpira mais, a
            # tensão no xilema sobe e a onda viaja um pouco mais rápido.
            # A escala vem da faixa medida de 2 a 9 mm/s (Madariaga et al.,
            # 2024): o VP fica na parte lenta dessa faixa.
            v = self.prm["V_VP"] * (1.25 - 0.4 * self.amb.umidade)
        d = np.linalg.norm(self.pos - self.pos[origem], axis=1)
        chegada = self.t + (d / v) * 1000.0
        amp = amplitude * np.exp(-d / lam)
        for no in np.where(amp > 0.03)[0]:
            self._eventos_vp.append((float(chegada[no]), int(no), float(amp[no])))
        self._eventos_vp.sort(key=lambda e: e[0])

    # ------------------------------------------------------------------
    def passo(self, dt=1.0):
        """Avança dt milissegundos."""
        self.amb.atualiza(dt)
        self._responde_ao_ambiente(dt)
        Em = self.Em

        # --- cinética dos canais ---------------------------------------
        m_inf = _sig((Em + 100.0) / 10.0)          # Ca²⁺, por voltagem
        self.m += (m_inf - self.m) * (dt / self.prm["TAU_M"])
        # inativação do canal de Ca²⁺: fecha despolarizado, recupera no repouso.
        # Sem ela o Ca²⁺ entra sem parar e o AP vira um platô que não termina.
        h_inf = _sig(-(Em + 125.0) / 7.0)
        tau_h = np.where(h_inf < self.hca, self.prm["TAU_HCA_FECHA"], self.prm["TAU_HCA_ABRE"])
        self.hca += (h_inf - self.hca) * (dt / tau_h)
        n_inf = _sig((Em + 55.0) / 15.0)           # K⁺, por voltagem
        self.nk += (n_inf - self.nk) * (dt / self.prm["TAU_N"])

        # o VP soma-se ao Ca²⁺ efetivo: a onda traz sinal químico e hidráulico
        ca_ef = self.ca + 0.9 * self.vp
        p_cl = _sig((ca_ef - CA_MEIA_CL) / 0.12)   # Cl⁻, aberto pelo Ca²⁺
        # o Ca²⁺ inibe a bomba; a onda de VP também a inibe, e é isso que dá
        # ao potencial de variação a despolarização lenta e duradoura
        inib = 1.0 / ((1.0 + (ca_ef / CA_MEIA_PUMP) ** 2)
                      * (1.0 + self.prm["VP_BOMBA"] * self.vp))

        # --- condutâncias ----------------------------------------------
        g_k = G_K * self.nk ** 4 + G_K0
        g_ca = G_CA * self.m ** 3 * self.hca
        g_cl = G_CL * p_cl
        bomba = self.amb.fator_pump()               # uma vez por passo
        g_p = self.prm["G_P"] * bomba * inib
        g_l = G_L

        # canais mecanossensíveis: condutância com reversão E_MEC (a parte
        # positiva de `mec`); a parte negativa (turgor, hiperpolariza) segue
        # como corrente
        g_mec = G_MEC * np.maximum(self.mec, 0.0)
        soma_gE = (g_k * E_K + g_ca * E_CA + g_cl * E_CL + g_p * E_P + g_l * E_L
                   + g_mec * E_MEC + self.i_ext + 55.0 * np.minimum(self.mec, 0.0))
        soma_g = g_k + g_ca + g_cl + g_p + g_l + g_mec
        if self.g_ext is not None:
            soma_gE = soma_gE + self.g_ext * self.e_ext
            soma_g = soma_g + self.g_ext
        if self._ruido_ligado:
            # Ornstein-Uhlenbeck: desvio de RUIDO_MV no potencial de cada nó
            tau = self.variab["TAU_RUIDO"]
            self.ruido += (-self.ruido * (dt / tau)
                           + self.variab["RUIDO_MV"] * math.sqrt(2.0 * dt / tau)
                           * self.rng.standard_normal(self.n))
            soma_gE = soma_gE + soma_g * self.ruido

        # --- equação estacionária com acoplamento (Sukhov, Eq. 4) -------
        den = soma_g + self.grau
        A = self._A
        for _ in range(self.jacobi):
            novo = (soma_gE + A.dot(Em)) / den
            Em += 0.7 * (novo - Em)                # sub-relaxação: estabilidade
        np.clip(Em, -260.0, 80.0, out=Em)
        if self.depura is not None:                # linhas de depuração
            q = self.depura
            self.dbg = {"t_ms": self.t, "Em": Em[q].copy(), "m": self.m[q].copy(),
                        "hca": self.hca[q].copy(), "nk": self.nk[q].copy(),
                        "ca": self.ca[q].copy(), "vp": self.vp[q].copy(),
                        "mec": self.mec[q].copy(), "p_cl": p_cl[q].copy(),
                        "inib_bomba": inib[q].copy(), "g_k": g_k[q].copy(),
                        "g_ca": g_ca[q].copy(), "g_cl": g_cl[q].copy(),
                        "g_p": g_p[q].copy(), "recruta": self.recruta[q].copy()}

        # --- Ca²⁺ citosólico -------------------------------------------
        i_ca = g_ca * (Em - E_CA)                  # negativa = influxo
        # a escala do influxo vem da razão superfície/volume da célula; com
        # valor alto demais o Ca²⁺ satura, mantém o Cl⁻ aberto e a bomba
        # inibida, e a célula trava despolarizada (erro encontrado no teste)
        self.ca += dt * (-1.5e-5 * np.minimum(i_ca, 0.0)
                         - (self.ca - CA_REPOUSO) / self.prm["TAU_CA"]
                         * bomba)
        np.clip(self.ca, CA_REPOUSO, 15.0, out=self.ca)

        # --- potencial de variação --------------------------------------
        while self._eventos_vp and self._eventos_vp[0][0] <= self.t:
            _, no, amp = self._eventos_vp.pop(0)
            self.vp_alvo[no] += amp
        self.vp += (self.vp_alvo - self.vp) * (dt / self.prm["TAU_VP_SOBE"])
        f_vp = math.exp(-dt / self.prm["TAU_VP_CAI"])
        self.vp_alvo *= f_vp
        self.vp *= f_vp

        # --- frente do AP caminha na velocidade de condução --------------
        self._propaga_frente(dt)

        # --- rampa de recrutamento dos nós alcançados pela frente ---------
        em_rampa = self.recruta > 0.0
        if em_rampa.any():
            if self.variab:
                self.mec[em_rampa] += self.taxa_recruta[em_rampa] * dt
            else:
                self.mec[em_rampa] += self.prm["RECRUTA_TOTAL"] * dt / self.prm["T_RECRUTA"]
            self.recruta[em_rampa] -= dt
            # tudo ou nada: se a rampa acabou e o nó ainda não disparou, a
            # frente continua despolarizando (os vizinhos já disparados seguem
            # injetando corrente), até o dobro do total. Sem isso, com
            # acoplamento alto (o nó drena para os vizinhos) o nó parava logo
            # abaixo do limiar e a frente morria (Mimosa da 0.3: −44 mV).
            fim = em_rampa & (self.recruta <= 0.0) & self._veio_de_frente
            if fim.any():
                ext = fim & (self.mec < 2.0 * self.prm["RECRUTA_TOTAL"])
                self.recruta[ext] = 0.5 * self.prm["T_RECRUTA"]

        # --- o que o eletrodo vê: média de cada nó na janela de travessia,
        #     amostrada a cada VISTA_DT (independe do passo de integração) ---
        if self.v_ap != self._v_ap_vista:
            self._refaz_vista()                    # trocou de espécie
        self._vista_acc += dt
        while self._vista_acc >= VISTA_DT:
            self._vista_acc -= VISTA_DT
            x = (self.Em - self.em0) + self.deriva
            M, k = self._vista_M, self._vista_k
            if self._cel_C is None:
                sai = self._vista_H[self._idx_n, (k - self._vista_L) % M]
                self._vista_S += x - sai
                self._vista_H[:, k % M] = x
                self.vista = self._vista_S / self._vista_L
            else:
                self._vista_H[:, k % M] = x
                h = self._vista_H[self._idx_n[:, None], (k - self._cel_D) % M]
                self.vista = np.sum(self._cel_C * h, axis=1)
            self._vista_k = k + 1

        # --- estímulo mecânico decai ------------------------------------
        # Menos nos nós em rampa de recrutamento: ali o AP já foi decidido
        # (tudo ou nada) e a rampa só dá o ritmo da subida. Antes a rampa
        # vazava junto: com T_RECRUTA longo o `mec` estabilizava em
        # taxa × 400 ms, abaixo do limiar, e a frente morria no primeiro nó
        # (a Mimosa da 0.3, com 1800 ms, quase não propagava).
        f_mec = math.exp(-dt / 400.0)
        if em_rampa.any():
            self.mec[~em_rampa] *= f_mec
        else:
            self.mec *= f_mec

        # --- vento: micro-estímulos aleatórios --------------------------
        if self.amb.vento > 0:
            k = self.rng.random(self.n) < self.amb.vento * dt * 3e-6
            self.mec += k * (1.1 * self.amb.vento)

        # --- deriva lenta (potencial de sistema / metabolismo) ----------
        alvo = 7.0 * (self.amb.luz - 0.5) + 0.4 * (self.amb.temperatura - T_REF)
        self.deriva += (alvo - self.deriva) * (dt / 60000.0)

        # --- encerra estímulos elétricos --------------------------------
        if self._pendentes:
            vivos = []
            for t_fim, no, corr in self._pendentes:
                if self.t >= t_fim:
                    self.i_ext[no] -= corr
                else:
                    vivos.append((t_fim, no, corr))
            self._pendentes = vivos

        self.t += dt

    # ------------------------------------------------------------------
    def _responde_ao_ambiente(self, dt):
        """Resposta à VARIAÇÃO das condições, não ao valor absoluto.

        resfriamento  um resfriamento rápido despolariza e pode disparar AP:
                      é o estímulo de choque frio simulado por Sukhov et al.
        aquecimento   mais lento para excitar, mas acelera a bomba (Q10)
        luz           acender ou apagar produz transitório; a luz mantida só
                      desloca a linha de base pela atividade da H⁺-ATPase
        umidade       ar seco fecha estômatos e aumenta a impedância de
                      contato; aqui entra como deriva lenta e, na aquisição,
                      como mais ruído
        """
        amb = self.amb
        # choque frio: a resposta cresce com a taxa de queda
        if amb.d_temp < -0.08:
            intens = min(1.0, (-amb.d_temp - 0.08) / 0.6)
            self.mec += intens * 0.055 * (dt / 1.0) * 0.1
            if intens > 0.45 and self.rng.random() < intens * dt * 2e-4:
                no = int(self.rng.integers(self.n))
                self.estimulo_mecanico(no, forca=0.9)
                self.registro.append((self.t / 1000.0, "frio", no))
        elif amb.d_temp > 0.25:
            self.mec += 0.012 * min(1.0, amb.d_temp / 2.0) * (dt / 10.0)
        # transitório de luz: acender despolariza, apagar hiperpolariza
        if abs(amb.d_luz) > 0.02:
            self.mec += np.sign(amb.d_luz) * min(abs(amb.d_luz), 1.0) * 0.02 * (dt / 10.0)
        # ar seco: deriva lenta para o lado despolarizado
        self.deriva += ((1.0 - amb.umidade) * 4.0 - self.deriva) * (dt / 90000.0)

    def potencial_extracelular(self, no, k_e=0.092, lam=None):
        """Tensão (mV) que um eletrodo de superfície vê no segmento `no`.

        O eletrodo mede uma fração do potencial de membrana (k_e), somando a
        contribuição dos segmentos vizinhos com peso que cai com a distância
        (lam). É isso que faz um ramo adjacente dar sinal menor que o tocado.

        lam = 1 cm é o alcance de um eletrodo de pino encostado no caule,
        como o do Plant SpikerBox. Quem fixa esse número é a própria medida:
        a largura mediana do pico nas gravações reais é 2,4 s, e a 5 mm/s a
        frente percorre ~1 cm nesse tempo. Com 4 cm (o valor de antes, que só
        funcionava no grafo grosso, onde o eletrodo via praticamente um nó) o
        eletrodo enxergava a onda por ~16 s e o pico saía largo demais.
        k_e foi reajustado junto, para o AP no eletrodo continuar nos 8 mV do
        sinal sintético do Capítulo 3.
        """
        if lam is None:
            lam = self.prm["LAM_ELETRODO"]
        chave = (int(no), float(lam))
        cache = self.__dict__.setdefault("_pesos", {})
        peso = cache.get(chave)
        if peso is None:
            d = np.linalg.norm(self.pos - self.pos[no], axis=1)
            peso = np.exp(-d / lam)
            peso = peso / max(float(peso.sum()), 1e-9)   # já normalizado
            cache[chave] = peso
        return float(k_e * peso.dot(self.vista))

    def campo_extracelular(self, k_e=0.092):
        """Versão vetorizada, para depurar ou desenhar mapas."""
        return k_e * self.vista

    def instantaneo(self):
        """Ativação por segmento, de 0 a 1, para colorir a planta."""
        return np.clip((self.Em - self.em0) / 150.0, 0.0, 1.0)
