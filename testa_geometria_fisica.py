"""Prova que o visual por espécie não mexeu na geometria usada pela física.

A fisiologia está sendo calibrada contra dados reais em cima da geometria de
`planta.gera(...)`: segmentos, pais, posições, comprimentos, e os grafos
`grafo_fino`, `grafo`, `centros`, `eh_folha`. O visual próprio de cada
espécie (visual.py) só pode LER essa geometria.

Duas conferências, para as 5 espécies e 3 sementes cada:

  1. referência gravada: na primeira execução (ou com `--grava`) o resultado
     de hoje é salvo em geometria_fisica_ref.npz; nas seguintes ele é
     comparado com np.array_equal — qualquer diferença de bit falha;
  2. sem efeito colateral: monta a malha visual da espécie (as três
     qualidades) e confere que a árvore continua idêntica depois disso.

Mudanças de propósito na referência (só a espécie indicada foi regravada,
as outras continuaram conferindo bit a bit contra a gravação anterior):

  * 2026-11-12 — Drosera (espécie 4) passou a ter forma física de roseta
    (planta.gera_roseta: coroa rente ao chão, folhas em círculo com
    pecíolo de 2 segmentos + lâmina, haste floral vertical). Mudança feita
    pelo trabalho principal, com autorização do autor. Antes da regravação
    o teste deu 36 diferenças, todas da espécie 4 (12 arrays x 3 sementes);
    as espécies 0 a 3 continuaram idênticas.

Uso:  python testa_geometria_fisica.py [--grava]
      python testa_geometria_fisica.py --regrava-especie 4
          (regrava só a espécie 4; confere antes que as demais não mudaram)
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import planta as pl

AQUI = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(AQUI, "geometria_fisica_ref.npz")
SEMENTES = (7, 123, 4242)


def retrato(arv):
    """Tudo o que a física pode usar de uma árvore, como arrays."""
    viz, pos, mapa = arv.grafo_fino(0.01)
    seg = arv.segmentos
    return {
        "fino_viz": viz, "fino_pos": pos, "fino_mapa": mapa,
        "grafo": arv.grafo(), "centros": arv.centros(),
        "eh_folha": arv.eh_folha(), "comprimentos": arv.comprimentos(),
        "ordens": arv.ordens(),
        "ini": np.array([s.ini for s in seg]), "fim": np.array([s.fim for s in seg]),
        "raios": np.array([(s.raio_ini, s.raio_fim) for s in seg]),
        "pais": np.array([s.pai for s in seg]),
    }


def todos():
    out = {}
    for e, esp in enumerate(pl.ESPECIES):
        for s in SEMENTES:
            arv = pl.gera(semente=s, **esp["geo"])
            for k, v in retrato(arv).items():
                out["%d_%d_%s" % (e, s, k)] = v
    return out


def main():
    ok = True
    atual = todos()
    if "--grava" in sys.argv or not os.path.exists(REF):
        np.savez(REF, **atual)
        print("referência gravada em %s (%d arrays)" % (REF, len(atual)))
    if "--regrava-especie" in sys.argv:
        e = sys.argv[sys.argv.index("--regrava-especie") + 1]
        ref = dict(np.load(REF))
        outras = [k for k in ref if not k.startswith(e + "_")]
        mudou = [k for k in outras
                 if k not in atual or not np.array_equal(ref[k], atual[k])]
        if mudou:
            print("FALHA  outras espécies mudaram, nada regravado: %s" % mudou[:6])
            return 1
        novo = {k: ref[k] for k in outras}
        novo.update({k: v for k, v in atual.items() if k.startswith(e + "_")})
        np.savez(REF, **novo)
        print("ok     espécie %s regravada; as outras %d arrays seguem idênticas"
              % (e, len(outras)))
    ref = dict(np.load(REF))
    faltando = set(ref) ^ set(atual)
    if faltando:
        ok = False
        print("FALHA  chaves diferentes: %s" % sorted(faltando)[:6])
    dif = [k for k in ref if k in atual and not np.array_equal(ref[k], atual[k])]
    for k in dif:
        print("FALHA  %s difere da referência" % k)
    ok = ok and not dif
    print(("ok   " if not dif else "FALHA") +
          "  geometria igual à referência (%d arrays, 5 espécies x %d sementes)"
          % (len(ref), len(SEMENTES)))

    # 2) montar o visual não altera a árvore
    try:
        import visual as vi
    except ImportError:
        vi = None
        print("--   visual.py ainda não existe: só a referência foi conferida")
    if vi is not None:
        ruins = []
        for e, esp in enumerate(pl.ESPECIES):
            for s in SEMENTES:
                arv = pl.gera(semente=s, **esp["geo"])
                antes = retrato(arv)
                for q in ("baixa", "media", "alta"):
                    vi.malha_especie(arv, e, qualidade=q)
                depois = retrato(arv)
                for k in antes:
                    if not np.array_equal(antes[k], depois[k]):
                        ruins.append("%d/%d/%s" % (e, s, k))
        for r in ruins:
            print("FALHA  a malha visual alterou %s" % r)
        ok = ok and not ruins
        print(("ok   " if not ruins else "FALHA") +
              "  montar a malha visual não altera a árvore (5 x %d x 3 qualidades)"
              % len(SEMENTES))
    print("TUDO OK" if ok else "HOUVE FALHA")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
