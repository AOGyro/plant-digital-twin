"""Tabela em Markdown dos parâmetros por espécie de uma configuração calibrada.

Uso: python validacao/tabela_parametros.py <calibrado.json>
"""
import json
import sys

sys.path.insert(0, ".")
import fisiologia as F  # noqa: E402

ESP = ["Ocimum", "Mentha", "Solanum", "Mimosa", "Drosera"]
# (chave, rótulo, fator de conversão para a unidade mostrada, casas)
LINHAS = [("VP_BOMBA", "Inibição da bomba pelo potencial de variação", 1, 2),
          ("TAU_VP_SOBE", "Subida do potencial de variação (s)", 1e-3, 1),
          ("TAU_VP_CAI", "Queda do potencial de variação (s)", 1e-3, 0),
          ("TAU_HCA_FECHA", "Inativação do canal de Ca²⁺ (s)", 1e-3, 2),
          ("TAU_N", "Abertura do canal de K⁺ (s)", 1e-3, 2),
          ("TAU_CA", "Remoção do Ca²⁺ citosólico (s)", 1e-3, 2),
          ("T_RECRUTA", "Duração do recrutamento (s)", 1e-3, 2),
          ("VISTA_FATOR", "Janela do eletrodo (fator)", 1, 2),
          ("LAM_ELETRODO", "Alcance do eletrodo λ (mm)", 1e3, 1),
          ("G_ACOPL", "Acoplamento entre células g_ac", 1, 2)]


def v(x, n):
    return ("%.*f" % (n, x)).replace(".", ",")


def main(calib):
    c = json.load(open(calib, encoding="utf-8"))
    out = ["[TAB: Parâmetros do modelo por espécie depois da calibração {#parametros_gemeo}]", "",
           "| Parâmetro | Padrão | *Ocimum* | *Mentha* | *Solanum* | *Mimosa* | *Drosera* |",
           "|---|---|---|---|---|---|---|"]
    for k, rot, f, n in LINHAS:
        pad = getattr(F, k, None)
        cel = [v(pad * f, n) if pad is not None else "—"]
        cel += [v(c["prm"][e][k] * f, n) for e in ESP]
        out.append("| %s | %s |" % (rot, " | ".join(cel)))
    out.append("| Velocidade de condução (cm/s) | — | %s |" % " | ".join(
        v(c["v_ap"][e] * 100, 2) for e in ESP))
    out.append("| Deriva do ruído de medida | — | %s |" % " | ".join(
        v(c["medida"][e]["deriva"], 2) for e in ESP))
    out.append("| Expoente α do ruído de medida | — | %s |" % " | ".join(
        v(c["medida"][e]["alfa"], 2) for e in ESP))
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1])
