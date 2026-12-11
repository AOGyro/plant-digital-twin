"""
Visual próprio de cada espécie do menu (planta.ESPECIES).

Só desenho. Este módulo LÊ a árvore de `planta.gera(...)` e monta a malha 3D
com a aparência da espécie; não altera nenhum segmento, pai, posição,
comprimento ou raio que a fisiologia usa (testa_geometria_fisica.py confere
isso bit a bit). Cada pedaço de malha carrega o id do segmento físico que
representa, então o sinal elétrico, o isqueiro, o taser, a seleção e a folha
arrancada continuam acendendo/animando a parte certa.

O que é "decoração" (não existe no grafo elétrico) leva o id do segmento mais
próximo que o sustenta: a folha oposta do manjericão e da hortelã (o L-system
gera folhas isoladas; o par oposto acende junto com a folha física), as
flores, os espinhos da mimosa e os pelos do tomate. Decoração não é
clicável. (Na orvalhinha não há mais decoração na roseta: desde 2026-11-12 a
roseta é a geometria física, ver planta.gera_roseta.)

Referências visuais consultadas (nov/2026)
------------------------------------------
* Ocimum basilicum (manjericão): caule quadrado (família Lamiaceae), folhas
  opostas, ovais, lisas e brilhantes, que tendem a "fazer concha"; flores
  pequenas e brancas em espiga terminal.
  https://en.wikipedia.org/wiki/Ocimum_basilicum
* Mentha (hortelã): caule ereto e quadrado, folhas opostas, oblongas a
  lanceoladas, margem serrilhada, muitas vezes pilosas; variedades crespas
  (var. crispa) com folha enrugada; espigas finas de flores rosadas/lilás;
  hortelã-pimenta com nervuras e, em cultivares, caule avermelhados.
  https://en.wikipedia.org/wiki/Mentha
  https://en.wikipedia.org/wiki/Mentha_spicata
  https://en.wikipedia.org/wiki/Peppermint
* Solanum lycopersicum (tomate): folha composta imparipinada de 10–25 cm com
  5 a 9 folíolos serrilhados, folíolos intercalares menores entre os pares,
  folhas alternas; caule e folhas densamente glandular-pilosos; flores
  amarelas de cinco lobos pontudos em cimeiras de 3 a 12.
  https://en.wikipedia.org/wiki/Tomato
  https://pubs.ext.vt.edu/SPES/spes-508/spes-508.html
* Mimosa pudica (dormideira): caule fino, ramificado, com acúleos (espinhos
  finos); folha bipinada com 1 ou 2 pares de pinas e 10 a 26 folíolos por
  pina; pecíolo também com acúleos; cabeças florais globosas rosa-lilás de
  8–10 mm. Ao toque, o potencial de ação vai do pulvino do folíolo aos
  pulvinos dos demais folíolos e pelo pecíolo até o pulvino da base, que
  deixa a folha cair; reabre em dezenas de minutos (15–30 min nas fontes
  enciclopédicas; de segundos a dezenas de minutos em Am. Nat. 2011).
  https://en.wikipedia.org/wiki/Mimosa_pudica
  https://en.wikipedia.org/wiki/Pulvinus
  https://era.library.ualberta.ca/files/s1784n123/The_American_Naturalist_177_2011_377.pdf
* Drosera (orvalhinha): a maioria forma rosetas; folhas cobertas de
  tentáculos glandulares com "gotas brilhantes de mucilagem na ponta";
  inflorescência numa haste longa acima das folhas, flores brancas ou rosa
  de cinco pétalas. D. communis, a mais comum no Brasil: roseta de ~5 cm,
  folhas espatuladas (em colher), tentáculos vermelhos, haste floral lisa e
  longa (passa de 30 cm). D. spatulata: lâmina de ~5 x 4 mm num pecíolo de
  ~8 mm.
  https://en.wikipedia.org/wiki/Drosera
  https://en.wikipedia.org/wiki/Drosera_spatulata
  https://carltoncarnivores.com/drosera-communis
  https://tb.plazi.org/GgServer/html/071C2D0BCF730440A5E7F942FED5F8DE
* Drosera, movimento: a gota na ponta do tentáculo é mucilagem — solução
  de polissacarídeos ácidos de alto peso molecular (com mio-inositol) que
  leva enzimas digestivas (protease, esterase, fosfatase, quitinase); não é
  néctar/mel. O tentáculo tocado gera potencial de receptor e potenciais de
  ação que descem pelo pedúnculo, e a curvatura do pedúnculo vem depois
  deles (Williams e Pickard, 1972, D. intermedia). Tentáculos distantes se
  curvam numa resposta secundária, e a folha toda pode se enrolar sobre a
  presa: D. capensis em ~30 min; em estudo com moscas, o movimento da folha
  acompanha a alta de ácido jasmônico em ~3 h, e a foto da folha fechada é
  de 12 h. Nem toda espécie enrola (D. filiformis não). Exceção rápida: os
  tentáculos-catapulta da borda de D. glanduligera curvam em 75 ms
  (Poppinga et al., 2012) — mais rápidos que a Dionaea, que é outro gênero
  e outro mecanismo (armadilha de mola).
  WILLIAMS, S. E.; PICKARD, B. G. Receptor potentials and action potentials
  in Drosera tentacles. Planta, 103, p. 193–221, 1972.
  https://doi.org/10.1007/BF00386844
  POPPINGA, S. et al. Catapulting tentacles in a sticky carnivorous plant.
  PLoS ONE, 7(9), e45735, 2012. https://doi.org/10.1371/journal.pone.0045735
  https://link.springer.com/article/10.1007/s00114-017-1502-4
  https://pmc.ncbi.nlm.nih.gov/articles/PMC3619512
  https://en.wikipedia.org/wiki/Droseraceae

Formato do vértice (NF = 31 floats)
-----------------------------------
  0  posição (3)        3  normal (3)         6  id do segmento (1)
  7  base do segmento (3) — pivô da queda/rebrota e peso do balanço
 10  cor (3) — 0,0,0 = verde padrão do shader
 13  material (3) — brilho especular, expoente, varredura (0..1: posição do
     folíolo na pina, ou do tentáculo na lâmina)
 16  p1 (3), 19 e1 (3)  — dobra do folíolo / curva do tentáculo: pivô e
                         eixo*ângulo máximo
 22  p2 (3), 25 e2 (3)  — pinas se juntando / lâmina enrolando: pivô e
                         eixo*ângulo máximo
 28  e3 (3)             — queda do pecíolo: eixo*ângulo máximo (pivô = base)
Os giros são usados pela mimosa e pela orvalhinha (MovimentoMimosa,
MovimentoDrosera e render.VERT); nas outras espécies ficam zerados.
"""
import numpy as np

NF = 31
C_POS, C_NRM, C_SEG, C_BASE, C_COR, C_MAT = 0, 3, 6, 7, 10, 13
C_P1, C_E1, C_P2, C_E2, C_E3 = 16, 19, 22, 25, 28
CIMA = np.array([0.0, 1.0, 0.0])
NIVEL = {"baixa": 0, "media": 1, "alta": 2}


# ======================================================================
# utilidades vetorizadas
# ======================================================================
def _norm(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-12)


def _orto(D):
    """Para cada direção D (N,3): EY horizontal e EZ = D x EY (para cima)."""
    D = _norm(np.atleast_2d(np.asarray(D, float)))
    ey = np.cross(CIMA, D)
    ruim = np.linalg.norm(ey, axis=1) < 1e-4
    if ruim.any():
        ey[ruim] = np.cross(D[ruim], [0.0, 0.0, 1.0])
    ey = _norm(ey)
    ez = _norm(np.cross(D, ey))
    return D, ey, ez


def _gira(v, k, a):
    """Rodrigues vetorizado: gira v em torno do eixo unitário k por a rad."""
    a = np.asarray(a, float)[..., None]
    return (v * np.cos(a) + np.cross(k, v) * np.sin(a)
            + k * np.sum(k * v, axis=-1, keepdims=True) * (1 - np.cos(a)))


class _Acum:
    """Junta blocos de vértices/índices numa malha só."""

    def __init__(self):
        self.V, self.I, self.n = [], [], 0

    def emite(self, P, N, tri, seg, base, cor, mat=(0.3, 24.0, 0.0), **anim):
        """P, N: (M, k, 3) — M instâncias de k vértices; tri: (t, 3) local.

        seg (M,), base (M,3), cor (M,3) ou (3,), mat (M,3) ou (3,);
        anim: p1, e1, p2, e2, e3, cada um (M,3) ou (3,).
        """
        M, k = P.shape[:2]
        if M == 0:
            return
        V = np.zeros((M, k, NF), "f4")
        V[..., C_POS:C_POS + 3] = P
        V[..., C_NRM:C_NRM + 3] = N
        V[..., C_SEG] = np.broadcast_to(np.asarray(seg, float).reshape(-1, 1), (M, k))

        def poe(col, val):
            # (3,) igual para todos, (M,3) por instância, (M,k,3) por vértice
            val = np.asarray(val, "f4")
            if val.ndim == 1:
                V[..., col:col + 3] = val
            elif val.ndim == 2:
                V[..., col:col + 3] = val[:, None, :]
            else:
                V[..., col:col + 3] = val
        poe(C_BASE, base)
        poe(C_COR, cor)
        poe(C_MAT, mat)
        for nome, col in (("p1", C_P1), ("e1", C_E1), ("p2", C_P2),
                          ("e2", C_E2), ("e3", C_E3)):
            if nome in anim and anim[nome] is not None:
                poe(col, anim[nome])
        I = (np.asarray(tri, np.int64)[None, :, :]
             + (np.arange(M) * k)[:, None, None]).reshape(-1, 3)
        self.V.append(V.reshape(-1, NF))
        self.I.append(I + self.n)
        self.n += M * k

    def fecha(self):
        if not self.V:
            return np.zeros((0, NF), "f4"), np.zeros(0, "i4")
        return (np.concatenate(self.V).astype("f4"),
                np.concatenate(self.I).astype("i4").ravel())


# ----------------------------------------------------------------------
# moldes (em coordenadas locais: x ao longo, y de lado, z para cima)
# ----------------------------------------------------------------------
def _grade(P):
    """Malha de uma grade (nu, nv, 3): pontos, normais e triângulos."""
    nu, nv = P.shape[:2]
    du = np.gradient(P, axis=0)
    dv = np.gradient(P, axis=1)
    n = np.cross(du, dv)
    fraca = np.linalg.norm(n, axis=-1) < 1e-9
    n[fraca] = (0.0, 0.0, 1.0)
    n = _norm(n)
    if n[..., 2].mean() < 0:
        n = -n
    tri = []
    for i in range(nu - 1):
        for j in range(nv - 1):
            a, b = i * nv + j, (i + 1) * nv + j
            tri += [(a, b, b + 1), (a, b + 1, a + 1)]
    return {"p": P.reshape(-1, 3), "n": n.reshape(-1, 3), "t": np.array(tri)}


def molde_lamina(nl, nv, perfil, concha=0.0, dobra=0.0, curva=0.0,
                 dentes=0.0, rugas=0.0, irregular=0.0, semente=0):
    """Lâmina de folha. x de 0 (base) a 1 (ponta) em unidades do comprimento,
    y em unidades da largura (de -0,5 a 0,5), z em unidades do comprimento.

    perfil(u) -> largura relativa (0..1); concha > 0 curva as bordas para
    baixo (folha convexa, como o manjericão), < 0 para cima (colher);
    dobra levanta as metades a partir da nervura; curva baixa a ponta;
    dentes = profundidade do serrilhado (linhas alternadas); rugas = relevo
    aleatório (folha enrugada); irregular = lobos de tamanhos desiguais.
    """
    rng = np.random.default_rng(semente)
    u = np.linspace(0.0, 1.0, nl + 1)
    v = np.linspace(-1.0, 1.0, nv)
    w = np.maximum(perfil(u), 0.0)
    if dentes:
        dente = (np.arange(nl + 1) % 2 == 1) & (u > 0.06) & (u < 0.94)
        w = w * np.where(dente, 1.0 - dentes, 1.0)
    if irregular:
        w = w * (1.0 - irregular * rng.random(nl + 1) * (np.arange(nl + 1) % 2))
    w = np.maximum(w, 0.015)
    W = w[:, None]
    X = np.broadcast_to(u[:, None], (nl + 1, nv)).copy()
    Y = v[None, :] * 0.5 * W
    Z = (-concha * (v[None, :] ** 2) * W * 0.5
         + dobra * np.abs(v[None, :]) * W * 0.5
         - curva * u[:, None] ** 2)
    if rugas:
        Z = Z + rugas * rng.normal(size=Z.shape) * W * (1 - v[None, :] ** 2)
    return _grade(np.stack([X, Y, Z], axis=-1))


def molde_icosaedro():
    t = (1 + 5 ** 0.5) / 2
    p = np.array([(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0),
                  (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
                  (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)], float)
    p = _norm(p)
    tri = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
           (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
           (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
           (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    return {"p": p, "n": p.copy(), "t": np.array(tri)}


def molde_octaedro():
    p = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0),
                  (0, 0, 1), (0, 0, -1)], float)
    tri = [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4),
           (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)]
    return {"p": p, "n": p.copy(), "t": np.array(tri)}


def instancia(m, O, EX, EY, EZ, S):
    """Coloca o molde m em M lugares. S (M,3) = escala em x, y, z."""
    p, n = m["p"], m["n"]
    S = np.asarray(S, float)
    P = (O[:, None, :]
         + p[None, :, 0:1] * (S[:, None, 0:1] * EX[:, None, :])
         + p[None, :, 1:2] * (S[:, None, 1:2] * EY[:, None, :])
         + p[None, :, 2:3] * (S[:, None, 2:3] * EZ[:, None, :]))
    N = (n[None, :, 0:1] / S[:, None, 0:1] * EX[:, None, :]
         + n[None, :, 1:2] / S[:, None, 1:2] * EY[:, None, :]
         + n[None, :, 2:3] / S[:, None, 2:3] * EZ[:, None, :])
    return P, _norm(N), m["t"]


def cilindros(A, B, rA, rB, lados, plano=False):
    """Troncos de cone de A a B (M,3). plano=True: faces chatas (caule
    quadrado das Lamiaceae), com normais por face."""
    A, B = np.atleast_2d(A).astype(float), np.atleast_2d(B).astype(float)
    M = len(A)
    rA = np.broadcast_to(np.asarray(rA, float), (M,))[:, None, None]
    rB = np.broadcast_to(np.asarray(rB, float), (M,))[:, None, None]
    D = _norm(B - A)
    a = np.where(np.abs(D[:, 1:2]) > 0.9, [[0.0, 0.0, 1.0]], [[0.0, 1.0, 0.0]])
    u = _norm(np.cross(D, a))
    v = np.cross(D, u)
    ang = 2 * np.pi * np.arange(lados) / lados
    if plano:
        ang = ang + np.pi / lados
    rad = (np.cos(ang)[None, :, None] * u[:, None, :]
           + np.sin(ang)[None, :, None] * v[:, None, :])          # (M, l, 3)
    if not plano:
        P = np.empty((M, 2 * lados, 3))
        P[:, 0::2] = A[:, None] + rad * rA
        P[:, 1::2] = B[:, None] + rad * rB
        N = np.repeat(rad, 2, axis=1)
        tri = []
        for k in range(lados):
            a0, a1 = 2 * k, 2 * ((k + 1) % lados)
            tri += [(a0, a0 + 1, a1 + 1), (a0, a1 + 1, a1)]
        return P, N, np.array(tri)
    r1 = np.roll(rad, -1, axis=1)
    meio = _norm(rad + r1)
    P = np.empty((M, 4 * lados, 3))
    P[:, 0::4] = A[:, None] + rad * rA
    P[:, 1::4] = B[:, None] + rad * rB
    P[:, 2::4] = A[:, None] + r1 * rA
    P[:, 3::4] = B[:, None] + r1 * rB
    N = np.repeat(meio, 4, axis=1)
    tri = []
    for k in range(lados):
        b = 4 * k
        tri += [(b, b + 1, b + 3), (b, b + 3, b + 2)]
    return P, N, np.array(tri)


# ======================================================================
# leitura da árvore (sem alterar nada)
# ======================================================================
class _Arv:
    """Arrays de leitura da árvore física (cópias; a árvore fica intacta)."""

    def __init__(self, arv):
        seg = arv.segmentos
        self.n = len(seg)
        self.ini = np.array([s.ini for s in seg], float).reshape(-1, 3)
        self.fim = np.array([s.fim for s in seg], float).reshape(-1, 3)
        self.r0 = np.array([s.raio_ini for s in seg], float)
        self.r1 = np.array([s.raio_fim for s in seg], float)
        self.pai = np.array([s.pai for s in seg], int)
        self.ordem = np.array([s.ordem for s in seg], int)
        self.folha = np.array([s.folha for s in seg], bool)
        self.comp = np.linalg.norm(self.fim - self.ini, axis=1)
        self.dir = _norm(self.fim - self.ini)
        ok = self.comp > 1e-6
        self.ramos = np.where(~self.folha & ok)[0]
        self.folhas = np.where(self.folha & ok)[0]
        filho_ramo = np.zeros(self.n, bool)
        for i in self.ramos:
            if self.pai[i] >= 0:
                filho_ramo[self.pai[i]] = True
        self.pontas = np.array([i for i in self.ramos if not filho_ramo[i]], int)
        # gerador próprio do visual, com semente tirada da árvore: a mesma
        # planta sempre tem as mesmas flores, sem tocar no sorteio da física
        self.rng = np.random.default_rng(
            (self.n * 7919 + int(abs(self.fim.sum()) * 1e5)) % (2 ** 32))

    def eixo_pai(self, i):
        """Direção do ramo que sustenta o segmento i."""
        p = self.pai[i]
        return self.dir[p] if p >= 0 else CIMA


def _caules(ac, a, idx, escala_r, lados, plano, cor, mat, r_min=0.0006):
    if len(idx) == 0:
        return
    P, N, t = cilindros(a.ini[idx], a.fim[idx],
                        np.maximum(a.r0[idx] * escala_r, r_min),
                        np.maximum(a.r1[idx] * escala_r, r_min * 0.8),
                        lados, plano)
    ac.emite(P, N, t, idx, a.ini[idx], cor, mat)


def _oposta(a, idx):
    """Direção da folha oposta: a física girada 180° em torno do ramo."""
    D = a.dir[idx]
    T = np.array([a.eixo_pai(i) for i in idx]).reshape(-1, 3)
    return _norm(2 * np.sum(D * T, axis=1, keepdims=True) * T - D)


def _folhas_simples(ac, O, D, L, seg, base, molde, cor, mat, f_pec, larg,
                    r_pec, cor_pec, achata=0.4, lados_pec=3, rng=None,
                    mat_pec=(0.2, 16.0, 0.0), enrola=0.0):
    """Pecíolo + lâmina para M folhas. Devolve o referencial da lâmina.

    enrola > 0: a lâmina ganha o giro "e2" para se enrolar sobre a nervura
    (Drosera): cada vértice gira em torno da nervura central, para cima,
    com ângulo proporcional à distância dele até a nervura (borda =
    `enrola` rad). O pivô é a base da lâmina, que está sobre a nervura.
    """
    M = len(O)
    if M == 0:
        return None
    Pp = O + D * (L * f_pec)[:, None]
    P, N, t = cilindros(O, Pp, r_pec, r_pec * 0.75, lados_pec)
    ac.emite(P, N, t, seg, base, cor_pec, mat_pec)
    Db, EY, EZ = _orto(D * np.array([1.0, achata, 1.0]))
    if rng is not None:                        # pequena torção de cada folha
        rol = rng.uniform(-0.3, 0.3, M)
        EY, EZ = (EY * np.cos(rol)[:, None] + EZ * np.sin(rol)[:, None],
                  -EY * np.sin(rol)[:, None] + EZ * np.cos(rol)[:, None])
    lb = L * (1 - f_pec)
    S = np.stack([lb, lb * larg, lb], axis=1)
    P, N, t = instancia(molde, Pp, Db, EY, EZ, S)
    anim = {}
    if enrola:
        # eixo = nervura (Db); o sinal de y escolhe o sentido, de modo que as
        # duas metades sobem (Db = EY x EZ leva +EY para EZ)
        ang = enrola * 2.0 * molde["p"][:, 1]                  # (k,)
        anim = {"p2": Pp, "e2": Db[:, None, :] * ang[None, :, None]}
    ac.emite(P, N, t, seg, base, cor, mat, **anim)
    return Pp, Db, EY, EZ, lb


def _espiga(ac, a, pontas, comp, cor_eixo, cor_flor, n_verts, n_flor, tam,
            molde, sobe=3.0):
    """Inflorescência em espiga (Lamiaceae): eixo e verticilos de flores."""
    if len(pontas) == 0:
        return
    rng = a.rng
    O = a.fim[pontas]
    D = _norm(a.dir[pontas] + CIMA * sobe)
    B = O + D * comp
    P, N, t = cilindros(O, B, 0.0013, 0.0007, 4)
    ac.emite(P, N, t, pontas, a.ini[pontas], cor_eixo, (0.2, 16.0, 0.0))
    # verticilos: n_flor florzinhas em volta do eixo, a cada nível
    _, u0, v0 = _orto(D)
    origens, dirs, segs, bases = [], [], [], []
    for k in range(n_verts):
        f = 0.25 + 0.75 * k / max(n_verts - 1, 1)
        for j in range(n_flor):
            ang = 2 * np.pi * j / n_flor + k * 0.6 + rng.uniform(-0.3, 0.3, len(pontas))
            rad = u0 * np.cos(ang)[:, None] + v0 * np.sin(ang)[:, None]
            origens.append(O + D * comp * f)
            dirs.append(_norm(rad + D * 0.6))
            segs.append(pontas)
            bases.append(a.ini[pontas])
    O2, D2 = np.concatenate(origens), np.concatenate(dirs)
    D2, EY, EZ = _orto(D2)
    S = np.stack([np.full(len(O2), tam), np.full(len(O2), tam * 0.7),
                  np.full(len(O2), tam)], axis=1)
    P, N, t = instancia(molde, O2, D2, EY, EZ, S)
    ac.emite(P, N, t, np.concatenate(segs), np.concatenate(bases), cor_flor,
             (0.25, 20.0, 0.0))


def _escolhe(rng, idx, frac):
    idx = np.asarray(idx, int)
    if len(idx) == 0:
        return idx
    return idx[rng.random(len(idx)) < frac]


# ======================================================================
# espécies
# ======================================================================
def _ovada(u):
    """Oval com a parte larga perto da base (manjericão)."""
    return np.sin(np.pi * np.clip(u, 0, 1) ** 0.75) ** 0.85


def _lanceolada(u):
    """Oval-lanceolada de ponta aguda (hortelã)."""
    return np.sin(np.pi * np.clip(u, 0, 1) ** 0.8) * (1.0 - 0.35 * u)


def _foliolo_tomate(u):
    return np.sin(np.pi * np.clip(u, 0, 1) ** 0.85) ** 0.9 * (1 - 0.25 * u)


def _espatulada(u):
    """Colher: estreita na base, larga e arredondada na ponta (Drosera)."""
    u = np.clip(u, 0, 1)
    return (0.25 + 0.75 * u ** 0.9) * np.sqrt(np.clip(1 - u ** 2.2, 0, 1)) * 1.1


def _oblonga(u):
    return np.sqrt(np.clip(np.sin(np.pi * np.clip(u, 0, 1)), 0, 1))


def manjericao(arv, q):
    """Ocimum basilicum: caule quadrado, folhas opostas ovais, lisas,
    brilhantes e em concha; espigas de flores brancas."""
    a, ac = _Arv(arv), _Acum()
    _caules(ac, a, a.ramos, 0.85, 4, True, (0.30, 0.50, 0.19), (0.25, 20.0, 0.0))
    nl, nv = (5, 3) if q == 0 else ((8, 5) if q == 1 else (12, 7))
    molde = molde_lamina(nl, nv, _ovada, concha=0.16, dobra=0.10, curva=0.10)
    cor, mat = (0.24, 0.55, 0.16), (1.1, 48.0, 0.0)      # verde vivo e lustroso
    for oposta in (False, True):
        idx = a.folhas
        D = _oposta(a, idx) if oposta else a.dir[idx]
        L = a.comp[idx] * (0.92 if oposta else 1.0)
        _folhas_simples(ac, a.ini[idx], D, L, idx, a.ini[idx], molde, cor, mat,
                        f_pec=0.22, larg=0.62, r_pec=0.0011,
                        cor_pec=(0.30, 0.52, 0.20), rng=a.rng)
    if q >= 1:
        pontas = _escolhe(a.rng, a.pontas, 0.45)
        flor = molde_lamina(2, 3, _oblonga, concha=-0.2)
        _espiga(ac, a, pontas, 0.045, (0.32, 0.50, 0.22), (0.93, 0.93, 0.88),
                5 if q == 1 else 7, 4, 0.006, flor)
    return ac.fecha()


def hortela(arv, q):
    """Mentha: caule quadrado arroxeado, folhas opostas lanceoladas,
    serrilhadas e enrugadas, foscas; espigas finas lilás."""
    a, ac = _Arv(arv), _Acum()
    # caule: arroxeado na parte velha, esverdeando para as pontas
    roxo, verde = np.array([0.40, 0.24, 0.30]), np.array([0.27, 0.40, 0.20])
    f = np.clip(a.ordem[a.ramos] / 3.0, 0, 1)[:, None]
    cor_caule = roxo * (1 - f) + verde * f
    P, N, t = cilindros(a.ini[a.ramos], a.fim[a.ramos],
                        np.maximum(a.r0[a.ramos] * 0.7, 0.0006),
                        np.maximum(a.r1[a.ramos] * 0.7, 0.0005), 4, plano=True)
    ac.emite(P, N, t, a.ramos, a.ini[a.ramos], cor_caule, (0.15, 12.0, 0.0))
    if q == 0:
        molde = molde_lamina(8, 3, _lanceolada, concha=0.05, dobra=0.12,
                             curva=0.08, dentes=0.12)
    else:
        nl = 18 if q == 1 else 24
        molde = molde_lamina(nl, 5 if q == 1 else 7, _lanceolada, concha=0.04,
                             dobra=0.16, curva=0.10, dentes=0.16,
                             rugas=0.012, semente=3)
    cor, mat = (0.19, 0.40, 0.15), (0.12, 10.0, 0.0)     # verde-escuro fosco
    for oposta in (False, True):
        idx = a.folhas
        D = _oposta(a, idx) if oposta else a.dir[idx]
        L = a.comp[idx] * (0.85 if oposta else 0.95)
        _folhas_simples(ac, a.ini[idx], D, L, idx, a.ini[idx], molde, cor, mat,
                        f_pec=0.10, larg=0.52, r_pec=0.0010,
                        cor_pec=(0.33, 0.30, 0.22), rng=a.rng)
    if q >= 1:
        pontas = _escolhe(a.rng, a.pontas, 0.5)
        flor = molde_lamina(2, 3, _oblonga)
        _espiga(ac, a, pontas, 0.05, (0.36, 0.30, 0.28), (0.78, 0.62, 0.86),
                7 if q == 1 else 10, 5, 0.004, flor)
    return ac.fecha()


def tomate(arv, q):
    """Solanum lycopersicum: caule redondo e peludo, folha composta
    pinada com folíolos serrilhados e irregulares e folíolos intercalares;
    flores amarelas em cimeira."""
    a, ac = _Arv(arv), _Acum()
    rng = a.rng
    lados = (5, 7, 9)[q]
    _caules(ac, a, a.ramos, 1.0, lados, False, (0.33, 0.52, 0.22), (0.2, 14.0, 0.0))
    # pelos (tricomas): pequenos espetos claros nos ramos mais grossos
    if q >= 1:
        grossos = a.ramos[a.ordem[a.ramos] <= 2]
        dens = 120 if q == 1 else 160            # pelos por metro de ramo
        idx = np.repeat(grossos, np.maximum(1, (a.comp[grossos] * dens).astype(int)))
        f = rng.random(len(idx))
        A = a.ini[idx] + (a.fim[idx] - a.ini[idx]) * f[:, None]
        r = (a.r0[idx] * (1 - f) + a.r1[idx] * f)
        _, u, v = _orto(a.dir[idx])
        ang = rng.uniform(0, 2 * np.pi, len(idx))
        rad = u * np.cos(ang)[:, None] + v * np.sin(ang)[:, None]
        A = A + rad * r[:, None] * 0.9
        B = A + _norm(rad + a.dir[idx] * 0.5) * 0.0035
        P, N, t = cilindros(A, B, 0.00025, 0.00005, 3)
        ac.emite(P, N, t, idx, a.ini[idx], (0.62, 0.72, 0.50), (0.1, 8.0, 0.0))
    # folha composta: ráquis arqueada + pares de folíolos + terminal
    idx = a.folhas
    M = len(idx)
    O, D, L = a.ini[idx], a.dir[idx], a.comp[idx]
    _, EY, EZ = _orto(D)

    def ponto(t):            # ráquis arqueada para baixo
        return O + D * (L * t)[:, None] - EZ * (0.16 * L * t * t)[:, None]

    def tangente(t):
        return _norm(D - EZ * (0.32 * t)[:, None])

    ts = np.linspace(0, 1, 4)
    for t0, t1 in zip(ts[:-1], ts[1:]):
        P, N, tr = cilindros(ponto(np.full(M, t0)), ponto(np.full(M, t1)),
                             0.0016 * (1 - 0.5 * t0), 0.0016 * (1 - 0.5 * t1), 4)
        ac.emite(P, N, tr, idx, O, (0.33, 0.52, 0.22), (0.2, 14.0, 0.0))
    nl, nv = (4, 3) if q == 0 else ((8, 3) if q == 1 else (10, 3))
    moldes = [molde_lamina(nl, nv, _foliolo_tomate, concha=0.06, dobra=0.14,
                           curva=0.12, dentes=0.0 if q == 0 else 0.10,
                           irregular=0.0 if q == 0 else 0.22,
                           rugas=0.0 if q == 0 else 0.006, semente=s)
              for s in range(3)]
    # (posição na ráquis, tamanho relativo, é terminal?)
    pares = [(0.26, 0.40), (0.52, 0.46), (0.78, 0.40)]
    if q >= 1:
        pares += [(0.39, 0.14), (0.65, 0.15)]          # folíolos intercalares
    folis = []                                         # (t, tam, lado)
    for t, tam in pares:
        folis += [(t, tam, 1.0), (t, tam, -1.0)]
    folis.append((1.0, 0.50, 0.0))
    for k, (t, tam, lado) in enumerate(folis):
        tt = np.full(M, t)
        base_pt = ponto(tt)
        tg = tangente(tt)
        if lado == 0.0:
            dirf = tg
        else:
            dirf = _norm(EY * lado * 0.82 + tg * 0.57 - EZ * 0.18)
        dirf, ey2, ez2 = _orto(dirf)
        ell = L * tam * rng.uniform(0.85, 1.15, M)
        S = np.stack([ell, ell * 0.62, ell], axis=1)
        P, N, tr = instancia(moldes[k % 3], base_pt, dirf, ey2, ez2, S)
        ac.emite(P, N, tr, idx, O, (0.21, 0.44, 0.16), (0.25, 16.0, 0.0))
    # flores: cimeiras amarelas nas pontas, viradas para baixo
    if q >= 1:
        pontas = _escolhe(rng, a.pontas, 0.4)
        n_fl = 3
        petala = molde_lamina(2, 3, lambda u: np.sin(np.pi * np.clip(u, 0, 1) ** 0.6),
                              curva=0.35)
        for j in range(n_fl):
            ang = rng.uniform(0, 2 * np.pi, len(pontas))
            _, u, v = _orto(a.dir[pontas])
            lado = u * np.cos(ang)[:, None] + v * np.sin(ang)[:, None]
            O2 = a.fim[pontas]
            B2 = O2 + _norm(lado + a.dir[pontas] * 0.3) * 0.018
            P, N, tr = cilindros(O2, B2, 0.0007, 0.0005, 3)
            ac.emite(P, N, tr, pontas, a.ini[pontas], (0.33, 0.52, 0.22))
            face = _norm(lado * 0.5 - CIMA)              # flor pendente
            _, fu, fv = _orto(face)
            for p in range(5):
                th = 2 * np.pi * p / 5
                dp = fu * np.cos(th) + fv * np.sin(th)
                dp, ey3, _ = _orto(dp)
                ez3 = face
                S = np.full((len(pontas), 3), 0.010)
                S[:, 1] = 0.005
                P, N, tr = instancia(petala, B2, dp, np.cross(ez3, dp), ez3, S)
                ac.emite(P, N, tr, pontas, a.ini[pontas], (0.98, 0.84, 0.12),
                         (0.3, 18.0, 0.0))
            P, N, tr = cilindros(B2, B2 + face * 0.006, 0.0018, 0.0004, 5)
            ac.emite(P, N, tr, pontas, a.ini[pontas], (0.95, 0.70, 0.05))
    return ac.fecha()


# --- mimosa ----------------------------------------------------------------
DOBRA_FOLIOLO = 1.45      # rad (~83°): os pares se fecham face com face
JUNTA_PINAS = 0.75        # fração da abertura das pinas que se fecha
QUEDA_PECIOLO = 0.80      # rad (~46°) de queda no pulvino da base


def mimosa(arv, q):
    """Mimosa pudica: caule fino avermelhado com acúleos; folha bipinada de
    pecíolo longo com 2 pares de pinas digitadas e muitos folíolos pequenos;
    capítulos rosa. A malha das folhas leva os pivôs e eixos dos três
    movimentos (folíolo, pina, pecíolo) para o vertex shader."""
    a, ac = _Arv(arv), _Acum()
    rng = a.rng
    # caule: avermelhado embaixo, verde nas pontas
    marrom, verde = np.array([0.48, 0.30, 0.22]), np.array([0.32, 0.50, 0.22])
    f = np.clip(a.ordem[a.ramos] / 3.0, 0, 1)[:, None]
    P, N, t = cilindros(a.ini[a.ramos], a.fim[a.ramos],
                        np.maximum(a.r0[a.ramos] * 0.5, 0.0007),
                        np.maximum(a.r1[a.ramos] * 0.5, 0.0006), 6)
    ac.emite(P, N, t, a.ramos, a.ini[a.ramos], marrom * (1 - f) + verde * f,
             (0.2, 14.0, 0.0))
    # acúleos: espinhos finos e curvos para trás
    if q >= 1:
        dens = 70 if q == 1 else 120
        rr = a.ramos[a.ordem[a.ramos] <= 2]
        idx = np.repeat(rr, np.maximum(1, (a.comp[rr] * dens).astype(int)))
        fr = rng.random(len(idx))
        A = a.ini[idx] + (a.fim[idx] - a.ini[idx]) * fr[:, None]
        r = np.maximum((a.r0[idx] * (1 - fr) + a.r1[idx] * fr) * 0.5, 0.0007)
        _, u, v = _orto(a.dir[idx])
        ang = rng.uniform(0, 2 * np.pi, len(idx))
        rad = u * np.cos(ang)[:, None] + v * np.sin(ang)[:, None]
        A = A + rad * r[:, None] * 0.8
        B = A + _norm(rad - a.dir[idx] * 0.7) * 0.0035
        P, N, t = cilindros(A, B, 0.0005, 0.00005, 3)
        ac.emite(P, N, t, idx, a.ini[idx], (0.70, 0.45, 0.32), (0.3, 20.0, 0.0))

    idx = a.folhas
    M = len(idx)
    O, D, L = a.ini[idx], a.dir[idx], a.comp[idx]
    _, EY, EZ = _orto(D)
    # eixo da queda do pecíolo: gira a folha para baixo em torno do pulvino
    eq = np.cross(CIMA, D)
    fraco = np.linalg.norm(eq, axis=1) < 1e-3
    eq[fraco] = EY[fraco]
    e3 = _norm(eq) * QUEDA_PECIOLO
    # pecíolo longo (com acúleos discretos não modelados)
    Pt = O + D * (0.45 * L)[:, None]
    P, N, t = cilindros(O, Pt, 0.0010, 0.0007, 4)
    ac.emite(P, N, t, idx, O, (0.45, 0.38, 0.22), (0.2, 14.0, 0.0), e3=e3)
    # pinas: 2 pares digitados (às vezes 1), abertas em leque
    n_par = (7, 11, 15)[q]
    fol = molde_lamina(1 if q == 0 else 2, 3, _oblonga, dobra=0.15, curva=0.05)
    angs = [(-0.62, 0), (-0.20, 1), (0.20, 1), (0.62, 0)]
    so_um_par = rng.random(M) < 0.25                 # algumas folhas: 1 par só
    for phi, interna in angs:
        sel = np.arange(M) if interna else np.where(~so_um_par)[0]
        if len(sel) == 0:
            continue
        phi_i = phi * rng.uniform(0.85, 1.15, len(sel))
        qd = _norm(D[sel] * np.cos(phi_i)[:, None] + EY[sel] * np.sin(phi_i)[:, None]
                   + EZ[sel] * 0.12)
        Lp = 0.58 * L[sel] * rng.uniform(0.9, 1.05, len(sel))
        Pt_s, ez_s, e3_s, O_s, seg_s = Pt[sel], EZ[sel], e3[sel], O[sel], idx[sel]
        e2 = ez_s * (-JUNTA_PINAS * phi_i)[:, None]
        Pf = Pt_s + qd * Lp[:, None]
        P, N, t = cilindros(Pt_s, Pf, 0.0005, 0.0003, 3)
        ac.emite(P, N, t, seg_s, O_s, (0.36, 0.50, 0.24), (0.2, 14.0, 0.0),
                 p2=Pt_s, e2=e2, e3=e3_s)
        lado_v = _norm(np.cross(ez_s, qd))           # perpendicular à pina
        for j in range(n_par):
            tj = (j + 0.6) / (n_par + 0.2)
            base_f = Pt_s + qd * (Lp * tj)[:, None]
            # os da ponta e da base da pina são menores
            tam = Lp * (0.17 * (1.0 - 0.45 * abs(tj - 0.45) ** 1.5))
            for lado in (1.0, -1.0):
                sv = lado_v * lado
                dirf = _norm(sv * 0.88 + qd * 0.47)
                ez2 = _norm(ez_s - dirf * np.sum(ez_s * dirf, axis=1, keepdims=True))
                ey2 = np.cross(ez2, dirf)
                S = np.stack([tam, tam * 0.30, tam], axis=1)
                P, N, t = instancia(fol, base_f, dirf, ey2, ez2, S)
                # dobra: gira em torno da ráquis da pina, levando o folíolo
                # para cima (face superior contra a do par)
                k1 = _norm(np.cross(sv, ez_s)) * DOBRA_FOLIOLO
                ac.emite(P, N, t, seg_s, O_s, (0.30, 0.56, 0.22),
                         (0.3, 18.0, tj), p1=base_f, e1=k1, p2=Pt_s, e2=e2,
                         e3=e3_s)
    # capítulos rosa em pedúnculo, em alguns nós
    if q >= 1:
        nos = np.unique(a.pai[idx])
        nos = _escolhe(rng, nos[nos >= 0], 0.22)
        if len(nos):
            _, u, v = _orto(a.dir[nos])
            ang = rng.uniform(0, 2 * np.pi, len(nos))
            lado = u * np.cos(ang)[:, None] + v * np.sin(ang)[:, None]
            A = a.fim[nos]
            B = A + _norm(lado + CIMA * 0.8) * 0.03
            P, N, t = cilindros(A, B, 0.0006, 0.0005, 3)
            ac.emite(P, N, t, nos, a.ini[nos], (0.40, 0.45, 0.25))
            ico = molde_icosaedro()
            S = np.full((len(nos), 3), 0.0055)
            _, ey4, ez4 = _orto(lado)
            P, N, t = instancia(ico, B, _norm(lado), ey4, ez4, S)
            ac.emite(P, N, t, nos, a.ini[nos], (0.95, 0.55, 0.80), (0.2, 10.0, 0.0))
    return ac.fecha()


# --- orvalhinha --------------------------------------------------------------
TENT_DOBRA_EXTRA = 0.35   # rad além da direção do centro: a ponta pousa na lâmina
TENT_DOBRA_MAX = 2.3      # rad, limite do giro de um tentáculo
LAMINA_ENROLA = 1.05      # rad na borda da lâmina (enrolamento parcial)


def _colheres(ac, a, O, D, L, seg, base, q, rng, f_pec=0.06, larg=0.80):
    """Folhas de Drosera: lâmina em colher e tentáculos vermelhos com gota de
    mucilagem na ponta, já com os giros do movimento:

      e1 (p1 = pé do tentáculo): o tentáculo se curva para o centro da
         lâmina; a varredura (material.z) vai de 0 no pé da lâmina a 1 na
         ponta, então a onda sai da base, por onde o AP chega pelo pecíolo;
      e2 (p2 = base da lâmina): a lâmina se enrola sobre a nervura, e os
         tentáculos e as gotas presos nela vão junto.
    """
    M = len(O)
    if M == 0:
        return
    nl, nv = (4, 3) if q == 0 else ((7, 5) if q == 1 else (9, 7))
    molde = molde_lamina(nl, nv, _espatulada, concha=-0.10, curva=-0.04)
    ref = _folhas_simples(ac, O, D, L, seg, base, molde, (0.50, 0.58, 0.20),
                          (0.45, 30.0, 0.0), f_pec=f_pec, larg=larg,
                          r_pec=0.0006, cor_pec=(0.55, 0.30, 0.18),
                          achata=0.55, rng=rng, enrola=LAMINA_ENROLA)
    Pp, Db, EY, EZ, lb = ref
    W = lb * larg
    # tentáculos: na borda (longos, para fora) e no meio (curtos, para cima)
    nb, ni = ((5, 0), (8, 4), (11, 7))[q]
    us = np.linspace(0.30, 0.97, nb)
    loc, dloc, comp = [], [], []
    for uu in us:
        w = _espatulada(np.array([uu]))[0] * 0.5
        for lado in (1.0, -1.0):
            loc.append((uu, lado * w, 0.0))
            dloc.append((0.25 + 0.5 * uu, lado * 1.0, 0.55))
            comp.append(0.26)
    loc.append((1.0, 0.0, 0.0)); dloc.append((1.0, 0.0, 0.45)); comp.append(0.26)
    for k in range(ni):
        uu = 0.45 + 0.45 * (k // 2) / max(ni // 2, 1)
        lado = 1.0 if k % 2 else -1.0
        loc.append((uu, lado * 0.15, 0.0))
        dloc.append((0.15, lado * 0.2, 1.0))
        comp.append(0.16)
    loc, dloc, comp = np.array(loc), np.array(dloc), np.array(comp)
    T = len(loc)
    # do local (x em lb, y em W, z em lb) para o mundo
    bx = loc[None, :, 0] * lb[:, None]
    by = loc[None, :, 1] * W[:, None]
    A = (Pp[:, None] + bx[..., None] * Db[:, None] + by[..., None] * EY[:, None])
    dw = (dloc[None, :, 0:1] * Db[:, None] + dloc[None, :, 1:2] * EY[:, None]
          + dloc[None, :, 2:3] * EZ[:, None])
    dw = _norm(dw + rng.normal(0, 0.12, dw.shape))
    B = A + dw * (comp[None, :] * lb[:, None])[..., None]
    # curvatura: gira em torno do pé, para o centro da lâmina (um pouco acima)
    C = Pp + Db * (0.6 * lb)[:, None] + EZ * (0.10 * lb)[:, None]
    alvo = _norm(C[:, None, :] - A)
    eixo = np.cross(dw, alvo)
    fraco = np.linalg.norm(eixo, axis=-1) < 1e-6
    eixo[fraco] = np.broadcast_to(EY[:, None, :], eixo.shape)[fraco]
    eixo = _norm(eixo)
    ang = np.arccos(np.clip(np.sum(dw * alvo, axis=-1), -1, 1)) + TENT_DOBRA_EXTRA
    e1 = (eixo * np.minimum(ang, TENT_DOBRA_MAX)[..., None]).reshape(-1, 3)
    # enrolamento da lâmina: o mesmo giro do ponto da lâmina onde o pé está
    e2 = (Db[:, None, :] * (LAMINA_ENROLA * 2.0 * loc[None, :, 1])[..., None]).reshape(-1, 3)
    p2 = np.repeat(Pp, T, axis=0)
    varre = np.tile(np.clip((loc[:, 0] - 0.25) / 0.75, 0, 1), M)
    mat_t = np.stack([np.full(M * T, 0.35), np.full(M * T, 24.0), varre], axis=1)
    mat_g = np.stack([np.full(M * T, 2.6), np.full(M * T, 90.0), varre], axis=1)
    segT = np.repeat(seg, T)
    baseT = np.repeat(base, T, axis=0)
    A1 = A.reshape(-1, 3)
    P, N, t = cilindros(A1, B.reshape(-1, 3), 0.00030, 0.00016, 3)
    ac.emite(P, N, t, segT, baseT, (0.78, 0.06, 0.06), mat_t,
             p1=A1, e1=e1, p2=p2, e2=e2)
    # gota de mucilagem (polissacarídeo + enzimas): brilho forte, quase
    # branca; gira junto com o tentáculo, então fica sempre na ponta
    octa = molde_octaedro()
    Bf = B.reshape(-1, 3)
    S = np.full((len(Bf), 3), 0.0006)
    P, N, t = instancia(octa, Bf, np.tile([1.0, 0, 0], (len(Bf), 1)),
                        np.tile([0, 1.0, 0], (len(Bf), 1)),
                        np.tile([0, 0, 1.0], (len(Bf), 1)), S)
    ac.emite(P, N, t, segT, baseT, (0.95, 0.80, 0.85), mat_g,
             p1=A1, e1=e1, p2=p2, e2=e2)


def orvalhinha(arv, q):
    """Drosera em roseta (planta.gera_roseta): coroa rente ao chão, pecíolos
    finos avermelhados quase deitados, lâmina em colher com tentáculos
    vermelhos e gota na ponta (as lâminas são os segmentos-folha físicos),
    haste floral fina com flores brancas no alto.

    Em árvores de forma antiga (caule ramificado) o mesmo desenho serve: os
    ramos viram haste fina e as folhas físicas viram colheres."""
    a, ac = _Arv(arv), _Acum()
    rng = a.rng
    folhas = a.folhas
    pais_folha = set(int(p) for p in a.pai[folhas] if p >= 0)
    # pecíolos: os ramos que levam a uma folha; o resto é coroa e haste
    leva_folha = np.zeros(a.n, bool)
    for f in folhas:
        p = a.pai[f]
        while p >= 0 and a.ordem[p] > 0:
            leva_folha[p] = True
            p = a.pai[p]
    pec = a.ramos[leva_folha[a.ramos]]
    resto = a.ramos[~leva_folha[a.ramos]]
    _caules(ac, a, pec, 0.5, 3, False, (0.58, 0.28, 0.18), (0.3, 20.0, 0.0),
            r_min=0.0005)
    _caules(ac, a, resto, 0.75, 5, False, (0.50, 0.26, 0.20), (0.3, 20.0, 0.0),
            r_min=0.0006)
    _colheres(ac, a, a.ini[folhas], a.dir[folhas], a.comp[folhas], folhas,
              a.ini[folhas], q, rng)
    # flores: na ponta da haste (pontas que não sustentam folha), uma flor
    # aberta de cinco pétalas brancas e botões no alto (racemo de um lado só)
    if q >= 1:
        topo = np.array([i for i in a.pontas if i not in pais_folha], int)
        if len(topo):
            petala = molde_lamina(2, 3, lambda u: np.sin(np.pi * np.clip(u, 0, 1) ** 0.7),
                                  concha=-0.1)
            face = _norm(a.dir[topo] + CIMA)
            _, fu, fv = _orto(face)
            O2 = a.fim[topo]
            for p in range(5):
                th = 2 * np.pi * p / 5
                dp = _norm(fu * np.cos(th) + fv * np.sin(th) + face * 0.25)
                S = np.full((len(topo), 3), 0.0055)
                S[:, 1] = 0.004
                P, N, t = instancia(petala, O2, dp, _norm(np.cross(face, dp)), face, S)
                ac.emite(P, N, t, topo, a.ini[topo], (0.97, 0.90, 0.93),
                         (0.3, 18.0, 0.0))
            P, N, t = cilindros(O2, O2 + face * 0.002, 0.0012, 0.0006, 5)
            ac.emite(P, N, t, topo, a.ini[topo], (0.95, 0.85, 0.30))
            # botões: dois, em pedicelos curtos, logo abaixo da flor
            ico = molde_icosaedro()
            for k, f in enumerate((0.55, 0.25)):
                base_b = a.ini[topo] + (a.fim[topo] - a.ini[topo]) * (1 - f)
                lado = _norm(fu * np.cos(2.0 * k) + fv * np.sin(2.0 * k))
                pb = base_b + _norm(lado + CIMA * 0.6) * 0.006
                P, N, t = cilindros(base_b, pb, 0.0004, 0.0003, 3)
                ac.emite(P, N, t, topo, a.ini[topo], (0.50, 0.30, 0.20))
                S = np.full((len(topo), 3), 0.0022)
                _, ey4, ez4 = _orto(lado)
                P, N, t = instancia(ico, pb, lado, ey4, ez4, S)
                ac.emite(P, N, t, topo, a.ini[topo], (0.90, 0.75, 0.78),
                         (0.3, 18.0, 0.0))
    return ac.fecha()


GERADORES = [manjericao, hortela, tomate, mimosa, orvalhinha]
IDX_MIMOSA = 3


def malha_especie(arv, especie_idx, qualidade="media"):
    """(vértices (n, NF) f4, índices i4) da planta com o visual da espécie.

    especie_idx None (planta genérica da abertura e da tecla R) usa o
    desenho antigo de planta.malha, convertido para o formato novo.
    """
    q = NIVEL.get(qualidade, 1)
    if especie_idx is None or not (0 <= especie_idx < len(GERADORES)):
        import planta as pl
        v, i = pl.malha(arv)
        return amplia(v), i
    return GERADORES[especie_idx](arv, q)


def amplia(v):
    """Converte vértices no formato antigo (10 floats) para o novo (NF)."""
    v = np.asarray(v, "f4")
    if v.shape[1] == NF:
        return v
    out = np.zeros((len(v), NF), "f4")
    out[:, :v.shape[1]] = v
    return out


# ======================================================================
# movimento da mimosa (só visual: lê a fisiologia, não escreve nela)
# ======================================================================
class MovimentoMimosa:
    """Fecha os folíolos e derruba o pecíolo quando o AP chega na folha.

    Gatilho: o segmento da folha ou o ramo que a sustenta cruzou o limiar
    de disparo (`fisio.ultimo_disparo`, em ms de tempo simulado). Planta
    real: fecha em ~1–3 s e reabre em 15–30 min. Aqui o fechamento segue o
    real (T_FECHA) e a reabertura é ENCURTADA para dar para ver no
    simulador: T_REABRE = 45 s de tempo simulado (a aceleração de tempo do
    app também vale aqui). Escuro (luz < 0,15) também fecha, mais devagar:
    é o movimento de "sono" (nictinastia) descrito nas mesmas fontes.

    Estado por folha: c (0 aberta .. 1 fechada) e qd (0 erguido .. 1 caído).
    O vertex shader faz os pares fecharem em sequência da base para a ponta
    da pina (varredura sobre a posição de cada folíolo na pina).
    """
    T_FECHA = 1.5       # s para fechar os folíolos (real: 1–3 s)
    T_CAI = 1.0         # s para o pecíolo cair
    T_SEGURA = 4.0      # s fechada depois do último AP antes de começar a abrir
    T_REABRE = 45.0     # s para reabrir (real: 15–30 min; encurtado)
    T_LEVANTA = 55.0    # s para o pecíolo voltar (real: dezenas de min)
    T_NOITE = 20.0      # s para fechar no escuro
    LUZ_NOITE = 0.15

    def __init__(self, arv):
        a = _Arv(arv)
        self.n = a.n
        self.folhas = a.folhas
        self.pais = np.where(a.pai[a.folhas] >= 0, a.pai[a.folhas], a.folhas)
        self.c = np.zeros(len(self.folhas))
        self.qd = np.zeros(len(self.folhas))
        self.t_ant = None

    def atualiza(self, fisio):
        t = fisio.t / 1000.0
        if self.t_ant is None or t < self.t_ant:
            self.t_ant = t
        dt = t - self.t_ant
        self.t_ant = t
        if dt <= 0 or len(self.folhas) == 0:
            return
        ud = np.asarray(fisio.ultimo_disparo)
        disp = np.maximum(ud[self.folhas], ud[self.pais]) / 1000.0
        estim = (t - disp) < self.T_SEGURA
        escuro = float(getattr(fisio.amb, "luz", 1.0)) < self.LUZ_NOITE
        sobe_c = np.where(estim, 1.0 / self.T_FECHA,
                          1.0 / self.T_NOITE if escuro else 0.0)
        sobe_q = np.where(estim, 1.0 / self.T_CAI,
                          1.0 / self.T_NOITE if escuro else 0.0)
        fecha = estim | escuro
        self.c = np.clip(self.c + dt * np.where(fecha, sobe_c, -1.0 / self.T_REABRE),
                         0.0, 1.0)
        self.qd = np.clip(self.qd + dt * np.where(fecha, sobe_q, -1.0 / self.T_LEVANTA),
                          0.0, 1.0)

    def dados(self):
        """(n, 4) por segmento: R = fechamento dos folíolos (com varredura),
        G = queda do pecíolo, B = pinas se juntando (sem varredura)."""
        d = np.zeros((self.n, 4), "f4")
        d[self.folhas, 0] = self.c
        d[self.folhas, 1] = self.qd
        d[self.folhas, 2] = self.c
        return d


# ======================================================================
# movimento da orvalhinha (só visual: lê a fisiologia, não escreve nela)
# ======================================================================
class MovimentoDrosera:
    """Tentáculos se curvam e a lâmina se enrola quando o AP chega na folha.

    Biologia (fontes no cabeçalho): o tentáculo tocado gera potenciais de
    receptor e de ação que descem pelo pedúnculo e o curvam para o centro
    da folha (Williams e Pickard, 1972, em D. intermedia); os tentáculos
    vizinhos se curvam em seguida, e em várias espécies a lâmina se enrola
    em volta da presa — D. capensis em ~30 min; a folha reabre depois da
    digestão (horas a dias). Os tentáculos-catapulta de D. glanduligera são
    a exceção rápida (75 ms, Poppinga et al., 2012). Nada disso é a Dionaea,
    que fecha em menos de 1 s.

    Gatilho: igual ao da mimosa — o segmento da lâmina ou o pecíolo que a
    sustenta cruzou o limiar (`fisio.ultimo_disparo`, ms simulados). Tempos
    ENCURTADOS para dar para ver no simulador (tempo simulado; a aceleração
    do app vale aqui):

      tentáculos   curvam em T_TENTACULOS = 4 s, em onda da base para a
                   ponta da lâmina (o AP chega pelo pecíolo)  [real: minutos]
      lâmina       enrola em T_LAMINA = 20 s, parcialmente   [real: ~30 min a horas]
      fechada      até T_SEGURA = 35 s depois do último AP
      reabertura   tentáculos em T_REABRE = 75 s e lâmina em
                   T_DESENROLA = 80 s                        [real: horas a dias]

    Canais por segmento: R = tentáculos (com varredura), B = lâmina.
    """
    T_TENTACULOS = 4.0
    T_LAMINA = 20.0
    T_SEGURA = 35.0
    T_REABRE = 75.0
    T_DESENROLA = 80.0

    def __init__(self, arv):
        a = _Arv(arv)
        self.n = a.n
        self.folhas = a.folhas
        self.pais = np.where(a.pai[a.folhas] >= 0, a.pai[a.folhas], a.folhas)
        self.c = np.zeros(len(self.folhas))      # tentáculos (0..1)
        self.qd = np.zeros(len(self.folhas))     # lâmina enrolada (0..1)
        self.t_ant = None

    def atualiza(self, fisio):
        t = fisio.t / 1000.0
        if self.t_ant is None or t < self.t_ant:
            self.t_ant = t
        dt = t - self.t_ant
        self.t_ant = t
        if dt <= 0 or len(self.folhas) == 0:
            return
        ud = np.asarray(fisio.ultimo_disparo)
        disp = np.maximum(ud[self.folhas], ud[self.pais]) / 1000.0
        fecha = (t - disp) < self.T_SEGURA
        self.c = np.clip(self.c + dt * np.where(fecha, 1.0 / self.T_TENTACULOS,
                                                -1.0 / self.T_REABRE), 0.0, 1.0)
        self.qd = np.clip(self.qd + dt * np.where(fecha, 1.0 / self.T_LAMINA,
                                                  -1.0 / self.T_DESENROLA), 0.0, 1.0)

    def dados(self):
        d = np.zeros((self.n, 4), "f4")
        d[self.folhas, 0] = self.c
        d[self.folhas, 2] = self.qd
        return d


IDX_DROSERA = 4


def movimento_para(arv, especie_idx):
    if especie_idx == IDX_MIMOSA:
        return MovimentoMimosa(arv)
    if especie_idx == IDX_DROSERA:
        return MovimentoDrosera(arv)
    return None
