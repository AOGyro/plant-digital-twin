# plant-digital-twin

**EN:** Real-time 3D simulator and probabilistic digital twin of plant electrical signals (action and variation potentials), including the full measurement chain (Randles electrode, INA333, 10 Hz filter, ADS122C04). Built for an undergraduate thesis in Computer Engineering at PUC Goiás, 2026. Windows installer available under Releases. MIT license.

## Sobre

Gêmeo digital probabilístico dos sinais elétricos de plantas, desenvolvido como parte do Trabalho de Conclusão de Curso de Engenharia de Computação da PUC Goiás (2026). O simulador mostra uma planta em 3D, deixa o usuário estimulá-la (toque, choque, chama, corte, mudanças de luz, vento, umidade e temperatura) e exibe, em um osciloscópio na tela, o sinal que o eletrodo mediria. O sinal não é gravado: é calculado a cada milissegundo por um modelo de eletrofisiologia vegetal e passa pela mesma cadeia de medição projetada na monografia (eletrodo de Randles, INA333, filtro de 10 Hz, ADS122C04 com SINC³ a 20 amostras por segundo).

A calibração do modelo usou gravações reais da biblioteca de respostas eletrofisiológicas de Madariaga et al. (2024), e o resultado é probabilístico: cada execução dá uma resposta diferente, dentro da faixa observada nas plantas reais. Os detalhes do modelo, das simplificações e da validação estão em [LEIAME.md](LEIAME.md) e em [validacao/LEIAME.md](validacao/LEIAME.md).

![Simulador em funcionamento, com o osciloscópio e a legenda da narração](capturas/narracao_exemplo.png)

![As cinco espécies: manjericão, hortelã, tomate, mimosa e orvalhinha](capturas/especies.png)

## Baixar o instalador (Windows)

O instalador é um arquivo único, sem necessidade de ter Python instalado nem de ser administrador. Baixe a versão mais recente na página de [Releases](https://github.com/NOTcisLol/plant-digital-twin/releases/latest), execute `PMI_GemeoDigital_Instalador.exe` e siga a janela. Requisito: Windows 64 bits com placa de vídeo compatível com OpenGL 3.3 (funciona em Intel UHD e acima).

Observação: o arquivo não é assinado digitalmente, então o Windows SmartScreen pode avisar sobre um "editor desconhecido". Em "Mais informações", escolha "Executar assim mesmo".

## Rodar a partir do código-fonte

Requisitos: Windows (testado no Windows 11), Python 3.10 ou superior (testado no 3.11) e OpenGL 3.3.

```
git clone https://github.com/NOTcisLol/plant-digital-twin.git
cd plant-digital-twin
instalar.bat          (cria .venv, instala as dependências e verifica a máquina)
executar.bat          (qualidade média; veja as opções em LEIAME.md)
```

Sem os `.bat`: `python -m venv .venv`, `.venv\Scripts\pip install -r requirements.txt` e `.venv\Scripts\python app.py`. Os controles estão em [LEIAME.md](LEIAME.md); **Esc** abre o menu (espécie da planta e método de captura) e **Shift+Esc** fecha o programa.

## Principais arquivos

| Arquivo | O que faz |
|---|---|
| `app.py` | laço principal, teclado e mouse |
| `fisiologia.py` | modelo elétrico da planta (potenciais de ação e de variação) |
| `planta.py`, `visual.py` | geração da planta (L-system) e aparência de cada espécie |
| `aquisicao.py` | eletrodo, amplificador, filtro, conversor, ruído e rede elétrica |
| `eletrodos.py` | desenho 3D dos eletrodos e fios |
| `render.py`, `hud.py` | OpenGL 3.3, osciloscópio e painéis |
| `ensaios.py`, `ferramentas.py` | bateria de ensaios que gera dados rotulados |
| `testa_fisiologia.py` | mede o modelo e compara com a literatura |
| `gerador/` | gerador de bases de dados sintéticas em lote |
| `validacao/` | calibração e comparação com as gravações reais |
| `instalador/` | código que monta o instalador de arquivo único |

## Licença e citação

Código sob licença MIT (arquivo [LICENSE](LICENSE)). As gravações reais usadas na validação não fazem parte deste repositório; vêm de MADARIAGA, D. et al. A library of electrophysiological responses in plants. *Plant Signaling & Behavior*, v. 19, n. 1, 2310977, 2024. DOI: 10.1080/15592324.2024.2310977.