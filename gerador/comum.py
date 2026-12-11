"""
Peças comuns do gerador de dados: configuração, caminhos, rodízio por hora.

**Nada aqui tem caminho de máquina embutido.** Tudo o que depende do
computador fica em `config.json`, ao lado deste arquivo, e os caminhos podem
ser relativos à pasta do gerador — assim a mesma cópia roda em qualquer
máquina, inclusive de um pendrive.

Organização do repositório de dados (idêntica nos dois lados, para o caminho
relativo gravado no CSV valer no buffer e no destino):

    <raiz>/
        2026-11-05T09/                 uma pasta por hora
            indice_2026-11-05T09.csv   a tabela da hora (uma linha por ensaio)
            audio/<id>.wav             o sinal medido, sem compressão
        2026-11-05T10/
        ...
        estado/                        batimentos dos trabalhadores (só no buffer)

O buffer fica num disco local rápido e tudo é movido para o destino (uma
pasta sincronizada na nuvem, por exemplo) assim que cada arquivo fecha. O CSV
da hora só é consolidado quando a hora termina: cada trabalhador escreve o seu
próprio pedaço, sem disputa de arquivo.
"""
import csv
import json
import os
import shutil
import time
from datetime import datetime

AQUI = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(AQUI, "config.json")

# Valores de fábrica: tudo relativo à pasta do gerador, para funcionar numa
# máquina recém-clonada sem configurar nada.
PADRAO = {
    "buffer": "dados",
    "destino": "dados_enviados",
    "trabalhadores": 0,          # 0 = decide pelo número de núcleos
    "trabalhadores_max": 0,      # 0 = núcleos - 2
    "passo_ms": 1.0,             # 1 ms: o áudio sai a 1000 amostras por segundo
    # A fisiologia só tem dinâmica de dezenas de milissegundos para cima, então
    # é integrada num passo maior e interpolada para o passo da cadeia — que
    # precisa do passo fino por causa dos 60 Hz e dos nulos do SINC³. Até 5 ms
    # o AP sai igual (verificado); 2,5 ms deixa folga.
    "passo_fis_ms": 2.5,
    "pre_estimulo_s": 5.0,
    "janela_min_s": 45.0,
    "janela_max_s": 180.0,
    "buffer_livre_min_gb": 20.0,
    "destino_livre_min_gb": 10.0,
    "atraso_max_gb": 20.0,       # fila parada no buffer que faz frear
    "atraso_min_gb": 5.0,        # abaixo disso pode acelerar
    "silencio_max_s": 300.0,     # sem batimento por mais que isso = reiniciar
}

# colunas da tabela: uma linha por ensaio completo
COLUNAS = [
    "id", "data", "horario", "t_inicio_unix",
    # --- o que foi feito
    "especie", "ferramenta", "efeito", "tipo", "intensidade", "unidade",
    "distancia_cm", "v_ap_mm_s", "segmento", "n_segmentos", "n_nos",
    # --- em que condições
    "temperatura_C", "luz", "vento", "umidade",
    "material", "gel", "fios", "intracelular", "gaiola",
    # --- como foi gravado
    "arquivo_audio", "fs_hz", "duracao_s", "canais", "unidade_audio",
    "passo_ms", "passo_fis_ms", "pre_estimulo_s", "chegada_prevista_s",
    # --- o que saiu (resumo; a série inteira está no áudio)
    "amplitude_mV", "latencia_s", "ruido_rms_mV", "snr", "largura_meia_s",
    "ondas", "ondas_antes", "respondeu",
    # --- rastreabilidade
    "semente", "trabalhador", "versao_modelo", "config_resumo",
]


def arquivos_config():
    """config.json vale para todas as máquinas; config.<COMPUTADOR>.json, só
    para uma. Assim a pasta pode sincronizar entre computadores (OneDrive,
    pendrive) sem que os discos de um quebrem o outro."""
    nome = os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME") or ""
    lista = [CONFIG]
    if nome:
        lista.append(os.path.join(AQUI, "config.%s.json" % nome))
    return lista


def carrega_config(extra=None):
    """Valores de fábrica, depois config.json, depois o da máquina."""
    cfg = dict(PADRAO)
    for caminho in arquivos_config():
        if os.path.exists(caminho):
            try:
                # utf-8-sig: aceita o arquivo salvo com BOM (Bloco de Notas
                # antigo, PowerShell 5), que o json recusaria
                with open(caminho, encoding="utf-8-sig") as f:
                    cfg.update(json.load(f))
            except ValueError as e:
                raise SystemExit("%s inválido: %s"
                                 % (os.path.basename(caminho), e))
    if extra:
        cfg.update({k: v for k, v in extra.items() if v is not None})
    cfg["buffer"] = resolve(cfg["buffer"])
    cfg["destino"] = resolve(cfg["destino"])
    return cfg


def resolve(caminho):
    """Caminho relativo conta a partir da pasta do gerador."""
    caminho = os.path.expandvars(os.path.expanduser(str(caminho)))
    if os.path.isabs(caminho):
        return os.path.normpath(caminho)
    return os.path.normpath(os.path.join(AQUI, caminho))


def chave_hora(t=None):
    """Identificador da hora corrente, usado como nome de pasta."""
    return datetime.fromtimestamp(t or time.time()).strftime("%Y-%m-%dT%H")


def prepara(raiz, hora):
    """Garante a pasta da hora e devolve (pasta, pasta_audio)."""
    p = os.path.join(raiz, hora)
    a = os.path.join(p, "audio")
    os.makedirs(a, exist_ok=True)
    return p, a


def caminho_indice(raiz, hora, trabalhador=None):
    """CSV consolidado da hora, ou o pedaço de um trabalhador."""
    p = os.path.join(raiz, hora)
    if trabalhador is None:
        return os.path.join(p, "indice_%s.csv" % hora)
    return os.path.join(p, "parcial_%s_w%02d.csv" % (hora, trabalhador))


def abre_csv(caminho):
    """Abre para acrescentar, escrevendo o cabeçalho se o arquivo é novo."""
    novo = not os.path.exists(caminho) or os.path.getsize(caminho) == 0
    fh = open(caminho, "a", newline="", encoding="utf-8")
    w = csv.DictWriter(fh, fieldnames=COLUNAS, extrasaction="ignore")
    if novo:
        w.writeheader()
        fh.flush()
    return fh, w


def livre_gb(caminho):
    """Espaço livre, em GB, no disco onde o caminho está."""
    try:
        return shutil.disk_usage(caminho).free / 1024 ** 3
    except OSError:
        return float("nan")


def escreve_json(caminho, dados):
    """Grava atômico: escreve ao lado e renomeia, para ninguém ler pela metade."""
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False)
    os.replace(tmp, caminho)


def le_json(caminho):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def batimento(raiz, trabalhador, dados):
    """O trabalhador avisa que está vivo e o que já fez."""
    p = os.path.join(raiz, "estado")
    os.makedirs(p, exist_ok=True)
    dados = dict(dados)
    dados["t"] = time.time()
    escreve_json(os.path.join(p, "w%02d.json" % trabalhador), dados)


def le_batimentos(raiz):
    p = os.path.join(raiz, "estado")
    saida = {}
    if not os.path.isdir(p):
        return saida
    for nome in sorted(os.listdir(p)):
        if nome.startswith("w") and nome.endswith(".json"):
            d = le_json(os.path.join(p, nome))
            if d:
                saida[int(nome[1:3])] = d
    return saida


def move_verificando(origem, destino):
    """Copia e só apaga a origem depois de conferir o tamanho.

    Não usa `os.replace` porque origem e destino costumam estar em discos
    diferentes, e não usa `shutil.move` direto porque interessa conferir antes
    de apagar: o destino pode ser uma pasta de nuvem, que às vezes recusa a
    escrita quando o cliente de sincronização está ocupado.
    """
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    tmp = destino + ".parcial"
    shutil.copyfile(origem, tmp)
    esperado = os.path.getsize(origem)
    # O Google Drive é um sistema de arquivos virtual: logo depois da cópia
    # ele reporta 1 048 576 bytes (o primeiro bloco) e só ~1 s depois o
    # tamanho real. Conferir na hora reprovava todo arquivo acima de 1 MiB.
    for _ in range(20):
        if os.path.getsize(tmp) == esperado:
            break
        time.sleep(0.5)
    else:
        os.remove(tmp)
        raise IOError("cópia incompleta: %s (%d de %d bytes)"
                      % (origem, os.path.getsize(tmp) if os.path.exists(tmp)
                         else -1, esperado))
    # Nunca sobrescreve: um nome repetido no destino é sinal de erro (já
    # aconteceu, com o contador de ensaios recomeçando a cada reinício), e
    # trocar o arquivo apagaria um ensaio sem deixar rastro. O original fica no
    # buffer e o erro aparece no estado do pai.
    if os.path.exists(destino):
        os.remove(tmp)
        raise IOError("já existe no destino, não sobrescrevo: %s" % destino)
    os.replace(tmp, destino)
    os.remove(origem)
    return esperado


def mescla_indices(existente, novo):
    """Junta as linhas de `existente` em `novo`, sem repetir id.

    Quando um id aparece nos dois, fica a linha mais recente (t_inicio_unix
    maior): é dela o áudio que ficou no disco. O resultado é gravado em `novo`.
    """
    linhas = {}
    for caminho in (existente, novo):
        with open(caminho, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                ant = linhas.get(r["id"])
                if ant is None or float(r.get("t_inicio_unix") or 0) >= \
                        float(ant.get("t_inicio_unix") or 0):
                    linhas[r["id"]] = r
    ordem = sorted(linhas.values(), key=lambda r: float(r.get("t_inicio_unix") or 0))
    with open(novo, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS, extrasaction="ignore")
        w.writeheader()
        w.writerows(ordem)
    return len(ordem)


def tamanho_pendente(raiz):
    """Quantos bytes ainda esperam no buffer (fila para o destino)."""
    total = 0
    if not os.path.isdir(raiz):
        return 0
    for pasta, _, arquivos in os.walk(raiz):
        if os.path.basename(pasta) == "estado":
            continue
        for a in arquivos:
            try:
                total += os.path.getsize(os.path.join(pasta, a))
            except OSError:
                pass
    return total
