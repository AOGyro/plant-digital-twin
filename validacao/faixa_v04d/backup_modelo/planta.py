"""
Planta procedural: um L-system gera ao mesmo tempo o desenho 3D e o grafo
elétrico por onde o sinal caminha.

Cada segmento de ramo vira:
  * um tronco de cone na malha 3D (o que se vê);
  * um nó no grafo de `fisiologia.Planta` (o que conduz o sinal).

As folhas são presas às pontas e aos nós laterais. Uma folha é um nó como
outro qualquer, com uma diferença: a distância elétrica até o ramo é maior,
o que faz o sinal medido numa folha ser menor que no ramo que a sustenta.

Nada aqui depende de OpenGL: a saída são vetores NumPy. Quem desenha é
`render.py`.
"""
from dataclasses import dataclass, field
import numpy as np


@dataclass
class Segmento:
    ini: np.ndarray
    fim: np.ndarray
    raio_ini: float
    raio_fim: float
    pai: int
    ordem: int          # 0 = caule principal, 1 = ramo, 2 = sub-ramo...
    folha: bool = False


@dataclass
class Arvore:
    segmentos: list = field(default_factory=list)

    # --- grafo elétrico ------------------------------------------------
    def grafo(self):
        """Pares (i, j) de segmentos conectados, para a fisiologia."""
        pares = [(s.pai, i) for i, s in enumerate(self.segmentos) if s.pai >= 0]
        return np.array(pares, dtype=np.int64) if pares else np.zeros((0, 2), np.int64)

    def centros(self):
        return np.array([(s.ini + s.fim) / 2 for s in self.segmentos])

    def comprimentos(self):
        return np.array([np.linalg.norm(s.fim - s.ini) for s in self.segmentos])

    def eh_folha(self):
        return np.array([s.folha for s in self.segmentos], dtype=bool)

    def ordens(self):
        return np.array([s.ordem for s in self.segmentos], dtype=np.int32)

    # --- grafo fino, para a fisiologia ---------------------------------
    def grafo_fino(self, passo_max=0.01):
        """Subdivide cada segmento em nós de no máximo `passo_max` metros.

        A malha 3D continua com um segmento por ramo; só a fisiologia precisa
        de resolução fina. Com segmentos de 5 a 11 cm — maiores que o alcance
        de 4 cm do eletrodo — o nó estimulado acendia inteiro de uma vez e o
        nó sob o eletrodo, varrido pela frente em ~20 s, nunca aparecia
        inteiro: o traço mostrava um pico grande no instante do estímulo e
        uma escada de degraus depois. Com nós de 1 cm a travessia de um nó
        (~2 s a 5 mm/s) fica da ordem da largura do AP, e a frente passa a
        ser contínua para o eletrodo.

        Devolve (vizinhos, pos, mapa), onde mapa[k] é o segmento de origem do
        nó fino k. O nó fino 0 de cada segmento fica na base dele (s.ini) e o
        último perto da ponta; o primeiro nó liga ao último nó do pai.
        """
        pos, mapa, viz = [], [], []
        ultimo = {}                       # segmento -> nó fino da ponta
        for i, s in enumerate(self.segmentos):
            comp = float(np.linalg.norm(s.fim - s.ini))
            k = max(1, int(np.ceil(comp / passo_max)))
            primeiro = len(pos)
            for q in range(k):
                f = (q + 0.5) / k         # centro de cada pedaço
                pos.append(s.ini + (s.fim - s.ini) * f)
                mapa.append(i)
                if q > 0:
                    viz.append((primeiro + q - 1, primeiro + q))
            ultimo[i] = primeiro + k - 1
            if s.pai >= 0:
                viz.append((ultimo[s.pai], primeiro))
        return (np.array(viz, dtype=np.int64).reshape(-1, 2),
                np.array(pos), np.array(mapa, dtype=np.int64))


# ---------------------------------------------------------------------------
# Espécies disponíveis no menu
# ---------------------------------------------------------------------------
# A geometria é aproximada (porte e ramificação). A velocidade de condução,
# quando medida, vem de MADARIAGA et al. (2024): tomate ~9 mm/s com chama,
# mimosa ~8 mm/s ao toque, orvalhinha 3,2 mm/s. Para as demais fica 5 mm/s,
# o meio da faixa de 2 a 9 mm/s relatada no mesmo artigo.
# "fisiologia": parâmetros próprios da espécie (biológicos e elétricos; ver
# fisiologia.PARAMS_ESPECIE), calibrados contra as gravações reais por
# validacao/calibra_spearman.py. Vazio = padrão do módulo.
ESPECIES = [
    {"nome": "Ocimum (manjericão)", "v_ap": 0.005,
     "geo": {"altura": 0.35, "profundidade": 4, "segs_por_ramo": 6},
     "fisiologia": {"G_ACOPL": 0.12, "LAM_ELETRODO": 0.01, "TAU_CA": 900.0,
                    "TAU_HCA_FECHA": 3000.0, "TAU_N": 2375.0,
                    "TAU_VP_CAI": 40000.0, "TAU_VP_SOBE": 2000.0,
                    "T_RECRUTA": 3000.0, "VISTA_FATOR": 0.4225, "VP_BOMBA": 1.3}},
    {"nome": "Mentha (hortelã)", "v_ap": 0.005,
     "geo": {"altura": 0.28, "profundidade": 3, "segs_por_ramo": 6},
     "fisiologia": {"G_ACOPL": 0.2, "LAM_ELETRODO": 0.01, "TAU_CA": 900.0,
                    "TAU_HCA_FECHA": 2000.0, "TAU_N": 380.0, "TAU_VP_CAI": 40000.0,
                    "TAU_VP_SOBE": 2000.0, "T_RECRUTA": 1200.0, "VISTA_FATOR": 1.0,
                    "VP_BOMBA": 0.8}},
    {"nome": "Solanum (tomate)", "v_ap": 0.009,
     "geo": {"altura": 0.60, "profundidade": 5, "segs_por_ramo": 5},
     "fisiologia": {"G_ACOPL": 0.12, "LAM_ELETRODO": 0.01, "TAU_CA": 2250.0,
                    "TAU_HCA_FECHA": 800.0, "TAU_N": 380.0, "TAU_VP_CAI": 100000.0,
                    "TAU_VP_SOBE": 5000.0, "T_RECRUTA": 1800.0,
                    "VISTA_FATOR": 0.24, "VP_BOMBA": 1.8}},
    {"nome": "Mimosa pudica", "v_ap": 0.008,
     "geo": {"altura": 0.35, "profundidade": 4, "segs_por_ramo": 5},
     "fisiologia": {"G_ACOPL": 0.2, "LAM_ELETRODO": 0.0026, "TAU_CA": 234.0,
                    "TAU_HCA_FECHA": 800.0, "TAU_N": 950.0, "TAU_VP_CAI": 100000.0,
                    "TAU_VP_SOBE": 5000.0, "T_RECRUTA": 1800.0, "VISTA_FATOR": 0.4,
                    "VP_BOMBA": 2.0}},
    {"nome": "Drosera (orvalhinha)", "v_ap": 0.0032,
     # roseta basal rente ao chão + haste floral de 14 cm (ver gera_roseta)
     "geo": {"altura": 0.14, "profundidade": 2, "segs_por_ramo": 5,
             "forma": "roseta"},
     "fisiologia": {"G_ACOPL": 0.08, "LAM_ELETRODO": 0.025, "TAU_CA": 900.0,
                    "TAU_HCA_FECHA": 2000.0, "TAU_N": 950.0, "TAU_VP_CAI": 24000.0,
                    "TAU_VP_SOBE": 5000.0, "T_RECRUTA": 780.0, "VISTA_FATOR": 0.65,
                    "VP_BOMBA": 1.2}},
]


def _base_ortonormal(d):
    d = d / (np.linalg.norm(d) + 1e-12)
    a = np.array([0.0, 0.0, 1.0]) if abs(d[1]) > 0.9 else np.array([0.0, 1.0, 0.0])
    u = np.cross(d, a)
    u /= np.linalg.norm(u) + 1e-12
    v = np.cross(d, u)
    return u, v


def gera_roseta(semente=7, altura=0.14, n_folhas=(8, 14), raio=0.045,
                segs_por_ramo=5, **_):
    """Planta em roseta, como a orvalhinha (Drosera).

    Uma coroa curta rente ao chão; dela saem, em círculo, folhas com pecíolo
    fino quase deitado e a lâmina na ponta (a "colher" com os tentáculos), e
    uma haste floral fina e vertical de `altura` metros. É a forma real da
    planta: não há caule ramificado. O eletrodo, como nas outras espécies,
    fica no nó mais baixo que não é folha — a coroa.
    """
    rng = np.random.default_rng(semente)
    arv = Arvore()
    # coroa: dois segmentos curtos, quase verticais
    p = np.zeros(3)
    ult = -1
    for k in range(2):
        fim = p + np.array([0.0, 0.006, 0.0])
        arv.segmentos.append(Segmento(p.copy(), fim, 0.006, 0.005, ult, 0))
        ult = len(arv.segmentos) - 1
        p = fim
    coroa = ult
    # folhas em roseta, ângulos espaçados com um pouco de acaso
    n = int(rng.integers(n_folhas[0], n_folhas[1] + 1))
    giro = rng.uniform(0, 2 * np.pi)
    for i in range(n):
        ang = giro + 2 * np.pi * i / n + rng.normal(0, 0.12)
        horiz = np.array([np.cos(ang), 0.0, np.sin(ang)])
        incl = np.radians(rng.uniform(8, 25))         # pecíolo quase deitado
        d = horiz * np.cos(incl) + np.array([0, 1.0, 0]) * np.sin(incl)
        comp = raio * rng.uniform(0.75, 1.15)
        q, anterior = p.copy(), coroa
        for k in range(2):                            # pecíolo em dois trechos
            fim = q + d * comp / 2
            arv.segmentos.append(Segmento(q.copy(), fim, 0.0012, 0.0010,
                                          anterior, 1))
            anterior = len(arv.segmentos) - 1
            q = fim
            d = d + np.array([0, -0.08, 0]) + rng.normal(0, 0.03, 3)
            d /= np.linalg.norm(d)
        lam = rng.uniform(0.010, 0.016)               # lâmina em colher
        arv.segmentos.append(Segmento(q.copy(), q + d * lam, 0.004, 0.0025,
                                      anterior, 2, folha=True))
    # haste floral: fina, vertical, curvando um pouco
    d = np.array([0.0, 1.0, 0.0])
    q, anterior = p.copy(), coroa
    passo = altura / segs_por_ramo
    for k in range(segs_por_ramo):
        d = d + rng.normal(0, 0.04, 3)
        d /= np.linalg.norm(d)
        fim = q + d * passo
        arv.segmentos.append(Segmento(q.copy(), fim, 0.0011, 0.0008, anterior, 1))
        anterior = len(arv.segmentos) - 1
        q = fim
    return arv


def gera(semente=7, altura=0.95, ramos_por_no=2, profundidade=4,
         segs_por_ramo=5, folhas=True, forma="arvore", **extra):
    """Gera a árvore.

    altura: comprimento do caule principal em metros (a planta toda fica em
    torno de 1 m, que é a escala da bancada descrita na monografia).
    forma: "arvore" (caule ramificado) ou "roseta" (ver gera_roseta).
    """
    if forma == "roseta":
        return gera_roseta(semente=semente, altura=altura,
                           segs_por_ramo=segs_por_ramo, **extra)
    rng = np.random.default_rng(semente)
    arv = Arvore()

    def cresce(ini, direcao, comprimento, raio, ordem, pai):
        passo = comprimento / segs_por_ramo
        p = ini.copy()
        d = direcao / np.linalg.norm(direcao)
        ult = pai
        for k in range(segs_por_ramo):
            # curvatura: o ramo vai cedendo à gravidade conforme afina
            d = d + np.array([0.0, -0.035 * ordem, 0.0]) + rng.normal(0, 0.05, 3)
            d /= np.linalg.norm(d)
            fim = p + d * passo
            r0 = raio * (1 - k / (segs_por_ramo + 1))
            r1 = raio * (1 - (k + 1) / (segs_por_ramo + 1))
            arv.segmentos.append(Segmento(p.copy(), fim.copy(), r0, r1, ult, ordem))
            ult = len(arv.segmentos) - 1
            p = fim
            # folhas saem dos nós laterais, não só da ponta
            if folhas and ordem >= 2 and k >= 1 and rng.random() < 0.55:
                _folha(arv, p, d, rng, ult, ordem)
        if ordem < profundidade:
            u, v = _base_ortonormal(d)
            for b in range(ramos_por_no):
                ang = 2 * np.pi * (b / ramos_por_no) + rng.normal(0, 0.4)
                abert = np.radians(rng.uniform(28, 55))
                nd = (d * np.cos(abert)
                      + (u * np.cos(ang) + v * np.sin(ang)) * np.sin(abert))
                cresce(p, nd, comprimento * rng.uniform(0.55, 0.72),
                       raio * 0.62, ordem + 1, ult)
        elif folhas:
            _folha(arv, p, d, rng, ult, ordem)

    cresce(np.zeros(3), np.array([0.0, 1.0, 0.0]), altura, 0.012, 0, -1)
    return arv


def _folha(arv, p, d, rng, pai, ordem):
    """Uma folha: um segmento curto e largo, marcado como folha."""
    u, v = _base_ortonormal(d)
    ang = rng.uniform(0, 2 * np.pi)
    lado = u * np.cos(ang) + v * np.sin(ang)
    dire = (d * 0.45 + lado * 0.85)
    dire /= np.linalg.norm(dire)
    comp = rng.uniform(0.05, 0.09)
    fim = p + dire * comp
    arv.segmentos.append(Segmento(p.copy(), fim, 0.004, 0.0012, pai, ordem + 1,
                                  folha=True))


# ======================================================================
# malha para o OpenGL
# ======================================================================
def malha(arv, lados=7):
    """Gera (vertices, indices) da planta.

    Cada vértice: posição (3), normal (3), id do segmento (1), base do
    segmento (3). O id permite ao shader colorir o segmento conforme a
    ativação elétrica; a base é o pivô das animações (balanço da sacudida,
    queda da folha arrancada, rebrota) e dá a altura usada como peso.
    Folhas viram lâminas (dois triângulos), ramos viram troncos de cone.
    """
    V, I = [], []
    for s_id, s in enumerate(arv.segmentos):
        eixo = s.fim - s.ini
        h = np.linalg.norm(eixo)
        if h < 1e-6:
            continue
        d = eixo / h
        u, v = _base_ortonormal(d)
        base = len(V)
        if s.folha:
            larg = max(h * 0.42, 0.012)
            n = np.cross(d, u)
            n /= np.linalg.norm(n) + 1e-12
            meio = s.ini + eixo * 0.45
            quad = [s.ini, meio + u * larg, s.fim, meio - u * larg]
            for q in quad:
                V.append((*q, *n, s_id, *s.ini))
            I += [base, base + 1, base + 2, base, base + 2, base + 3]
        else:
            for k in range(lados):
                a = 2 * np.pi * k / lados
                radial = u * np.cos(a) + v * np.sin(a)
                V.append((*(s.ini + radial * s.raio_ini), *radial, s_id, *s.ini))
                V.append((*(s.fim + radial * s.raio_fim), *radial, s_id, *s.ini))
            for k in range(lados):
                a0 = base + 2 * k
                a1 = base + 2 * ((k + 1) % lados)
                I += [a0, a0 + 1, a1 + 1, a0, a1 + 1, a1]
    return (np.array(V, dtype="f4").reshape(-1, 10),
            np.array(I, dtype="i4"))


def vaso(raio=0.09, altura=0.12, lados=20):
    """Vaso simples, só para dar escala à cena. id de segmento = -1."""
    V, I = [], []
    for k in range(lados):
        a = 2 * np.pi * k / lados
        r = np.array([np.cos(a), 0.0, np.sin(a)])
        V.append((*(r * raio * 0.78 - np.array([0, altura, 0])), *r, -1.0, 0, 0, 0))
        V.append((*(r * raio), *r, -1.0, 0, 0, 0))
    for k in range(lados):
        a0, a1 = 2 * k, 2 * ((k + 1) % lados)
        I += [a0, a0 + 1, a1 + 1, a0, a1 + 1, a1]
    centro = len(V)
    V.append((0.0, -altura, 0.0, 0.0, -1.0, 0.0, -1.0, 0.0, 0.0, 0.0))
    for k in range(lados):
        I += [centro, 2 * k, 2 * ((k + 1) % lados)]
    return (np.array(V, dtype="f4").reshape(-1, 10), np.array(I, dtype="i4"))


# ======================================================================
def altura(arv):
    """Altura da planta em metros (peso do balanço no vertex shader)."""
    return float(max((max(s.ini[1], s.fim[1]) for s in arv.segmentos),
                     default=1.0))


def raio_segmento(origem, direcao, arv, max_dist=6.0, ignorar=None):
    """Qual segmento o mouse está apontando.

    `ignorar` é o conjunto de segmentos invisíveis no momento.

    Distância ponto-reta entre o raio da câmera e o eixo de cada segmento;
    aceita se passar dentro do raio do segmento (com folga para a folha).
    Retorna (id, ponto_no_segmento) ou (None, None).
    """
    melhor, melhor_t, melhor_p = None, max_dist, None
    for i, s in enumerate(arv.segmentos):
        if ignorar is not None and i in ignorar:
            continue        # folha arrancada: não está mais lá para ser clicada
        ab = s.fim - s.ini
        ao = s.ini - origem
        d1d2 = np.dot(direcao, ab)
        den = np.dot(ab, ab) * 1.0 - d1d2 * d1d2
        if abs(den) < 1e-12:
            continue
        t_seg = (np.dot(ao, ab) * 1.0 - np.dot(ao, direcao) * d1d2) / -den
        t_seg = float(np.clip(t_seg, 0.0, 1.0))
        ponto = s.ini + ab * t_seg
        t_ray = float(np.dot(ponto - origem, direcao))
        if t_ray <= 0.05 or t_ray >= melhor_t:
            continue
        perto = origem + direcao * t_ray
        dist = np.linalg.norm(perto - ponto)
        tol = (max(s.raio_ini, s.raio_fim) + (0.025 if s.folha else 0.004))
        if dist <= tol:
            melhor, melhor_t, melhor_p = i, t_ray, ponto
    return melhor, melhor_p
