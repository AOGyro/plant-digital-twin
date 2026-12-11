# Gêmeo digital da interface planta–máquina

Simulação em tempo real, em 3D, da planta, dos estímulos e da cadeia de
medição projetada na monografia. A planta não é um vídeo: o sinal que aparece
no osciloscópio é calculado a cada milissegundo por um modelo de
eletrofisiologia vegetal, e passa pela mesma cadeia do Capítulo 3 (eletrodo de
Randles, INA333, filtro de 10 Hz, ADS122C04 com SINC³ a 20 amostras por
segundo).

## Instalação

Na máquina da apresentação (Windows, Python 3.10 ou superior):

```
instalar.bat
```

Ele cria um ambiente virtual em `.venv`, instala as dependências e roda a
verificação da máquina. Para conferir depois, a qualquer momento:

```
.venv\Scripts\python verifica_maquina.py
```

A verificação diz qual qualidade usar e, em notebook com duas placas de vídeo,
avisa se o Windows entregou a GPU integrada em vez da dedicada.

## Execução

```
executar.bat                      (qualidade média)
executar.bat --qualidade baixa    (máquina mais fraca)
executar.bat --qualidade alta --largura 1920 --altura 1080
```

Requisito gráfico: OpenGL 3.3. Funciona tanto na Intel UHD quanto na GTX 1650.

## Controles

| Ação | Tecla |
|---|---|
| Andar | W A S D, **Shift** corre |
| Subir / descer | Espaço / **Q** |
| Olhar | mouse (cursor preso na janela) |
| Soltar o cursor e mantê-lo solto | **M**; um clique na cena prende de novo |
| Soltar o cursor momentaneamente | segurar **Ctrl** |
| Escolher a ferramenta | **0** olhar (sem ferramenta), **1** mão, **2** bastão isolante, **3** taser, **4** isqueiro, **5** agulha, **6** ventilador, **7** borrifador, **8** regador, **9** lâmpada, **-** sacudir, **=** arrancar folha |
| Intensidade da ferramenta | **roda do mouse** |
| Usar a ferramenta no ponto apontado | botão esquerdo |
| Girar a câmera com o cursor solto | botão direito segurado |
| Menu (planta e método de captura) | **Esc** |
| Prender o eletrodo no ponto apontado | botão do meio |
| Chama (atalho pela cruz) | **F** |
| Choque elétrico (150 µA/cm², o limiar) | **E** |
| Corte | **X** |
| Alvo de temperatura / luz / vento / umidade | **T** / **L** / **V** / **U** (com Shift, diminui) |
| Gaiola de Faraday | **G** |
| Escala vertical do osciloscópio | **Z** e **C**; **B** volta ao automático |
| Base de tempo do osciloscópio | **[** e **]** (0,2 a 20 s/div) |
| Acelerar o tempo | **.** e **,** (×1, ×2, ×5, ×10, ×20) |
| Regenerar a planta | **R** |
| Pausar | **Tab** |
| Sair | **Shift+Esc** (ou o X da janela) |

Os eletrodos e os fios aparecem em 3D (`eletrodos.py`), na disposição de Chatterjee (2017, seção 3.3): arranjo de três eletrodos: referência (agulha verde, com 3 fios) cravada na base do caule, logo acima da terra ("no corpo da planta, perto do solo", e não na terra); grampo cinza (−) no caule, bem acima da referência (cerca de 45 % da altura do caule, ~25 cm na planta padrão); grampo vermelho (+) no ponto de medida, junto da folha/pecíolo. Os três fios saem em leque, sem se sobrepor. Os fios curvos vão ao bloco de bornes na placa; mudam na hora com a escolha de fios, material, gel e medida do menu (Esc) e com o botão do meio. O modelo só tem posição para o eletrodo + (centro do segmento, `app.eletrodo`); o sinal é V_e contra o repouso, então a posição do − e da referência é só ilustrativa (2 ou 3 fios só muda o acoplamento de rede em 20 dB, `aquisicao.Captura.f_rede`). A constante `REF_NA_TERRA = True` em `eletrodos.py` troca o desenho para a variante com − e referência como hastes na terra do vaso (`capturas/eletrodos_3fios_solo.png`). `captura_eletrodos.py` gera `capturas/eletrodos_2fios.png` e `eletrodos_3fios.png`.

Com uma ferramenta na mão o cursor fica solto: você aponta clicando, e não
pela cruz do centro. Para girar a câmera sem largar a ferramenta, segure
**Ctrl** ou o **botão direito** — ou escolha a ferramenta **0** (olhar), que
prende o cursor e devolve a câmera ao mouse.

Enquanto o cursor está solto aparece um aviso no alto da tela, as barras do
painel **AMBIENTE** aceitam clique e arraste, e o mouse não gira mais a câmera.
Clicar em qualquer ponto da cena — fora dos painéis — prende o cursor outra vez.
Por isso o Esc não fecha mais o programa: quem fecha é **Shift+Esc**.

O sinal vegetal caminha a milímetros por segundo: um estímulo a 30 cm do
eletrodo leva mais de um minuto para chegar. Por isso existem o relógio
acelerado (**.** e **,**, que aparece como "tempo ×N" no canto do painel) e o
aviso que estima a chegada — ao aplicar um estímulo, a tela informa quantos
centímetros a frente tem de percorrer e em quantos segundos deve chegar. A
aceleração aumenta o passo de integração, que é estável até 5 ms (verificado);
ela muda o relógio da simulação, não o modelo.

As barras do painel **AMBIENTE** têm duas colunas: a azul é o **alvo** e a
laranja é a **taxa de variação**. A planta responde à variação, não ao valor:
um resfriamento rápido dispara potencial de ação, enquanto o mesmo resfriamento
lento só desloca a linha de base.

## As ferramentas de interação

O inventário tem só ferramentas de **interação**. O jeito de medir não é
ferramenta de mão: está no menu do **Esc**. A roda do mouse ajusta a
intensidade da ferramenta selecionada, e ela aparece ao lado do nome.

| Ferramenta | O que faz no modelo | O que se vê |
|---|---|---|
| Mão | toque: canais mecanossensíveis no ponto, com a força escolhida | — (o ruído de rede sobe enquanto a mão está em contato) |
| Bastão isolante | o mesmo toque, com a mão fora do caminho | o traço fica limpo: o acoplamento de rede cai 25 vezes |
| Taser | descarga de 50 a 800 µA/cm² por 250 ms; o limiar do modelo é 150 | faísca azulada no ponto e nos segmentos a menos de 12 cm |
| Isqueiro | dose térmica enquanto o botão fica preso; cada dose lança um VP | brasa piscando e carbonização que avança e fica |
| Agulha | perfuração: AP no ponto e VP menor que o do corte | marca escura de necrose no ponto |
| Ventilador | define o alvo de vento; a planta responde à variação | a folhagem balança na direção do vento |
| Borrifador | sobe a umidade do ar | muda a impedância de contato e o ruído do eletrodo |
| Regador | água no solo: onda hidráulica saindo da raiz | a terra escurece e fica reflexiva; a folhagem ganha verde |
| Lâmpada | define o alvo de luz | transitório ao acender e ao apagar |
| Sacudir | mecanossensíveis em todos os segmentos, pesados pela altura | a planta verga e oscila a 1,7 Hz, assentando em ~6 s |
| Arrancar folha | ferimento no ramo, e a folha sai do circuito elétrico | cai, amarelece e rebrota 18 s depois |

O ruído de rede só entra enquanto a ferramenta está em contato: a mão acopla
como o dedo, o isqueiro e a agulha como a ponta de prova, e as ferramentas de
ambiente não acoplam nada.

## O menu do Esc

**Esc** abre o menu, que tem duas escolhas.

**A planta.** Cinco espécies do conjunto de gravações: manjericão, hortelã,
tomate, mimosa e orvalhinha. Cada uma muda o porte e a ramificação e traz a
velocidade de condução medida para ela quando o artigo a publica — tomate
9 mm/s, mimosa 8 mm/s, orvalhinha 3,2 mm/s; as demais ficam em 5 mm/s.

**O método de captura.** Material do eletrodo (prata/AgCl, cobre ou ouro),
com ou sem gel, dois ou três fios, medida de superfície ou intracelular. A
cadeia é remontada a cada escolha, e o rodapé do menu mostra o efeito em
números: ruído, deriva, acoplamento de rede e amplitude do sinal, todos em
relação à cadeia da monografia (prata, com gel, três fios, superfície).

| Escolha | Por quê |
|---|---|
| Prata (Ag/AgCl) | eletrodo reversível: a troca de Cl⁻ fixa a meia-célula, e a deriva é a menor |
| Cobre | meia-célula mal definida sobre tecido vegetal, com corrosão: deriva de ordens de grandeza maior |
| Ouro | inerte, mas polarizável: pouca deriva e impedância alta em frequência baixa |
| Sem gel | a resistência de espalhamento triplica, e o ruído térmico vai com a raiz dela |
| Dois fios | sem referência ativa, o acoplamento de rede sobe 20 dB |
| Intracelular | o microeletrodo vê o potencial de membrana inteiro, mas a impedância da ponta multiplica o ruído |

Os multiplicadores dos materiais são **estimativas declaradas**, de ordem de
grandeza: servem para mostrar a consequência de cada escolha, não substituem
uma caracterização.

### A aparência de cada espécie

Cada espécie tem desenho próprio (`visual.py`), feito em cima da MESMA
árvore física: o visual só lê os segmentos, não muda posição, comprimento,
pai nem raio de nada que a fisiologia usa (`testa_geometria_fisica.py`
confere bit a bit). Referências consultadas estão citadas no cabeçalho de
`visual.py` (Wikipedia de cada espécie, Virginia Tech SPES-508 para o
tomate, Carlton Carnivores e Plazi para *Drosera communis*, American
Naturalist 2011 para a reabertura da mimosa).

| Espécie | Caule | Folha | Detalhes |
|---|---|---|---|
| Manjericão | quadrado, verde | par oposto, oval, lisa, lustrosa, em concha | espigas de flores brancas |
| Hortelã | quadrado, arroxeado embaixo | par oposto, lanceolada, serrilhada, enrugada, fosca | espigas lilás |
| Tomate | redondo, com pelos | composta pinada: 3 pares de folíolos serrilhados e irregulares, intercalares pequenos e terminal, ráquis arqueada | cimeiras de flores amarelas pendentes |
| Mimosa | fino, avermelhado, com acúleos | bipinada: pecíolo longo, 2 pares de pinas (às vezes 1) em leque, 7 a 15 pares de folíolos por pina | capítulos rosa |
| Orvalhinha | roseta rente ao chão (forma física desde 2026-11-12) e haste floral fina | colher na ponta de pecíolo fino avermelhado, tentáculos vermelhos com gota de mucilagem brilhante | flor branca e botões no alto da haste |

O que não está no grafo elétrico é decoração e acende junto com o segmento
que a sustenta: a folha oposta do manjericão e da hortelã (o L-system gera
folhas isoladas), flores, pelos e acúleos. Decoração não é clicável. Na
orvalhinha não há decoração na roseta: desde 2026-11-12 a forma física dela
é a roseta (`planta.gera_roseta`), e cada lâmina é um segmento-folha de
verdade, clicável, que recebe o AP.

**A orvalhinha também se mexe.** Quando o AP chega na lâmina ou no pecíolo
que a sustenta, os tentáculos se curvam para o centro da folha em onda, da
base (por onde o AP chega) para a ponta, em 4 s; a lâmina se enrola
parcialmente sobre a nervura em 20 s, levando tentáculos e gotas junto.
Fica fechada até 35 s depois do último AP e reabre: tentáculos em 75 s,
lâmina em 80 s. **Tudo encurtado**: na planta real os tentáculos levam
minutos, a folha leva de ~30 min (*D. capensis*) a horas para enrolar e
reabre depois da digestão (horas a dias). A gota é mucilagem —
polissacarídeos ácidos com enzimas digestivas (protease, esterase,
fosfatase, quitinase) —, não néctar. O tentáculo tocado dispara potenciais
de ação que precedem a curvatura (WILLIAMS; PICKARD, 1972); os
tentáculos-catapulta de *D. glanduligera* são a exceção rápida, 75 ms
(POPPINGA et al., 2012). Não confundir com a *Dionaea*, armadilha de mola
que fecha em menos de 1 s. Fontes completas no cabeçalho de `visual.py`;
`captura_drosera.py` grava a sequência e confere o movimento.

**A mimosa se mexe.** Quando o potencial de ação chega na folha (o
segmento da folha ou o ramo que a sustenta cruza o limiar de disparo), os
folíolos dobram para cima aos pares, em sequência da base para a ponta de
cada pina, as pinas se juntam e o pecíolo cai no pulvino da base. Fecha em
1,5 s (real: 1 a 3 s). Fica fechada 4 s depois do último AP e reabre em
45 s, com o pecíolo voltando em 55 s — **encurtado de propósito**: a
planta real leva de 15 a 30 minutos, o que não daria para ver no
simulador. Os tempos são de tempo simulado, então a aceleração (`.` e `,`)
vale aqui também. No escuro (luz abaixo de 15 %) ela também fecha, mais
devagar (movimento de "sono"). O movimento só LÊ a fisiologia
(`fisio.ultimo_disparo`, `fisio.t`, `fisio.amb.luz`); `captura_mimosa.py`
confere que o Em é o mesmo com e sem ele.

Custo: na qualidade média a planta tem de 3 mil (orvalhinha) a 50 mil
(mimosa) triângulos, contra 0,5 a 3 mil do desenho antigo; na baixa, 3 a
9 mil. A malha leva de 5 a 40 ms para ser montada, na thread de carga.

## O que as três ferramentas mudam

| Ferramenta | Ruído de rede | Sinal |
|---|---|---|
| Dedo | máximo: o corpo é uma antena de 60 Hz (1.467 µVrms, o valor medido na Seção 5.6) | estimula mecanicamente onde toca |
| Ponta de prova na mão | mesmo acoplamento de rede | mede onde a ponta encosta; num ramo não estimulado o sinal chega atenuado e atrasado |
| Bastão plástico | 25 vezes menor: a mão fica fora do caminho | o mais limpo dos três |

A tecla **G** liga a gaiola de Faraday e reduz o acoplamento mais 25 vezes, o
que reproduz na tela o resultado da Seção 4.2.1.

## Bateria de ensaios (gerar dados)

`ensaios.py` roda a simulação sem janela e grava dados rotulados: para cada
ambiente, percorre todas as ferramentas de toque, repete N vezes e guarda a
série que o eletrodo mediu junto com a configuração que a produziu.

```
executar.bat ensaios.py                          (20 repetições, 3 ambientes)
python ensaios.py --repeticoes 5 --ambientes 1 --processos 4
python ensaios.py --todas        (inclui ventilador, borrifador, regador, lâmpada)
```

O primeiro ambiente é a referência (22 °C, luz plena, sem vento, 60 % de
umidade); os seguintes são sorteados. Saída em `ensaios/`:

| Arquivo | O que tem |
|---|---|
| `tudo.csv` | todas as amostras de todos os ensaios |
| `por_teste/<ferramenta>__<ambiente>.csv` | um arquivo por teste específico |
| `resumo.csv` | uma linha por repetição: amplitude, latência, ruído, SNR, distância, nº de ondas |

As colunas de configuração (ferramenta, intensidade, ambiente, método de
captura, espécie, semente, distância, velocidade de condução) aparecem em
**cada linha**, para o arquivo ser autossuficiente.

**Variabilidade entre repetições.** O modelo é determinístico fora do ruído, e
o ruído do conversor quase não muda de uma semente para outra: sem variar mais
nada, as 20 amostras de uma situação sairiam idênticas e não serviriam para
treinar nada. Então cada repetição sorteia, dentro de faixas declaradas no
próprio arquivo, a distância do estímulo ao eletrodo, a intensidade da
ferramenta e a velocidade de condução daquela planta — e **grava os três no
CSV**, de modo que qualquer linha pode ser reproduzida.

A janela de gravação acompanha a distância: a frente anda a milímetros por
segundo, então um alvo a 30 cm só chega ao eletrodo depois de um minuto.

## O modelo de planta

Cada segmento de ramo é uma célula excitável. O mecanismo é o da Seção 2.1:

1. a despolarização abre canais de Ca²⁺;
2. o Ca²⁺ citosólico abre canais de Cl⁻ e inibe a H⁺-ATPase — é esse par que
   produz a despolarização grande;
3. canais de K⁺ lentos repolarizam;
4. enquanto o Ca²⁺ não é removido, a célula fica refratária.

A frente do AP **não** é levada pelo acoplamento entre nós, e sim por um
agendador: quem dispara marca os vizinhos para dispararem depois de
`distância / v_ap`, com `v_ap` = 5 mm/s. A razão é de escala: a velocidade
medida em planta é de milímetros por segundo, o que corresponde a dezenas de
milissegundos entre células de 100 µm; como aqui cada nó tem centímetros, o
acoplamento elétrico levaria a frente de um nó ao outro quase
instantaneamente — e foi exatamente o que aconteceu na primeira versão, que
propagava a cerca de 1 m/s. O acoplamento ficou abaixo do limiar de
propagação (0,08 mS/cm²) e serve agora só para o espalhamento subliminar que
o eletrodo de superfície enxerga.

Duas escolhas vêm de Sukhov et al. (2011): a H⁺-ATPase é **eletrogênica**
(potencial de equilíbrio ΔG_ATP/F + E_H ≈ −575 mV, que é o que mantém a célula
em −155 mV), e o potencial de membrana é resolvido na **forma estacionária**,
com os vizinhos entrando na mesma equação — sem isso o passo de integração
teria de ser de microssegundos.

O potencial de variação não é um potencial de ação que viaja: é uma onda
hidráulica pelo xilema, que perde amplitude com a distância e, ao chegar,
inibe a bomba e despolariza lentamente.

### O que o modelo entrega (medido em `testa_fisiologia.py`)

| Grandeza | Modelo | Literatura / monografia |
|---|---|---|
| Potencial de repouso | −153 mV | −120 a −180 mV |
| Amplitude do AP (intracelular) | ~170 mV | 50 a 100 mV (Seção 2.2); até ~150 mV em espécies de repouso muito negativo |
| Largura do AP no eletrodo | 1,5 s | mediana 2,41 s, quartis 0,91 a 4,95 s (180 respostas da Libreria) |
| Subida 10–90 % no eletrodo | 0,85 s | mediana 2,22 s, quartis 0,91 a 4,58 s (idem) |
| Velocidade de propagação | 5,0 mm/s no ramo (3,5 mm/s em linha reta) | 2 a 9 mm/s (Madariaga et al., 2024) |
| AP no eletrodo | 8,0 mV | 8 mV no sinal sintético do Capítulo 3 |
| Comparação completa | ver `validacao/` | 171 respostas reais, com o mesmo extrator |
| VP: largura | ~50 s | dezenas de segundos |
| Limiar | existe (força 0,4 não dispara; 0,6 dispara) | tudo-ou-nada |

### Simplificações declaradas

* fluxos passivos por lei de Ohm, não pela equação de Goldman-Hodgkin-Katz;
* só o Ca²⁺ citosólico é dinâmico; K⁺, Cl⁻ e H⁺ ficam fixos;
* sem difusão de íons pelo apoplasto;
* um nó por segmento de ramo, não uma malha de células de 100 µm;
* a amplitude intracelular do AP fica acima da faixa citada na Seção 2.2;
* a placa do front-end é uma representação: o projeto tem esquemático, não
  layout de PCB, então os blocos são posicionados por aproximação;
* o balanço da sacudida é um modo único de 1,7 Hz amortecido, não uma análise
  modal da haste;
* a carbonização e a rebrota em 18 s são tempos de cena, escolhidos para caber
  numa apresentação: a planta real levaria semanas.

## Arquivos

| Arquivo | O que faz |
|---|---|
| `fisiologia.py` | modelo elétrico da planta |
| `planta.py` | L-system: gera a malha 3D e o grafo elétrico |
| `aquisicao.py` | eletrodo, amplificador, filtro, conversor, ruído e rede |
| `render.py` | OpenGL 3.3: câmera, shaders, cena |
| `visual.py` | aparência de cada espécie e movimento da folha da mimosa (só desenho) |
| `testa_geometria_fisica.py` | prova que o visual não mexeu na geometria da física |
| `captura_especies.py` | grava `capturas/especie_*.png` e mede o fps de desenho |
| `captura_mimosa.py` | grava `capturas/mimosa_toque.png` e confere o movimento |
| `captura_drosera.py` | grava `capturas/drosera_toque.png` e confere o movimento da orvalhinha |
| `hud.py` | osciloscópio, barras do ambiente, inventário |
| `app.py` | laço principal, entrada do teclado e do mouse |
| `testa_fisiologia.py` | mede o modelo e compara com a literatura |
| `testa_entrada.py` | confere o cursor, as barras e a câmera sem abrir janela |
| `testa_eventos.py` | aplica as cinco ferramentas de evento e confere resposta e animação |
| `ensaios.py` | bateria parametrizada que gera os CSV de dados |
| `ferramentas.py` | a tabela de ferramentas, usada pelo app e pela bateria |
| `validacao/mede_real.py` | mede as respostas das gravações reais da Libreria |
| `validacao/mede_gemeo.py` | mede o gêmeo com o mesmo extrator |
| `validacao/compara.py` | monta a tabela e a figura de comparação |
| `roteiro_demo.py` | captura uma imagem sem abrir janela (para figuras) |
| `captura_eventos.py` | grava `eventos.png`: painel com os quatro efeitos |
| `verifica_maquina.py` | confere a máquina e recomenda a qualidade |

## Referências do modelo

* MADARIAGA, D.; ARRO, D.; IRARRÁZAVAL, C.; SOTO, A.; GUERRA, F.; ROMERO, A.;
  OVALLE, F.; FEDRIGOLLI, E.; DESROSIERS, T.; SERBE-KAMP, É.; MARZULLO, T. A
  library of electrophysiological responses in plants — a model of transversal
  education and open science. *Plant Signaling & Behavior*, v. 19, n. 1,
  2310977, 2024. DOI: 10.1080/15592324.2024.2310977. É a fonte das gravações
  usadas na validação e da velocidade de condução de 2 a 9 mm/s.
* SUKHOV, V.; NERUSH, V.; ORLOVA, L.; VODENEEV, V. Simulation of action
  potential propagation in plants. *Journal of Theoretical Biology*, v. 291,
  p. 47-55, 2011. DOI: 10.1016/j.jtbi.2011.09.019.
* Modelo Hodgkin-Huxley de potencial de ação vegetal (condutâncias e
  potenciais de equilíbrio), arXiv:2512.15236.
* Demais parâmetros: Capítulos 2 a 5 desta monografia.
