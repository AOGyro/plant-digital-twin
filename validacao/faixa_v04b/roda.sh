#!/bin/bash
# v0.4b: ruído de medida colorido + forma por espécie + variabilidade com
# restrição de variância dentro da planta. Retomável: pula etapas prontas.
cd "$(dirname "$0")/../.."
export PYTHONIOENCODING=utf-8
R="validacao/dados_reais/real.csv validacao/dados_reais/real_tracos.npz"
F=validacao/faixa_v04b
G="variab.RUIDO_ALFA,variab.CV_INDIVIDUO,variab.CV_ESTADO,variab.CV_ESTIMULO,variab.CV_LOCAL,variab.CV_RECRUTA,variab.RUIDO_MV,variab.CV_TECIDO,deriva"
especies () {   # $1 = config inicial, $2 = prefixo das pastas
  for e in Ocimum Mentha Solanum Mimosa Drosera; do
    if [ ! -f $2$e/calibrado.json ]; then
      py validacao/calibra_faixa.py $R $2$e --especie $e --inicio $1 --membros 24 --rodadas 2 --processos 3 > $2$e.log 2>&1 &
    fi
  done
  wait
}
echo "etapa 1: forma por espécie $(date)"
especies $F/inicio.json $F/e1_
[ -f $F/etapa1.json ] || py $F/junta.py $F/inicio.json $F/e1_ $F/etapa1.json
echo "etapa 2: variabilidade global $(date)"
if [ ! -f $F/e2_global/calibrado.json ]; then
  py validacao/calibra_faixa.py $R $F/e2_global --inicio $F/etapa1.json --busca $G --membros 24 --rodadas 2 --processos 14 > $F/e2_global.log 2>&1
fi
[ -f $F/calibrado.json ] || py $F/junta.py $F/e2_global/calibrado.json $F/nenhum_ $F/calibrado.json
echo "etapa 3: validação no teste $(date)"
if [ ! -f $F/final_teste/faixa.json ]; then
  py validacao/valida_faixa.py $R $F/final_teste --membros 80 --processos 14 --parametros $F/calibrado.json > $F/final_teste.log 2>&1
fi
tail -n 14 $F/final_teste.log
echo FIM $(date)
