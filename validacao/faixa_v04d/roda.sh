#!/bin/bash
# v0.4d: por espécie, a melhor de v0.4b/v0.4c pelo objetivo na metade de
# calibração (Solanum de v0.4b, demais de v0.4c); etapa global só com os
# parâmetros de espalhamento, com penalidade de cobertura (alvo 0,80). Retomável.
cd "$(dirname "$0")/../.."
export PYTHONIOENCODING=utf-8
R="validacao/dados_reais/real.csv validacao/dados_reais/real_tracos.npz"
F=validacao/faixa_v04d
G="variab.CV_ESTADO,variab.CV_LOCAL,variab.CV_ESTIMULO,variab.RUIDO_MV,variab.CV_INDIVIDUO,variab.CV_VEL,variab.CV_RECRUTA"
echo "etapa 1: espalhamento global $(date)"
if [ ! -f $F/e2_global/calibrado.json ]; then
  py validacao/calibra_faixa.py $R $F/e2_global --inicio $F/inicio.json --busca $G --membros 24 --rodadas 2 --fatores "0.7,1.4;0.85,1.2" --lambda-cob 1.0 --alvo-cob 0.80 --processos 14 > $F/e2_global.log 2>&1
fi
[ -f $F/calibrado.json ] || py validacao/faixa_v04c/junta.py $F/e2_global/calibrado.json $F/nenhum_ $F/calibrado.json
echo "etapa 2: validação no teste $(date)"
if [ ! -f $F/final_teste/faixa.json ]; then
  py validacao/valida_faixa.py $R $F/final_teste --membros 80 --processos 14 --parametros $F/calibrado.json > $F/final_teste.log 2>&1
fi
tail -n 14 $F/final_teste.log
echo FIM $(date)
