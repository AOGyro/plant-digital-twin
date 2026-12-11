"""Gera em Markdown as tabelas da Seção 4.13 a partir de uma validação no teste.

Uso: python validacao/tabelas_413.py <pasta_final_teste> <calibrado.json> [saida.md]
"""
import json
import os
import sys

NOMES = {"Ocimum": "*Ocimum* (manjericão)", "Mentha": "*Mentha* (hortelã)",
         "Solanum": "*Solanum* (tomate)", "Mimosa": "*Mimosa pudica*",
         "Drosera": "*Drosera* (orvalhinha)", "geral": "**Todas**"}
ESP = ["Ocimum", "Mentha", "Solanum", "Mimosa", "Drosera"]


def v(x, n=3):
    return ("%.*f" % (n, x)).replace(".", ",")


def main(pasta, calib, saida=None):
    f = json.load(open(os.path.join(pasta, "faixa.json"), encoding="utf-8"))
    c = json.load(open(calib, encoding="utf-8"))
    r = f["resumo"]
    out = []
    out.append("[TAB: Modelo e referência entre plantas reais no grupo de teste {#validacao_faixa}]\n")
    out.append("| Espécie | Gravações | CRPS, modelo | CRPS, referência | Cobertura, modelo | "
               "Cobertura, referência | ρ com a mediana, modelo | ρ, referência |")
    out.append("|---|---|---|---|---|---|---|---|")
    for e in ESP + ["geral"]:
        g, ref = r[e]["gemeo"], r[e]["referencia"]
        linha = [NOMES[e], str(g["crps"]["n"]),
                 v(g["crps"]["media"]), v(ref["crps"]["media"]),
                 v(g["cobertura"]["media"], 2), v(ref["cobertura"]["media"], 2),
                 v(g["rho_mediana"]["media"], 2), v(ref["rho_mediana"]["media"], 2)]
        if e == "geral":
            linha = ["**%s**" % x if not x.startswith("**") else x for x in linha]
        out.append("| " + " | ".join(linha) + " |")
    out.append("")
    vd = f["variancia_dentro_da_planta"]
    out.append("[TAB: Fração da variância que ocorre dentro da mesma planta {#variancia_dentro}]\n")
    out.append("| Espécie | Largura do pulso, modelo | Subida, modelo | Dados reais (PlantID) |")
    out.append("|---|---|---|---|")
    real = {"Ocimum": "0,80 a 0,85", "Solanum": "0,81 a 0,83"}
    for e in ESP:
        out.append("| %s | %s | %s | %s |" % (NOMES[e], v(vd[e]["largura"], 2), v(vd[e]["subida"], 2),
                                              real.get(e, "não disponível")))
    out.append("")
    vb = c["variab"]
    out.append("[TAB: Parâmetros de variabilidade calibrados {#variabilidade_calibrada}]\n")
    out.append("| Parâmetro | Nível | O que sorteia | Valor |")
    out.append("|---|---|---|---|")
    desc = [("CV_INDIVIDUO", "planta", "fisiologia de cada planta (coeficiente de variação)"),
            ("CV_VEL", "planta", "velocidade de condução"),
            ("CV_ELETRODO", "planta", "contato do eletrodo"),
            ("CV_TECIDO", "planta", "propriedades do tecido por nó"),
            ("CV_ARESTA", "planta", "acoplamento entre nós"),
            ("CV_ESTADO", "ensaio", "estado fisiológico no dia do ensaio"),
            ("CV_ESTIMULO", "ensaio", "intensidade do estímulo"),
            ("CV_LOCAL", "ensaio", "distância entre estímulo e eletrodo"),
            ("CV_RECRUTA", "ensaio", "duração do recrutamento de cada nó"),
            ("RUIDO_MV", "ensaio", "ruído de membrana (mV)"),
            ("RUIDO_ALFA", "medida", "inclinação do ruído de medida 1/f^α")]
    for k, nivel, d in desc:
        if k in vb:
            out.append("| %s | %s | %s | %s |" % (k, nivel, d, v(vb[k], 3)))
    txt = "\n".join(out) + "\n"
    if saida:
        open(saida, "w", encoding="utf-8").write(txt)
    print(txt)


if __name__ == "__main__":
    main(*sys.argv[1:4])
