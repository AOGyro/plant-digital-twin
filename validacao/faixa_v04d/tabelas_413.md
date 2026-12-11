[TAB: Modelo e referência entre plantas reais no grupo de teste {#validacao_faixa}]

| Espécie | Gravações | CRPS, modelo | CRPS, referência | Cobertura, modelo | Cobertura, referência | ρ com a mediana, modelo | ρ, referência |
|---|---|---|---|---|---|---|---|
| *Ocimum* (manjericão) | 10 | 0,357 | 0,349 | 0,61 | 0,69 | 0,47 | 0,46 |
| *Mentha* (hortelã) | 8 | 0,175 | 0,185 | 0,73 | 0,74 | 0,77 | 0,77 |
| *Solanum* (tomate) | 8 | 0,203 | 0,173 | 0,91 | 0,88 | 0,75 | 0,64 |
| *Mimosa pudica* | 3 | 0,173 | 0,181 | 0,67 | 0,50 | 0,32 | 0,48 |
| *Drosera* (orvalhinha) | 5 | 0,331 | 0,353 | 0,72 | 0,79 | 0,70 | 0,69 |
| **Todas** | **34** | **0,258** | **0,255** | **0,73** | **0,75** | **0,63** | **0,61** |

[TAB: Fração da variância que ocorre dentro da mesma planta {#variancia_dentro}]

| Espécie | Largura do pulso, modelo | Subida, modelo | Dados reais (PlantID) |
|---|---|---|---|
| *Ocimum* (manjericão) | 0,91 | 0,90 | 0,80 a 0,85 |
| *Mentha* (hortelã) | 0,94 | 0,92 | não disponível |
| *Solanum* (tomate) | 0,73 | 0,72 | 0,81 a 0,83 |
| *Mimosa pudica* | 0,80 | 0,91 | não disponível |
| *Drosera* (orvalhinha) | 0,85 | 1,00 | não disponível |

[TAB: Parâmetros de variabilidade calibrados {#variabilidade_calibrada}]

| Parâmetro | Nível | O que sorteia | Valor |
|---|---|---|---|
| CV_INDIVIDUO | planta | fisiologia de cada planta (coeficiente de variação) | 0,125 |
| CV_VEL | planta | velocidade de condução | 0,300 |
| CV_ELETRODO | planta | contato do eletrodo | 0,300 |
| CV_TECIDO | planta | propriedades do tecido por nó | 0,075 |
| CV_ARESTA | planta | acoplamento entre nós | 0,250 |
| CV_ESTADO | ensaio | estado fisiológico no dia do ensaio | 0,250 |
| CV_ESTIMULO | ensaio | intensidade do estímulo | 0,300 |
| CV_LOCAL | ensaio | distância entre estímulo e eletrodo | 0,400 |
| CV_RECRUTA | ensaio | duração do recrutamento de cada nó | 0,300 |
| RUIDO_MV | ensaio | ruído de membrana (mV) | 1,500 |
| RUIDO_ALFA | medida | inclinação do ruído de medida 1/f^α | 1,750 |
