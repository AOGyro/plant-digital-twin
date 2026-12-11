# Validação do gêmeo contra gravações reais

O gêmeo é comparado com a **Libreria** de MADARIAGA, D. *et al.* *A library of
electrophysiological responses in plants — a model of transversal education and
open science.* **Plant Signaling & Behavior**, v. 19, n. 1, 2310977, 2024.
DOI: 10.1080/15592324.2024.2310977.

São 105 gravações de Plant SpikerBox com marcador de estímulo, de 20 espécies,
com o notebook de análise dos próprios autores. O conjunto não está versionado
aqui (são centenas de MB de `.wav`): aponte os scripts para a pasta onde ele
estiver.

## Versão atual (novembro de 2026)

O que mudou desde a primeira rodada, descrita mais abaixo como histórico:

* **Protocolo do artigo.** O estímulo vai numa folha sorteada e o eletrodo
  no caule ou pecíolo a 3 ou 8 cm dela pelo tecido (`mede_gemeo.eletrodo_e_alvo`,
  caminho mínimo no grafo fino).
* **Amplificador do Plant SpikerBox simulado**
  (`mede_gemeo.amplificador_spikerbox`). Os valores vêm do esquemático
  PSBV0.24 da Backyard Brains:
  * passa-altas de 1ª ordem em 0,072 Hz (220 µF com 10 kΩ, τ = 2,2 s);
  * passa-baixas de 1ª ordem em 8,84 Hz (180 kΩ em paralelo com 100 nF);
  * ganho 72;
  * conversor de 10 bits em 5 V.

  O passa-altas apaga o VP lento nas gravações reais. Sem ele, o gêmeo dava
  pulsos de 20 a 30 s onde o real tem de 1 a 7 s.
* **Canais mecanossensíveis como condutância** com reversão em 0 mV
  (`fisiologia.G_MEC`, `E_MEC`). Antes o toque empurrava a membrana acima de
  0 mV.
* **Calibração por espécie** (`calibra_spearman.py --especie`), partindo dos
  valores padrão. O objetivo é a mediana, por gravação, de ρ de Spearman
  menos o erro absoluto médio (EAM) entre os traços normalizados: o ρ sozinho
  não distingue um pulso de 3 s de um de 30 s. Há 10 parâmetros na busca;
  RECRUTA_TOTAL ficou fora, porque abaixo do padrão o AP para de se propagar.
* **Teste em conjunto separado** (`correlacao.py --divisao`): 3 gravações
  por espécie calibram, e o resto testa em 5 lotes de plantas.
* **Validação cruzada** em Mimosa e Drosera (`valida_cruzada.py`). Com 9 e 10
  gravações, calibrar com 3 sobreajustou. Cada espécie é calibrada 3 vezes,
  cada uma sem um terço das gravações, e a média das partes decide entre os
  parâmetros calibrados e os padrão.
* **Depuração etapa a etapa** (`depura_cadeia.py`, gancho `Planta.depura` em
  `fisiologia.py`). Imprime as variáveis internas em cada etapa, do repouso
  à análise, e as confere contra um mapa teórico (`MAPA_TEORICO.md`).
  `diagnostico_forma.py` separa a largura do pulso entre membrana, vista e
  eletrodo.

Cadeia inteira (calibração, gravação em `planta.py`, teste e
reprodutibilidade):

```
python validacaooda_validacao_completa.py validacao\dados_reaiseal.csv validacao\dados_reaiseal_tracos.npz --de-padrao
python validacaoalida_cruzada.py          validacao\dados_reaiseal.csv validacao\dados_reaiseal_tracos.npz
```

`dados_reais/` guarda as medidas extraídas da Libreria (`real.csv`) e os
traços normalizados (`real_tracos.npz`), para rodar sem os `.wav`.

## Como rodar (primeira rodada)

```
python validacao\mede_real.py  "CAMINHO\PARA\Libreria"  real.csv
python validacao\mede_gemeo.py "."                      gemeo.csv  3
python validacao\compara.py    real.csv gemeo.csv comparacao.png comparacao.md
```

Precisa de `pandas` e `matplotlib` além do que o gêmeo já usa.

## O método

`mede_real.py` repete o pipeline do notebook dos autores — decimação,
passa-baixas de 4ª ordem, janela a partir do marcador de estímulo, subtração da
linha de base de 1 s e normalização pelo pico — e acrescenta o que falta para
julgar **velocidade**: latência até o pico, subida de 10 a 90 %, largura a meia
altura, queda até 50 % e volta a 20 %. Mantém o critério de artefato do artigo
(descarta picos mais estreitos que 0,25 s, que são toques no fio) e exige o
pico cinco vezes acima do ruído da linha de base.

`mede_gemeo.py` roda o modelo, passa o traço do eletrodo pelo **mesmo**
tratamento e extrai as **mesmas** características, com o mesmo código.

`compara.py` monta a tabela e desenha as curvas alinhadas ao pico, como a
Figura 3 do artigo.

## O que comparar — e o que não comparar

* **Amplitude em volts não dá para comparar.** O artigo diz, com todas as
  letras, que o amplificador deles não permite reportar o valor absoluto
  ("we cannot as yet report the true mV values"). Os traços reais estão em
  contagens do conversor; por isso a comparação de forma é feita com as curvas
  normalizadas pelo pico.
* **Latência não é propriedade do modelo**: depende da distância entre o ponto
  estimulado e o eletrodo, que as gravações não registram. A comparação justa é
  a **velocidade de condução**, e para ela o artigo dá o número: ~2 a 9 mm/s
  (orvalhinha 3,2; tomate ~9 com chama; mimosa ~8 ao toque).
* **Forma** (subida, largura, queda) compara-se direto, e é o que a figura
  mostra.

## O resultado da primeira rodada (histórico)

`comparacao.md` e `comparacao.png` são a saída da última rodada: 180 respostas
reais contra 18 do gêmeo.

| Grandeza | Real (mediana [quartis]) | Gêmeo | Dentro dos quartis |
|---|---|---|---|
| velocidade de condução | 2 a 9 mm/s (do artigo) | 4,1 mm/s | sim |
| largura a meia altura | 2,41 s [0,91–4,95] | 2,54 s | sim (razão 1,06) |
| queda até 50 % | 1,39 s [0,51–2,72] | 0,87 s | sim |
| volta a 20 % do pico | 2,35 s [0,85–5,51] | 1,38 s | sim |
| subida 10–90 % | 2,22 s [0,91–4,58] | 5,3 s | **não: lenta demais** |

Erro rms entre as curvas médias, na janela de −1 a +6 s: **0,137**.

Este é o modelo no **grafo fino** (nós de 1 cm) com eletrodo local
(λ = 1 cm). Uma versão anterior, no grafo grosso, tinha erro menor (0,094),
mas por um motivo errado: com segmentos de 5 a 11 cm o eletrodo via
praticamente um nó só, e em plantas pequenas isso produzia um pico falso no
instante do estímulo vindo de um nó a 8 cm e uma escada de degraus nas
respostas de VP — artefatos que a média de poucas plantas da validação não
mostrava. A largura do pico é que fixou o alcance do eletrodo: a 5 mm/s, os
2,4 s medidos correspondem a ~1 cm, coerente com um eletrodo de pino como o
do SpikerBox.

A janela da vista do eletrodo foi testada em 0,5; 0,7 e 1,0 vez o tempo de
travessia de um nó. Com 0,5 todas as métricas caem nos quartis, mas volta um
segundo pico e o erro da curva sobe para 0,196. Ficou 1,0: é a escolha com
justificativa física (só essa janela faz a fileira de APs dos nós somar uma
onda contínua), dá pico único e a largura bate com a mediana real.

Duas ressalvas honestas:

* **A latência não entra na tabela como comparação**, pelo motivo acima: no
  gêmeo ela é a distância escolhida dividida pela velocidade; nas gravações a
  distância não está anotada.
* **A subida é lenta demais** (5,3 s contra 2,2 s). A causa provável é a
  cauda longa do núcleo exponencial do eletrodo, exp(−d/λ): a 2 cm ele ainda
  pesa 13 %, então o eletrodo "vê a frente chegando" de longe. Um núcleo de
  queda mais rápida é o próximo teste.
* **Respostas repetidas** existem dos dois lados: 45 % das respostas reais têm
  um segundo pico acima de 30 % do primeiro (mediana de 5,7 s depois). No
  gêmeo elas aparecem perto da ferida, onde o VP é forte o bastante para
  disparar AP — longe dela o VP ficou subliminar, como na literatura.

## O que esta validação mudou no modelo

1. A velocidade de propagação era de cerca de **1 m/s** — instantânea na escala
   de uma planta de bancada. Passou a **5 mm/s**: a frente é agendada nó a nó
   com atraso igual à distância dividida pela velocidade, e o acoplamento
   elétrico entre nós ficou abaixo do limiar de propagação.
2. A frente **ricocheteava** entre nós vizinhos e a planta disparava para
   sempre, um pico a cada 14 s. Cada onda passou a ter um número, e um nó só é
   recrutado uma vez por onda.
3. A subida no eletrodo era um **degrau** de 0,1 s. A frente passou a recrutar
   o nó em rampa, que é o que um nó de centímetros representa: a frente varre
   esse tecido célula a célula.
4. A largura do pico foi acertada pela constante de inativação do canal de
   Ca²⁺, e o alcance espacial do eletrodo caiu de 10 cm para 4 cm — com 10 cm
   o eletrodo somava ramos que a onda só percorria depois.
