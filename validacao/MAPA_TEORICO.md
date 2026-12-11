# Mapa teórico da cadeia do gêmeo e onde ela se desviava

Roteiro: `validacao/depura_cadeia.py` (variáveis impressas em cada etapa e
instante; gancho `Planta.depura` em `fisiologia.py`). Saídas completas em
`validacao/depuracao/` e `validacao/depuracao_*.txt`.

Cada ensaio: uma folha estimulada (chama ou toque), eletrodo no caule ou pecíolo
a 3 cm pelo tecido, semente 200, parâmetros padrão.

## Etapas e faixa esperada

| Etapa | O que é | Esperado | Fonte da faixa |
|---|---|---|---|
| E1 | repouso do nó estimulado | Em −200 a −120 mV; Ca²⁺ 0,05 a 0,2 µM; bomba plena | Sukhov et al. (2011) |
| E2 | excitação | Em máximo acima de −40 mV (limiar) e abaixo de E_Ca; amplitude 50 a 150 mV; Ca²⁺ de pico 0,5 a 10 µM | AP vegetal, Sukhov et al. (2011) |
| E3 | duração do AP na membrana | largura ≤ 1,2 × mediana real no eletrodo | o eletrodo só alarga |
| E4 | repolarização (20 s) | toque: volta ao repouso; chama: até +80 mV (VP dura minutos) | fisiologia do VP |
| E5 | propagação | chegada ≈ distância / v_ap (0,7 a 1,6 ×) | Madariaga et al. (2024) |
| E6 | AP no nó do eletrodo | como E3 | — |
| E7 | eletrodo bruto | ≤ 1,5 × quartil superior real | antes do amplificador |
| E8 | amplificador | resto 6 s depois do pico dentro dos quartis reais | Plant SpikerBox: 0,072 a 8,84 Hz, 1ª ordem, ganho 72 (esquemático PSBV0.24) |
| E9 | análise | largura, subida 10–90 % e resto em +6 s dentro dos quartis reais | `real.csv`, `real_tracos.npz` |

## O que a depuração encontrou

| Etapa | Antes | Causa | Correção | Depois |
|---|---|---|---|---|
| E8–E9 | pulso final de 22 a 34 s (chama) contra 1 a 7 s no real | o gêmeo não simulava o amplificador: o passa-altas de 0,072 Hz (τ = 2,2 s) do SpikerBox apaga o VP no real e não no gêmeo | `mede_gemeo.amplificador_spikerbox`: filtros causais de 1ª ordem com os valores do esquemático, ganho 72, contagens de 10 bits | 2,1 a 8,2 s |
| E2 | nó tocado a +22..+32 mV, amplitude 175 mV | o estímulo mecânico entrava como corrente sem reversão (55·mec) | canais mecanossensíveis como condutância com reversão em 0 mV (`G_MEC`, `E_MEC`) | −11 a −14 mV, 140 mV |
| E5 | AP não chegava ao eletrodo (toque em Mentha e Mimosa) ou chegava 3,5× atrasado (chama em Mimosa: era o VP) | a calibração anterior baixou RECRUTA_TOTAL da Mimosa para 1,04; abaixo do padrão a frente não recruta o nó seguinte | RECRUTA_TOTAL fora da busca (AP é tudo ou nada) | chega em 1,1 a 1,2× o previsto em todos |
| E9 subida | 3 a 8 s contra 0,2 a 5 s no real | eletrodo de alcance 1 cm vê a frente chegando; recrutamento de 1,2 s | ficou para a calibração, que agora inclui a forma | em recalibração |
| Calibração | só ρ de Spearman | ρ não distingue um pulso de 3 s de um de 30 s | objetivo = ρ − erro absoluto médio entre os traços normalizados | em recalibração |

## O que continua fora e por quê

O toque do gêmeo termina abaixo da linha de base depois do pulso (−0,3 a −0,5 do
pico em +6 s); o real fica entre −0,2 e +0,4. O passa-altas produz esse
afundamento quando não há componente lento sob o AP. O real tem uma cauda lenta
positiva, e a chama do gêmeo, que lança o VP, também (+0,01 a +0,39). As
gravações da Libreria não dizem qual estímulo produziu cada resposta, então não
há base para dar um VP ao toque; fica como limitação declarada.

## Depois da calibração por espécie (2026-11-13)

Mesma cadeia, semente 200, eletrodo a 3 cm, com os parâmetros calibrados de
cada espécie (`validacao/depuracao_calibrado.txt`). Só a etapa final (E9) é
comparada com as gravações; E3 na chama fica longo por construção, porque o
nó queimado carrega o VP, que dura minutos.

| Espécie | Estímulo | Largura (s) | Subida 10–90 % (s) | Resto em +6 s |
|---|---|---|---|---|
| Ocimum | chama | 3,9 (real 2,4 a 6,9) | 5,7 (1,2 a 5,3) | +0,19 (0,10 a 0,42) |
| Ocimum | toque | 1,4 | 3,8 | −0,49 |
| Mentha | chama | 5,2 (real 1,9 a 3,8) | 5,6 (1,3 a 5,0) | +0,34 (0,04 a 0,59) |
| Mentha | toque | 1,8 | 6,7 | −0,41 |
| Solanum | chama | 1,5 (real 1,0 a 6,6) | 2,0 (1,7 a 6,7) | −0,07 (−0,13 a 0,33) |
| Solanum | toque | 1,4 | 2,0 | −0,23 |

Antes da calibração a subida ficava entre 3 e 8 s. Agora o Solanum cai
inteiro dentro dos quartis reais. Ocimum e Mentha ficam no limite superior da
subida. O afundamento do toque continua, como explicado acima.

Mimosa e Drosera pioraram no teste quando calibradas com só 3 gravações, sinal
de sobreajuste. Por isso passaram por validação cruzada em 3 partes
(`valida_cruzada.py`). Cada gravação serve de teste uma vez, para uma
calibração que não a viu, e a escolha entre os parâmetros calibrados e os
padrão sai da média dessas partes. As partes incluem as gravações do teste
fixo, então, para essas duas espécies, o número que vale é o da validação
cruzada.
