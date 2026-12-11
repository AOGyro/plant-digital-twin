# Instalador de arquivo único

Gera `dist\PMI_GemeoDigital_Instalador.exe`: um só arquivo que qualquer pessoa
baixa e executa, sem ter Python, e que instala o simulador 3D e o gerador de
dados no perfil do usuário (sem administrador).

## Refazer

```
instalador\monta_instalador.bat              (versão 1.0.<data>)
instalador\monta_instalador.bat --versao 1.1
```

Precisa de um Python 3.11 de 64 bits na máquina (`py -3.11`, ou a variável
`PY311` com o caminho do `python.exe`) e do Python portátil já montado em
`portatil\python` (`portatil\monta_portatil.py`). Na primeira vez o `.bat` cria
um ambiente próprio com PyInstaller e Pillow em `%LOCALAPPDATA%\PMI_build\venv`
(fora do OneDrive); a montagem acontece em `%LOCALAPPDATA%\PMI_build\trabalho`.
Leva uns 5 minutos, quase todos comprimindo.

Saída em `dist\`:

| Arquivo | O que é |
|---|---|
| `PMI_GemeoDigital_Instalador.exe` | o instalador |
| `LEIA-ME_INSTALADOR.txt` | instruções para quem baixa (tamanhos preenchidos na montagem) |
| `codigo_fonte_GemeoDigital.zip` | só o código, para rodar com o próprio Python |

## Por que assim

Inno Setup não estava instalado e a regra era não instalar nada globalmente;
o IExpress tem limite de tamanho e usa CAB. Então o instalador é um programa
Python (`instalador.py`, janela em Tk) congelado pelo PyInstaller `--onefile`,
carregando um `pacote.tar.xz` (o Python portátil + o código; ~270 MB viram
~70 MB). O instalador:

1. confere Windows de 64 bits, que a pasta é nova/vazia ou já é uma
   instalação nossa (arquivo `.pmi_gemeo_instalado.json`), e que o gerador não
   está rodando nela;
2. descompacta em `%LOCALAPPDATA%\PMI_GemeoDigital` (padrão);
3. escreve `gerador\config.json` com `buffer = ..\buffer` (dentro da pasta do
   programa) e `destino` = pasta de dados escolhida (padrão `Documentos\PMI_Dados`),
   com limites de espaço livre menores que os do desktop (2 GB);
4. cria os atalhos (Menu Iniciar, pasta "Gêmeo digital PMI"; os quatro
   principais também na Área de trabalho, se marcado) por PowerShell/WScript.Shell;
5. registra em `HKCU\...\Uninstall\PMI_GemeoDigital` (aparece em
   "Aplicativos instalados").

O desinstalador é `desinstala.py`, rodado pelo próprio Python instalado: para o
gerador (arquivo PARAR) e espera, fecha processos da pasta, guarda na pasta de
dados o que sobrou no buffer, apaga atalhos e registro e, por um `cmd` separado,
a pasta do programa. **Não apaga a pasta de dados.**

O simulador abre por `abrir_simulador.pyw` (pythonw, sem console): a saída vai
para `simulador.log` e, se o app falhar (ex.: sem OpenGL 3.3), aparece uma caixa
de mensagem com o motivo.

## O que fica de fora do pacote

`monta_instalador.py` copia o projeto com lista branca de pastas (`gerador`,
`validacao`, `portatil`) e tira `.venv`, `__pycache__`, `*.pyc`, logs,
`gerador\dados*`, `dist`, `instalador` e **todo `config.json` /
`config.<COMPUTADOR>.json`** (só `config.exemplo.json` vai). Depois troca
caminhos absolutos conhecidos (o `sys.path` de `captura_menu.py`) e varre os
textos atrás de nome de usuário, e-mail e caminhos desta máquina: se achar,
a montagem falha.

## Linha de comando do instalador

```
PMI_GemeoDigital_Instalador.exe /S
PMI_GemeoDigital_Instalador.exe --silencioso --destino PASTA --dados PASTA
    [--sem-area-de-trabalho] [--sem-atalhos] [--sem-registro] [--log arq.txt]
```

Desinstalar sem perguntas:
`<pasta>\portatil\python\pythonw.exe -E -s <pasta>\desinstala.py --silencioso`.
