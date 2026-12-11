"""
Roda, em sequência, a calibração por espécie e a validação final do gêmeo.

  1. calibra cada uma das 5 espécies em paralelo (calibra_spearman.py
     --especie), partindo de calibracao_<esp>/etapa1.json;
  2. grava os parâmetros calibrados em planta.ESPECIES[...]["fisiologia"];
  3. avalia no conjunto de TESTE (correlacao.py --divisao), em 5 lotes
     independentes, com e sem a calibração (para a tabela antes/depois);
  4. repete o teste de reprodutibilidade com o modelo final.
Cada etapa grava seu registro; este roteiro só encadeia e registra.

Uso:  python validacao/roda_validacao_completa.py <real.csv> <real_tracos.npz>
"""
import json
import os
import re
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
PY = sys.executable
ESPECIES = ["Ocimum", "Mentha", "Solanum", "Mimosa", "Drosera"]
NOME_COMPLETO = {"Ocimum": "Ocimum (manjericão)", "Mentha": "Mentha (hortelã)",
                 "Solanum": "Solanum (tomate)", "Mimosa": "Mimosa pudica",
                 "Drosera": "Drosera (orvalhinha)"}
LOG = os.path.join(AQUI, "validacao_completa_log.txt")
# --de-padrao: cada espécie parte dos valores padrão do modelo, e não do
# resultado da etapa global (que foi ajustada com o protocolo antigo, eletrodo
# na base do caule); ver validacao/LEIAME.md
DE_PADRAO = "--de-padrao" in sys.argv
if DE_PADRAO:
    sys.argv.remove("--de-padrao")


def log(msg):
    linha = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    print(linha, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(linha + "\n")


def roda(args, saida_log):
    with open(saida_log, "w", encoding="utf-8") as f:
        return subprocess.run([PY, "-E", "-s"] + args, cwd=RAIZ, stdout=f,
                              stderr=subprocess.STDOUT).returncode


def grava_parametros(params_por_esp):
    """Escreve os dicts em planta.py, no lugar de cada "fisiologia": {...}."""
    p = os.path.join(RAIZ, "planta.py")
    s = open(p, encoding="utf-8").read()
    for esp, prm in params_por_esp.items():
        nome = NOME_COMPLETO[esp]
        i = s.index('{"nome": "%s"' % nome)
        j = s.index('"fisiologia": {', i)
        k = s.index("}", j + len('"fisiologia": {'))
        corpo = ", ".join('"%s": %s' % (c, repr(float("%.4g" % v)))
                          for c, v in sorted(prm.items()))
        # quebra em linhas de ~76 colunas, alinhadas
        partes, linha = [], ""
        for item in corpo.split(", "):
            if len(linha) + len(item) > 62:
                partes.append(linha.rstrip(", "))
                linha = ""
            linha += item + ", "
        partes.append(linha.rstrip(", "))
        texto = '"fisiologia": {' + (",\n                    ".join(partes)) + "}"
        s = s[:j] + texto + s[k + 1:]
    open(p, "w", encoding="utf-8").write(s)


def main(real_csv, real_npz):
    t0 = time.time()
    log("início")
    # 1) calibrações em paralelo
    procs = {}
    for e in ESPECIES:
        out = os.path.join("validacao", "calibracao2_%s" % e)
        args = [PY, "-E", "-s", "validacao/calibra_spearman.py", real_csv, real_npz,
                out, "--especie", e,
                "--sementes", "3", "--rodadas", "3", "--processos", "3"]
        if not DE_PADRAO:
            args += ["--inicio", "validacao/calibracao_%s/etapa1.json" % e]
        f = open(os.path.join(AQUI, "calibracao2_%s_log.txt" % e), "w", encoding="utf-8")
        procs[e] = (subprocess.Popen(args, cwd=RAIZ, stdout=f, stderr=subprocess.STDOUT), f)
    for e, (p, f) in procs.items():
        p.wait()
        f.close()
        log("calibração %s terminou (código %d, %.0f min)" % (e, p.returncode,
                                                              (time.time() - t0) / 60))
    # 2) parâmetros no planta.py
    params, resumo = {}, {}
    for e in ESPECIES:
        cam = os.path.join(AQUI, "calibracao2_%s" % e, "calibrado.json")
        if not os.path.exists(cam):
            log("ATENÇÃO: %s sem calibrado.json; fica com a etapa 1" % e)
            cam = os.path.join(AQUI, "calibracao_%s" % e, "etapa1.json")
            if DE_PADRAO:                 # sem calibração: fica o padrão
                params[e], resumo[e] = {}, {}
                continue
        d = json.load(open(cam, encoding="utf-8"))
        params[e] = d["parametros"]
        resumo[e] = {"nota_inicial": d.get("nota_inicial"), "nota_final": d.get("nota_final")}
    grava_parametros(params)
    json.dump({"parametros": params, "notas_calibracao": resumo},
              open(os.path.join(AQUI, "parametros_por_especie.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    log("parâmetros gravados em planta.py: %s" % json.dumps(resumo, ensure_ascii=False))
    # 3) avaliação final, só no teste, 5 lotes, com e sem calibração
    div = "validacao/calibracao/divisao.json"
    for rotulo, extra in (("final_calibrado", []), ("final_sem_calibracao", ["--sem-calibracao"])):
        r = roda(["validacao/correlacao.py", real_csv, real_npz, "validacao/" + rotulo,
                  "--divisao", div, "--lotes", "5", "--sementes", "3"] + extra,
                 os.path.join(AQUI, rotulo + "_log.txt"))
        log("%s terminou (código %d, %.0f min)" % (rotulo, r, (time.time() - t0) / 60))
    # 4) reprodutibilidade com o modelo final
    r = roda(["validacao/testa_reprodutibilidade.py", "4"],
             os.path.join(AQUI, "reprodutibilidade_log.txt"))
    log("reprodutibilidade terminou (código %d)" % r)
    log("fim (%.0f min)" % ((time.time() - t0) / 60))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
