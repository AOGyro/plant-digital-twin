"""
Inventário de ferramentas de interação do gêmeo digital.

Fica num módulo próprio porque duas coisas precisam dele: a aplicação
(`app.py`), que desenha e anima, e a bateria de ensaios (`ensaios.py`), que
roda sem janela e não pode importar o app. A tabela é a única fonte da
verdade; o que muda entre os dois é o que cada um faz com ela.
"""


# Inventário: só ferramentas de INTERAÇÃO. O jeito de medir (material do
# eletrodo, gel, número de fios, superficial ou intracelular) não é ferramenta
# de mão — está no menu do Esc.
#
#   nome      o que aparece na tela
#   acopl     acoplamento de 60 Hz enquanto a ferramenta está em contato
#   efeito    o que ela faz no modelo
#   faixa     (mínimo, máximo, passo da roda do mouse)
#   val       intensidade inicial
#   uni       unidade mostrada ao lado da intensidade
#   dica      o que fazer com ela
FERRAMENTAS = [
    {"nome": "olhar (sem ferramenta)", "acopl": "nenhum", "efeito": "olhar",
     "faixa": (0, 0, 0), "val": 0.0, "uni": "",
     "dica": "cursor preso: o mouse gira a câmera"},
    {"nome": "mão", "acopl": "dedo", "efeito": "toque",
     "faixa": (0.2, 2.5, 0.1), "val": 1.0, "uni": "×",
     "dica": "toque: estimula e traz o ruído de rede do corpo"},
    {"nome": "bastão isolante", "acopl": "bastao", "efeito": "toque",
     "faixa": (0.2, 2.5, 0.1), "val": 0.8, "uni": "×",
     "dica": "mesmo toque, com a mão fora do caminho"},
    {"nome": "taser", "acopl": "dedo", "efeito": "choque",
     "faixa": (50.0, 800.0, 25.0), "val": 400.0, "uni": " µA/cm²",
     "dica": "descarga: o limiar do modelo é 150 µA/cm²"},
    {"nome": "isqueiro", "acopl": "probe", "efeito": "chama",
     "faixa": (0.3, 3.0, 0.1), "val": 1.0, "uni": "×",
     "dica": "segure o botão sobre o ponto a queimar"},
    {"nome": "agulha", "acopl": "probe", "efeito": "perfura",
     "faixa": (0.3, 2.0, 0.1), "val": 1.0, "uni": "×",
     "dica": "perfuração: ferimento pontual, VP menor que o do corte"},
    {"nome": "ventilador", "acopl": "nenhum", "efeito": "vento",
     "faixa": (0.0, 1.0, 0.05), "val": 0.6, "uni": " %",
     "dica": "vento: a planta responde à variação, não ao valor"},
    {"nome": "borrifador", "acopl": "nenhum", "efeito": "umidade",
     "faixa": (0.05, 0.5, 0.05), "val": 0.2, "uni": " %",
     "dica": "umidade do ar: muda a impedância de contato e o ruído"},
    {"nome": "regador", "acopl": "nenhum", "efeito": "agua",
     "faixa": (0.2, 2.0, 0.1), "val": 1.0, "uni": " L",
     "dica": "água no solo: onda hidráulica saindo da raiz"},
    {"nome": "lâmpada", "acopl": "nenhum", "efeito": "luz",
     "faixa": (0.0, 1.0, 0.05), "val": 1.0, "uni": " %",
     "dica": "luz: acender e apagar dá transitório; o valor fixo é deriva"},
    {"nome": "sacudir", "acopl": "dedo", "efeito": "sacode",
     "faixa": (0.3, 2.0, 0.1), "val": 0.9, "uni": "×",
     "dica": "sacode a planta inteira, pesado pela altura"},
    {"nome": "arrancar folha", "acopl": "dedo", "efeito": "arranca",
     "faixa": (1.0, 1.0, 0.0), "val": 1.0, "uni": "",
     "dica": "clique numa folha: ferimento no ramo e rebrota depois"},
]

# teclas 0 a 9 e depois - e = , na ordem do inventário
TECLAS_FERR = "0123456789-="


def por_nome(nome):
    """Devolve (índice, ferramenta) pelo nome exibido."""
    for i, f in enumerate(FERRAMENTAS):
        if f["nome"] == nome:
            return i, f
    raise KeyError(nome)


def de_toque(f):
    """A ferramenta age num ponto da planta (e não no ambiente)?"""
    return f["efeito"] in ("toque", "choque", "chama", "perfura", "arranca")


def aplica(fisio, ferr, no, intensidade, arv=None):
    """Aplica o efeito da ferramenta no modelo e devolve um rótulo.

    Só a parte física: animação, ruído de contato e mensagens ficam com quem
    chamou. O isqueiro, que na aplicação queima enquanto o botão fica preso,
    aqui entra como um evento térmico único — é o análogo controlado para um
    ensaio repetível.
    """
    efeito = ferr["efeito"]
    amb = fisio.amb
    if efeito == "toque":
        fisio.estimulo_mecanico(no, forca=intensidade)
    elif efeito == "choque":
        fisio.estimulo_eletrico(no, corrente=intensidade, dur_ms=250.0,
                                rotulo="taser")
    elif efeito == "perfura":
        fisio.perfura(no, profundidade=intensidade)
    elif efeito == "chama":
        fisio.estimulo_termico(no, delta=28.0 * intensidade)
    elif efeito == "arranca":
        if arv is None or not arv.segmentos[no].folha:
            return None
        pai = arv.segmentos[no].pai
        fisio.arranca_folha(no, pai if pai >= 0 else no)
    elif efeito == "sacode":
        fisio.sacode(forca=intensidade)
    elif efeito == "vento":
        amb.alvo_vento = float(intensidade)
        amb.taxa_vento = 0.4
    elif efeito == "umidade":
        amb.alvo_umid = float(min(1.0, amb.umidade + intensidade))
        amb.taxa_umid = 0.12
    elif efeito == "agua":
        fisio.molha_terra(intensidade)
    elif efeito == "luz":
        amb.alvo_luz = float(intensidade)
        amb.taxa_luz = 0.6
    else:
        return None
    return efeito
