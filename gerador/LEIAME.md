# Gerador de dados (modo infinito)

Roda o gêmeo digital sem parar, sorteando uma configuração nova a cada ensaio,
e grava cada resultado como **uma linha numa tabela** mais **um arquivo de
áudio** com o sinal medido. Um processo **pai** vigia os **filhos** (as
simulações), reinicia quem cair, leva os dados do buffer para o destino e
regula quantas simulações rodam em paralelo.

## Como rodar

Da pasta `06_GemeoDigital`, com dois cliques:

| Arquivo | O que faz |
|---|---|
| `iniciar.bat` | sobe o gerador **sem janela** e independente de qualquer sessão |
| `situacao.bat` | mostra se está rodando, o ritmo, o que já foi movido e o fim do log |
| `parar.bat` | pede ao pai para parar com calma (encerra os filhos e faz a última mudança) |
| `gerar.bat` | o mesmo gerador numa janela, vendo tudo — mas fechar a janela o derruba |

Todos usam o Python que está em `portatil\python`; não precisa de Python
instalado na máquina.

**Por que sem janela e pelo WMI.** Na primeira rodada o gerador morreu às
13:20 sem nenhum erro: os oito filhos e o pai pararam no mesmo segundo. Ele
tinha sido aberto de dentro de outra sessão e morreu junto com ela. Depois, aberto numa janela, morreu quando a janela foi fechada. O `iniciar.bat`
pede ao serviço WMI do Windows para criar o processo — o pai nasce filho do
WmiPrvSE, não de quem o chamou — e usa o `pythonw.exe`, que não tem console
para ser fechado. Só para com `parar.bat`, com o desligamento da máquina ou
se você encerrar o processo.

**Nunca dois.** Um pai vivo atualiza `estado/pai.json` a cada 30 s. Um segundo
pai que encontre esse arquivo recente se recusa a subir — dois pais usariam os
mesmos números de trabalhador e dois filhos "w00" gravariam no mesmo arquivo.

**Depois de desligar a máquina** é só rodar `iniciar.bat` de novo. A hora que
ficou pela metade é recuperada sozinha: o pai junta os pedaços de CSV que
sobraram e manda tudo para o destino. Batimentos velhos são apagados ao subir
(antes eles faziam o vigia achar que os filhos novos estavam mudos e matá-los
em laço).

O log do pai fica em `<buffer>\estado\pai.log`, com data e hora em cada linha;
o de cada filho, em `<buffer>\estado\wNN.log`.

## Onde ficam os dados

Os caminhos **não estão no código**. Ficam em arquivos de configuração ao lado
deste LEIAME, nesta ordem (o de baixo vence):

| Arquivo | Vale para |
|---|---|
| valores de fábrica (`comum.PADRAO`) | qualquer máquina: `dados/` e `dados_enviados/` aqui dentro |
| `config.json` | todas as máquinas que usarem esta pasta |
| `config.<COMPUTADOR>.json` | só a máquina com esse nome (`echo %COMPUTERNAME%`) |

Assim a pasta pode sincronizar entre computadores (OneDrive, pendrive) sem que
os discos de um quebrem o outro. No desktop do autor, o arquivo `config.<COMPUTADOR>.json`
manda o buffer para um disco local e o destino para uma pasta sincronizada.
(O buffer era o `H:`; em 2026-11-06 às 00:50 o Windows registrou "disco 3
removido inesperadamente" — o disco caiu da conexão por quatro segundos e o
gerador morreu com o I/O. O NTFS o declarou íntegro, mas o buffer foi para o
`E:`, outro disco físico.)
Para outra máquina, copie `config.exemplo.json` para
`config.<NOME>.json` e ajuste; caminho relativo conta a partir desta pasta.

## Organização

```
<buffer ou destino>/
    2026-11-05T14/                    uma pasta por hora
        indice_2026-11-05T14.csv      a tabela da hora
        audio/2026-11-05T14_w03_000127.wav
    2026-11-05T15/
    ...
```

A estrutura é **idêntica** no buffer e no destino, então o caminho do áudio
gravado na tabela (`audio/<id>.wav`, relativo à pasta da hora) vale nos dois.

Durante a hora, cada filho escreve o próprio pedaço (`parcial_<hora>_wNN.csv`),
sem disputar arquivo. Quando a hora termina, o pai junta os pedaços num único
`indice_<hora>.csv`, manda para o destino e apaga a pasta do buffer. Os áudios
vão para o destino assim que fecham — o buffer é só amortecedor.

**Perda de linhas ao fechar a hora (corrigida em 2026-11-07).** O ensaio que
atravessa a virada da hora mantém o parcial antigo aberto. O pai juntava os
parciais num índice novo, a remoção falhava no meio, e na volta seguinte o
índice era regravado **do zero** só com os parciais que sobraram. Em 36 h de
produção, 21 871 linhas sumiram; os áudios ficaram. Agora o pai sempre mescla
com o índice existente (sem repetir id) e só manda a hora para o destino quando
todos os parciais saíram. As linhas perdidas foram refeitas por
`recupera_linhas.py`: cada filho sorteia tudo de uma semente tirada do relógio
no instante em que sobe, e a semente certa é a que reproduz as `semente` das
linhas sobreviventes. Configuração e geometria saem exatas, as medidas do sinal
saem do próprio áudio, `ondas`/`ondas_antes` ficam em branco e o horário é
interpolado. Essas linhas têm `origem = recuperada`.

## Organização final, por espécie (`organiza_por_especie.py`)

Terminada a produção, o destino foi reorganizado de "uma pasta por hora" para
"uma pasta por espécie" (os áudios são renomeados, não copiados):

```
PMI_Dados/
    indice_geral.csv                 todas as linhas; áudio em <especie>/audio/<id>.wav
    Ocimum_manjericao/
        indice_Ocimum_manjericao.csv as linhas desta espécie; áudio em audio/<id>.wav
        audio/<id>.wav
    Mentha_hortela/  Solanum_tomate/  Mimosa_pudica/  Drosera_orvalhinha/
    _historico/
        plano.csv, recuperadas.csv, recuperacao_log.txt
        <hora>/  índice original da hora, cópias de reparos, linhas retiradas,
                 áudios sem linha
```

A coluna nova `origem` diz se a linha foi `gravada` pelo gerador ou
`recuperada`.

## A tabela: uma linha por ensaio completo

| Grupo | Colunas |
|---|---|
| identificação | `id`, `data`, `horario`, `t_inicio_unix` |
| o que foi feito | `especie`, `ferramenta`, `efeito`, `tipo`, `intensidade`, `unidade`, `distancia_cm`, `v_ap_mm_s`, `segmento`, `n_segmentos`, `n_nos` |
| condições | `temperatura_C`, `luz`, `vento`, `umidade`, `material`, `gel`, `fios`, `intracelular`, `gaiola` |
| gravação | `arquivo_audio`, `fs_hz`, `duracao_s`, `canais`, `unidade_audio`, `passo_ms`, `passo_fis_ms`, `pre_estimulo_s`, `chegada_prevista_s` |
| resumo do sinal | `amplitude_mV`, `latencia_s`, `ruido_rms_mV`, `snr`, `largura_meia_s`, `ondas`, `ondas_antes`, `respondeu` |
| rastreabilidade | `semente`, `trabalhador`, `versao_modelo`, `config_resumo` |

`ondas_antes` conta disparos **antes** do estímulo. Sem vento deve ser 0; com
vento é comum passar de 0, porque as rajadas tocam a planta e disparam ondas
por conta própria. Na geração de 2026-11-05 a 07, 61 % dos ensaios tinham
`ondas_antes` acima de 0, quase todos com vento acima de 0,5. `semente` reproduz a configuração e a planta exatamente; o áudio só
sai idêntico se o ensaio for re-simulado como o primeiro de um processo — a
fisiologia carrega estado entre ensaios do mesmo processo (TASKS 15.15). `chegada_prevista_s` é a
distância ÷ velocidade de condução — o momento em que a frente deveria chegar
ao eletrodo, útil como rótulo.

## O identificador

`<hora>_w<filho>_<rodada>_<n>`, por exemplo `2026-11-06T01_w05_01000825384_00004`:
a rodada é a hora em que aquele filho começou (`010008`) mais o número do
processo (`25384`). Ela existe porque o contador `n` recomeça em zero a cada
reinício, e sem a rodada um filho novo gravava por cima do áudio de uma
rodada anterior na mesma hora — aconteceu: 162 ensaios perdidos em duas horas
(13h de 05/11 e 00h de 06/11), detectados e retirados por
`verifica_integridade.py`. O mover também passou a se recusar a sobrescrever
qualquer arquivo no destino.

**Como a integridade é conferida.** Cada ensaio tem uma duração própria (a
janela depende da distância), então o número de amostras do WAV tem de ser
`duracao_s × fs_hz` da linha. Nas duas horas afetadas, todas as linhas que
ficaram bateram com o próprio áudio; as retiradas estão em
`linhas_retiradas_<hora>.csv` e o índice original em
`antes_do_reparo_<nome>.csv`, na pasta da hora.

## O áudio

WAV PCM **sem compressão**, 32 bits em ponto flutuante, **1000 amostras por
segundo**, dois canais, em milivolts:

| Canal | Conteúdo |
|---|---|
| 0 | sinal bruto referido à entrada (com rede, ruído e deriva do eletrodo) |
| 1 | saída do conversor: SINC³ decimado a 20 amostras por segundo, mantida entre conversões |

Os primeiros `pre_estimulo_s` segundos (5 s) são linha de base; o estímulo
acontece nesse instante. Um minuto a 1 kHz são 60 000 amostras — por isso a
série vai para o áudio e a tabela guarda só o resumo.

## O que é sorteado em cada ensaio

Espécie, ferramenta e intensidade, distância do estímulo ao eletrodo (2 a
35 cm), velocidade de condução daquela planta (±25 % em torno da da espécie),
temperatura (10 a 36 °C), luz, vento, umidade, material do eletrodo, gel,
número de fios, superficial ou intracelular e gaiola de Faraday. A planta nasce
já no ambiente sorteado — criar a 22 °C e mudar depois era um salto brusco que
deslocava o repouso e fazia a planta disparar sozinha.

## O pai

**Vigia.** Um filho que morre, ou fica mudo por mais que `silencio_max_s`, é
reiniciado. Quem cai logo depois de subir está em laço de queda, e reiniciar na
hora só repete o erro: espera 5 s, depois 10, 20… até 5 min. A saída de erro de
cada filho fica em `<buffer>/estado/wNN.log`, para o motivo não se perder.

**Muda os dados.** Copia cada áudio para o destino, confere o tamanho e só
então apaga o original. Na parada (`parar.bat`), depois de encerrar os filhos,
a última mudança fecha também a hora corrente: a tabela dela vai para o destino
na hora, em vez de esperar o gerador subir de novo. Se ele voltar na mesma
hora, o índice novo é mesclado com o que já está no destino.

**Regula o ritmo** pelo que interessa — ensaios por minuto. A cada 3 min:
se a fila parada no buffer passa de `atraso_max_gb`, tira um filho; se não,
põe mais um e, na rodada seguinte, confere se ele rendeu pelo menos 35 % de um
filho médio. Se não rendeu, volta e marca ali o teto por 30 min, depois sonda
de novo. Só acelera se todos estiverem produzindo: com filhos caindo em laço
a fila também fica vazia, e isso não é folga.

## Desempenho

Medido neste desktop (Ryzen 7 5700X3D, 8 núcleos / 16 lógicos):

| | CPU por segundo simulado |
|---|---|
| versão inicial | 0,49 s |
| fisiologia a 2,5 ms + cadeia vetorizada | 0,09–0,20 s (depende do tamanho da planta) |

A fisiologia só tem dinâmica de dezenas de milissegundos para cima, então
avança em passo de 2,5 ms; a cadeia de aquisição precisa de 1 ms (60 Hz, nulos
do SINC³) e, como não realimenta a planta, roda depois sobre a série inteira,
vetorizada. O resultado bate com o passo de 1 ms até a terceira casa.

Num teste com o regulador antigo, passar de 6 para 11 filhos subiu a vazão só
17 % — a máquina tem 8 núcleos físicos, e o 9º filho divide núcleo. O regulador
atual encontra esse ponto sozinho.

## Arquivos

| Arquivo | Papel |
|---|---|
| `pai.py` | vigia, mudança para o destino, regulador |
| `trabalhador.py` | um filho: sorteia, simula, grava áudio e linha |
| `comum.py` | configuração, colunas, rodízio por hora, utilidades de disco |
| `config.exemplo.json` | modelo de configuração por máquina |
| `config.<COMPUTADOR>.json` | a configuração de uma máquina específica (não vai para o repositório) |
| `verifica_integridade.py` | confere se cada linha tem o próprio áudio; `--corrige` repara |
| `situacao.py` | o que `situacao.bat` mostra |
| `recupera_linhas.py` | refaz linhas perdidas a partir da semente e do áudio |
| `organiza_por_especie.py` | reorganiza o destino em pastas por espécie (retomável) |
