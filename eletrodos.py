"""
Desenho 3D dos eletrodos e dos fios de medição.

Só geometria (sem física): lê a árvore e o método de captura e devolve uma
malha pequena (algumas centenas de triângulos) que o app reconstrói apenas
quando o eletrodo muda de lugar ou o método de captura muda.

  vermelho  +  eletrodo de medida (o ponto onde o sinal é lido)
  cinza     -  segundo eletrodo (o modelo não lhe dá posição: o sinal é V_e
               contra o repouso, ver pontos())
  verde        referência (só com 3 fios)

Disposição (REF_NA_TERRA):
  False (padrão) = Chatterjee (2017, seç. 3.3, Fig. 3.11): duas agulhas de
      EMG no pecíolo e no caule, ~5 cm entre si, e a referência cravada no
      corpo da planta, perto do solo. O - fica no caule e a referência é uma
      agulha verde na base do caule, logo acima da terra.
  True = variante com - e referência como hastes na terra do vaso.

Os fios são curvas suaves (catenária aproximada por parábola) até um bloco de
bornes sobre a placa de medição. Com 2 fios o terceiro borne fica cinza e
sem fio.

A cor da ponta do eletrodo acompanha o material (prata, cobre, ouro); com gel
há um anel claro sob o grampo; na medida intracelular o + é uma agulha fina
que entra no caule.
"""
import numpy as np

import visual as vi

# bloco de bornes: sobre a placa (aq. app._placa: centro em x=0,26)
BORNES_X = 0.200
BORNES_Y = 0.020
BORNES_Z = {"+": -0.020, "-": 0.0, "ref": 0.020}
COR_FIO = {"+": (0.95, 0.12, 0.10), "-": (0.36, 0.36, 0.42),
           "ref": (0.15, 0.80, 0.25)}
COR_PONTA = {"prata": (0.82, 0.84, 0.88), "cobre": (0.80, 0.42, 0.20),
             "ouro": (0.95, 0.76, 0.22)}
COR_GEL = (0.70, 0.88, 0.95)
COR_CAIXA = (0.12, 0.14, 0.17)
COR_BORNE_OFF = (0.45, 0.45, 0.47)
R_FIO = 0.0034
DESVIO_Z = {"+": -0.07, "-": 0.0, "ref": 0.07}   # leque dos fios (m)
REF_NA_TERRA = False               # ver o cabeçalho: False = como em Chatterjee
ABERTO = (1.0, 0.0, 0.0)           # lado da placa (+x): de onde sai o fio


def pontos(arv, e):
    """Posições (3,) dos eletrodos + e - e da referência, mais o raio do
    caule em cada um.

    + : exatamente o ponto que o modelo lê, o centro do segmento e
        (app.eletrodo; fisiologia.potencial_extracelular pesa os nós por
        exp(-d/lambda) a partir de pos[e] = centros()[e]).
    - : (ver REF_NA_TERRA) o modelo NÃO dá posição ao segundo eletrodo: o sinal é V_e referido
        ao repouso (fisiologia.py, relaxa/em0), sem segundo ponto da planta.
        Desenha-se na base do caule (raiz da árvore), o ponto mais longe da
        copa, só para ter onde prender o fio; ali não entra sinal no modelo.
    ref: o modelo não dá posição à referência (só f_rede muda com 2 ou 3
        fios; monografia 3.7.3 liga-a ao corpo da planta por 10 MΩ). É uma
        haste na terra do vaso, ao lado do caule.
    """
    s = arv.segmentos[e]
    mais = (s.ini + s.fim) / 2
    r_mais = (s.raio_ini + s.raio_fim) / 2
    raizes = [i for i, g in enumerate(arv.segmentos) if g.pai < 0]
    no = min(raizes, key=lambda i: arv.segmentos[i].ini[1])
    sm = arv.segmentos[no]
    r_menos = (sm.raio_ini + sm.raio_fim) / 2
    if REF_NA_TERRA:
        menos = np.array([-0.040, 0.0, 0.040])
        ref = np.array([0.045, 0.0, 0.040])
        return {"+": (mais, r_mais, e), "-": (menos, 0.0, -1),
                "ref": (ref, 0.0, -1)}
    # como em Chatterjee (Fig. 3.11, tres fios): referencia na base do caule
    # (logo acima da terra), - no caule bem acima dela (~45 % da altura do
    # caule, dezenas de cm na planta adulta) e + junto da folha (ponto lido).
    ref = sm.ini + (sm.fim - sm.ini) * 0.10
    cadeia = [no]
    while True:
        fil = [i for i, g in enumerate(arv.segmentos) if g.pai == cadeia[-1]]
        if len(fil) != 1 or len(cadeia) > 12:
            break
        cadeia.append(fil[0])
    topo = arv.segmentos[cadeia[-1]].fim[1]
    y_menos = max(0.45 * topo, ref[1] + 0.08)
    if e in cadeia and abs(mais[1] - y_menos) < 0.05:
        # + perto do lugar do -: o grampo - desce para ficar separado do +
        y_menos = max(ref[1] + 0.05, mais[1] - 0.06)
    menos, no_menos = sm.fim, no
    for i in cadeia:
        g = arv.segmentos[i]
        if g.ini[1] <= y_menos <= g.fim[1] and g.fim[1] > g.ini[1]:
            f = (y_menos - g.ini[1]) / (g.fim[1] - g.ini[1])
            menos, no_menos = g.ini + (g.fim - g.ini) * f, i
            break
    g = arv.segmentos[no_menos]
    r_menos = (g.raio_ini + g.raio_fim) / 2
    r_ref = (sm.raio_ini + sm.raio_fim) / 2
    return {"+": (mais, r_mais, e), "-": (menos, r_menos, no_menos),
            "ref": (ref, r_ref, no)}

def _fio(A, B, folga):
    """Pontos do fio de A a B: catenária aproximada por parábola que cai
    `folga` abaixo da corda, sem entrar no vaso (y >= 0,012 sobre o vaso)."""
    t = np.linspace(0.0, 1.0, 21)[:, None]
    # a folga é limitada para o meio do fio não descer abaixo de 14 mm
    # (sobre o vaso e a placa); assim a curva sai lisa, sem degrau
    teto = max(0.0, (A[1] + B[1]) / 2 - 0.014)
    folga = float(np.clip(folga, 0.0, teto)) - (0.012 if folga > teto else 0.0)
    P = A[None, :] * (1 - t) + B[None, :] * t
    P[:, 1] -= folga * 4 * t[:, 0] * (1 - t[:, 0])
    return P


def _tubo(ac, P, raio, cor, lados=6):
    cil = vi.cilindros(P[:-1], P[1:], raio, raio, lados)
    n = len(P) - 1
    ac.emite(cil[0], cil[1], cil[2], np.full(n, -1.0), np.zeros((n, 3)), cor,
             mat=(0.5, 40.0, 0.0))


def _caixa(ac, c, s, cor):
    c, s = np.asarray(c, float), np.asarray(s, float)
    P, N = [], []
    ts = []
    sgn = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1],
                    [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]], float)
    faces = [((0, 3, 2, 1), (0, 0, -1)), ((4, 5, 6, 7), (0, 0, 1)),
             ((0, 1, 5, 4), (0, -1, 0)), ((3, 7, 6, 2), (0, 1, 0)),
             ((0, 4, 7, 3), (-1, 0, 0)), ((1, 2, 6, 5), (1, 0, 0))]
    for k, (idx, nr) in enumerate(faces):
        for j in idx:
            P.append(c + sgn[j] * s / 2)
            N.append(nr)
        b = 4 * k
        ts += [(b, b + 1, b + 2), (b, b + 2, b + 3)]
    ac.emite(np.array(P)[None], np.array(N, float)[None], np.array(ts),
             np.array([-1.0]), np.zeros((1, 3)), cor, mat=(0.2, 16.0, 0.0))


def malha(arv, e, fios=3, material="prata", gel=True, intracelular=False):
    """(vertices (n,31), indices) dos eletrodos, bornes e fios. Vazia se e
    for inválido."""
    ac = vi._Acum()
    if arv is None or e is None or not (0 <= e < len(arv.segmentos)):
        return ac.fecha()
    fios = 3 if fios >= 3 else 2
    pts = pontos(arv, e)
    ponta = COR_PONTA.get(material, COR_PONTA["prata"])

    # bloco de bornes (caixinha) sobre a placa, com três pinos
    _caixa(ac, (BORNES_X - 0.006, 0.0125, 0.0), (0.030, 0.016, 0.066), COR_CAIXA)
    bornes = {}
    for nome, z in BORNES_Z.items():
        ativo = nome != "ref" or fios >= 3
        c = COR_FIO[nome] if ativo else COR_BORNE_OFF
        _caixa(ac, (BORNES_X, BORNES_Y, z), (0.010, 0.008, 0.012), c)
        bornes[nome] = np.array([BORNES_X, BORNES_Y + 0.004, z])

    for nome in ("+", "-") + (("ref",) if fios >= 3 else ()):
        p, r, _ = pts[nome]
        p = np.asarray(p, float)
        cor = COR_FIO[nome]
        if nome == "ref" and not REF_NA_TERRA:
            # agulha cravada de lado na base do caule, logo acima da terra
            dirz = np.array([0.0, 0.0, 1.0])
            A = p + dirz * (max(r, 0.0015) + 0.022)
            c = vi.cilindros(A, p, 0.0014, 0.0007, 6)
            ac.emite(c[0], c[1], c[2], np.array([-1.0]), np.zeros((1, 3)),
                     ponta, mat=(0.7, 60.0, 0.0))
            c = vi.cilindros(A, A + dirz * 0.012, 0.0042, 0.0042, 8)
            ac.emite(c[0], c[1], c[2], np.array([-1.0]), np.zeros((1, 3)),
                     cor, mat=(0.4, 30.0, 0.0))
            saida = A + dirz * 0.012
        elif REF_NA_TERRA and nome in ("ref", "-"):
            # haste enterrada: do fundo (y=-0,03) a 4 cm acima da terra
            A = p + [0, -0.03, 0]
            B = p + [0, 0.035, 0]
            c = vi.cilindros(A, B, 0.0035, 0.0035, 8)
            ac.emite(c[0], c[1], c[2], np.array([-1.0]), np.zeros((1, 3)),
                     ponta, mat=(0.6, 40.0, 0.0))
            c = vi.cilindros(B - [0, 0.012, 0], B, 0.0045, 0.0045, 8)
            ac.emite(c[0], c[1], c[2], np.array([-1.0]), np.zeros((1, 3)),
                     cor, mat=(0.4, 30.0, 0.0))
            saida = B + [0.004, 0.0, 0.0]
        else:
            if nome == "+" and intracelular:
                # agulha fina entrando no caule, vinda do lado da placa
                A = p + np.array(ABERTO) * (r + 0.020) + [0, 0.006, 0]
                c = vi.cilindros(A, p, 0.0013, 0.0006, 6)
                ac.emite(c[0], c[1], c[2], np.array([-1.0]), np.zeros((1, 3)),
                         (0.80, 0.90, 0.95), mat=(0.7, 60.0, 0.0))
                saida = A
            else:
                # grampo: anel em volta do caule (eixo do segmento)
                sg = arv.segmentos[pts[nome][2]]
                eixo = sg.fim - sg.ini
                eixo = eixo / max(np.linalg.norm(eixo), 1e-9)
                rr = max(r, 0.0015) + 0.0028
                if gel:
                    a, b = p - eixo * 0.0085, p + eixo * 0.0085
                    c = vi.cilindros(a, b, rr + 0.0006, rr + 0.0006, 10)
                    ac.emite(c[0], c[1], c[2], np.array([-1.0]),
                             np.zeros((1, 3)), COR_GEL, mat=(0.5, 20.0, 0.0))
                a, b = p - eixo * 0.0055, p + eixo * 0.0055
                c = vi.cilindros(a, b, rr + 0.0012, rr + 0.0012, 10)
                ac.emite(c[0], c[1], c[2], np.array([-1.0]), np.zeros((1, 3)),
                         ponta, mat=(0.7, 50.0, 0.0))
                # pino colorido que sai do anel para o lado da placa
                base = p + np.array(ABERTO) * (rr + 0.001)
                saida = base + np.array(ABERTO) * 0.010
                c = vi.cilindros(base, saida, 0.0032, 0.0032, 8)
                ac.emite(c[0], c[1], c[2], np.array([-1.0]), np.zeros((1, 3)),
                         cor, mat=(0.4, 30.0, 0.0))
        B = bornes[nome]
        comp = float(np.linalg.norm(B - saida))
        P = _fio(saida, B, 0.22 * comp)
        if not REF_NA_TERRA:
            # abre os tres fios em leque (em z) para nao se sobreporem
            u = np.linspace(0.0, 1.0, len(P))
            P[:, 2] += DESVIO_Z[nome] * 4 * u * (1 - u)
        _tubo(ac, P, R_FIO, cor)
    return ac.fecha()
