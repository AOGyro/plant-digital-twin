#!/bin/bash
# v0.4c: ruído e deriva de medida por espécie + forma por espécie (retomável)
cd "$(dirname "$0")/../.."
export PYTHONIOENCODING=utf-8
R="validacao/dados_reais/real.csv validacao/dados_reais/real_tracos.npz"
F=validacao/faixa_v04c
echo "etapa 1: espécies $(date)"
for e in Ocimum Mentha Solanum Mimosa Drosera; do
  if [ ! -f $F/e1_$e/calibrado.json ]; then
    py validacao/calibra_faixa.py $R $F/e1_$e --especie $e --inicio $F/inicio.json --membros 32 --rodadas 2 --processos 3 > $F/e1_$e.log 2>&1 &
  fi
done
wait
[ -f $F/calibrado.json ] || py $F/junta.py $F/inicio.json $F/e1_ $F/calibrado.json
echo "etapa 2: validação no teste $(date)"
if [ ! -f $F/final_teste/faixa.json ]; then
  py validacao/valida_faixa.py $R $F/final_teste --membros 80 --processos 14 --parametros $F/calibrado.json > $F/final_teste.log 2>&1
fi
tail -n 14 $F/final_teste.log
echo FIM $(date)
