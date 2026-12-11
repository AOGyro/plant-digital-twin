#!/bin/bash
# v0.4: linha de base estocástica, calibração global da variabilidade e
# calibração das médias de cada espécie (em paralelo)
cd "$(dirname "$0")/../.."
export PYTHONIOENCODING=utf-8
R="validacao/dados_reais/real.csv validacao/dados_reais/real_tracos.npz"
F=validacao/faixa_v04
py validacao/valida_faixa.py $R $F/base_v04_sem_calibrar --membros 40 --processos 14 > $F/base_v04_sem_calibrar.log 2>&1
py validacao/calibra_faixa.py $R $F/cal_global --membros 24 --rodadas 1 --processos 14 > $F/cal_global.log 2>&1
for e in Ocimum Mentha Solanum Mimosa Drosera; do
  py validacao/calibra_faixa.py $R $F/cal_$e --especie $e --inicio $F/cal_global/calibrado.json \
     --membros 24 --rodadas 2 --processos 3 > $F/cal_$e.log 2>&1 &
done
wait
echo FIM
