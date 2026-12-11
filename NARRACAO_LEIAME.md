# Modo narração (vídeo de até 2 min)

Abre o simulador com um teleprompter embaixo. Você lê o texto; quando o tempo
de leitura de um passo acaba, o simulador executa sozinho a ação do passo
seguinte (troca de espécie, toque, gaiola, chama...) e o texto avança.

![exemplo](capturas/narracao_exemplo.png)

## Abrir

```
narrar.bat                      teleprompter na janela do simulador
narrar.bat --ocultar-texto      janela limpa para gravar; o texto abre no navegador
narrar.bat --qualidade alta     mais detalhe (desktop)
```

A janela abre no maior tamanho 16:9 que cabe no monitor (1920×1080 num monitor
de 1440p). Para forçar: `--largura 1920 --altura 1080`.

O roteiro só começa quando você aperta **→** (ou espaço). Até lá a tela mostra
"Pronto".

## Teclas

| Tecla | O que faz |
|---|---|
| **→** | próximo passo (no começo, inicia) |
| **←** | passo anterior (refaz a ação dele) |
| **espaço** | pausa e continua (a simulação para junto) |
| **T** | mostra ou oculta o teleprompter na janela do simulador |
| **Shift+Esc** | sai |

As mesmas teclas funcionam no painel do navegador. No modo narração o mouse
não gira a câmera (a câmera é do roteiro), e as teclas Espaço e T não sobem a
câmera nem mudam a temperatura, como no `executar.bat`.

Na tela: "passo n/N", o cronômetro total e uma barra laranja com o tempo do
passo. As palavras já "lidas" no ritmo estimado ficam cinza.

## Gravar

1. Rode `narrar.bat --ocultar-texto`. O texto aparece no navegador; ponha essa
   janela ao lado ou em outro monitor. Clique uma vez na janela do simulador.
2. Comece a gravar a janela do simulador com voz:
   - Xbox Game Bar: **Win+Alt+R** (o microfone liga/desliga com **Win+Alt+M**);
     o arquivo vai para `Vídeos\Capturas`.
   - OBS: fonte "Captura de janela" do simulador + microfone.
3. Aperte **→** e leia. Anote quantos segundos se passaram entre começar a
   gravar e apertar **→** (é o `--inicio` abaixo).
4. No fim, pare a gravação e feche com **Shift+Esc**.

Cada execução grava em `narracao_saida\`:

- `narracao_AAAAMMDD_HHMMSS.srt`: legenda com os tempos reais de cada passo
  (contando avanços manuais e pausas), contados a partir do aperto em **→**;
- `narracao_AAAAMMDD_HHMMSS.txt`: o roteiro, as durações estimadas e as reais.

## Queimar a legenda

```
queima_legenda.bat <video_gravado> <legenda.srt> <saida.mp4> [--inicio S]
```

Exemplo, apertou → 2,5 s depois de começar a gravar:

```
queima_legenda.bat "%USERPROFILE%\Videos\Captures\gravacao.mp4" narracao_saida\narracao_20261205_101500.srt video_final.mp4 --inicio 2.5
```

Letra branca grande com contorno preto, centralizada embaixo. A saída é H.264 +
AAC e é cortada em 2 min (`--max 120`). `--tamanho 18` muda a letra.

## Editar o roteiro

O roteiro está em `narracao_roteiro.json` (o começo do arquivo explica tudo).
Cada passo tem:

- `texto`: o que você lê;
- `duracao` (opcional): segundos na tela; sem ela, vale nº de palavras ÷
  `palavras_por_segundo` (2,6 no total; pode ser trocado em cada passo);
- `acoes`: o que o simulador faz quando o passo entra. Cada ação pode esperar
  com `"espera": s`, `"aos": s` ou `"na_palavra": "Palavra"`.

Ações: `camera` (`"planta"` ou `"alvo"`), `especie`, `nova_planta`, `alvo`,
`toque`, `chama`, `contato`, `gaiola`, `tempo`, `osciloscopio`, `menu`,
`ferramenta`, `aviso`, `espera`.

Outro roteiro: `narrar.bat --roteiro meu_roteiro.json`.

Para conferir sem abrir janela (e tirar uma imagem de um passo):

```
portatil\python\python.exe -E -s narracao.py --teste 60 --png capturas\teste.png --png-passo 4
```

## Como funciona

`narracao.py` não altera o `app.py`: usa uma subclasse do `App` e o gancho
`roteiro` que o laço principal já chama a cada quadro. O eletrodo é preso no
ramo da folha tocada, a uns 40 s simulados de caminho, e o relógio vai a ×10:
o sinal chega ao eletrodo uns 4 s depois do toque.
