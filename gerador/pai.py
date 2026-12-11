"""
Pai: vigia os trabalhadores, move os dados para o destino e regula o ritmo.

Faz três coisas ao mesmo tempo:

**Vigia.** Cada trabalhador é um processo separado que escreve um batimento a
cada ensaio. Se um morre, ou fica mudo por mais que `silencio_max_s`, o pai o
mata e sobe outro no lugar, contando o reinício. Um trabalhador travado nunca
derruba a coleta inteira.

**Muda os dados.** Um fio separado varre o buffer e leva para o destino todo
arquivo de áudio já fechado, conferindo o tamanho antes de apagar o original.
Quando uma hora termina, junta os pedaços de CSV dos trabalhadores num único
`indice_<hora>.csv`, manda para o destino e limpa a pasta no buffer. O buffer
serve só de amortecedor: se o destino estiver lento, os dados se acumulam ali
em vez de parar a simulação.

**Regula o ritmo.** De minuto em minuto olha a fila parada no buffer e o
espaço livre, e sobe ou desce o número de trabalhadores entre 1 e o máximo.
Se a fila passa de `atraso_max_gb`, tira um; se fica abaixo de `atraso_min_gb`
e ainda há núcleo sobrando, põe mais um. É assim que ele acha sozinho o ponto
em que a CPU trabalha sem afogar o disco ou a nuvem.

Uso:
    python pai.py                      (até Ctrl+C)
    python pai.py --trabalhadores 8
    python pai.py --horas 3            (para sozinho depois de 3 horas)
"""
import argparse
import os
import shutil
import subprocess
import sys
import threading
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import comum

PARAR = threading.Event()


class Duplica:
    """Escreve na tela (se houver) e num arquivo, com data e hora."""

    def __init__(self, tela, caminho):
        self.tela = tela
        self.arq = open(caminho, "a", encoding="utf-8", buffering=1)

    def write(self, texto):
        if self.tela is not None:
            try:
                self.tela.write(texto)
            except (OSError, ValueError):
                self.tela = None             # sem console: só o arquivo
        if texto.strip():
            fim = "" if texto.endswith("\n") else "\n"
            self.arq.write(time.strftime("%Y-%m-%d %H:%M:%S ") + texto + fim)

    def flush(self):
        try:
            if self.tela is not None:
                self.tela.flush()
        except (OSError, ValueError):
            pass
        self.arq.flush()

# Regulador. Um ensaio dura de meio a três minutos de CPU, então a vazão só
# fica legível depois de alguns minutos: cada mudança espera ASSENTA_S antes
# de ser julgada. Um trabalhador a mais precisa render pelo menos GANHO_MIN de
# um trabalhador médio; se não rende, o número volta e fica travado ali por
# REPROVA_S, depois sonda de novo (a máquina pode ter ficado livre).
ASSENTA_S = 180.0
GANHO_MIN = 0.35
REPROVA_S = 1800.0


def produzidos(cfg, estado):
    """Ensaios prontos desde o começo: movidos + esperando no buffer.

    Não soma os batimentos, porque o contador de cada filho zera quando ele
    reinicia — a vazão sairia negativa depois de um reinício.
    """
    n = estado.get("movidos", 0)
    raiz = cfg["buffer"]
    if os.path.isdir(raiz):
        for hora in os.listdir(raiz):
            pasta = os.path.join(raiz, hora, "audio")
            if os.path.isdir(pasta):
                n += sum(1 for f in os.listdir(pasta) if f.endswith(".wav"))
    return n


# ----------------------------------------------------------------- mudança
def move_prontos(cfg, estado, final=False):
    """Leva para o destino tudo o que já fechou. Devolve (arquivos, bytes).

    `final=True` é a última mudança, com os filhos já mortos: não espera o
    arquivo esfriar e fecha também a hora corrente, para a tabela dela chegar
    ao destino já na parada (antes ela ficava no buffer até a próxima vez
    que o gerador subisse). Se ele subir de novo na mesma hora, o índice novo
    é mesclado com o que já está no destino, sem repetir id (fecha_hora).
    """
    raiz, destino = cfg["buffer"], cfg["destino"]
    if comum.livre_gb(destino) < cfg["destino_livre_min_gb"]:
        estado["mover"] = "destino quase cheio"
        return 0, 0
    agora = time.time()
    hora_atual = comum.chave_hora()
    n, total = 0, 0
    for hora in sorted(os.listdir(raiz)) if os.path.isdir(raiz) else []:
        if hora == "estado" or not os.path.isdir(os.path.join(raiz, hora)):
            continue
        pasta_audio = os.path.join(raiz, hora, "audio")
        if os.path.isdir(pasta_audio):
            for nome in sorted(os.listdir(pasta_audio)):
                if not nome.endswith(".wav"):
                    continue
                org = os.path.join(pasta_audio, nome)
                try:
                    # espera o arquivo esfriar: pode estar sendo escrito
                    if not final and agora - os.path.getmtime(org) < 5.0:
                        continue
                    total += comum.move_verificando(
                        org, os.path.join(destino, hora, "audio", nome))
                    n += 1
                except (OSError, IOError) as e:
                    # pula este e segue: um arquivo problemático não pode
                    # segurar a fila inteira (antes o laço parava aqui e
                    # tentava o mesmo arquivo para sempre)
                    estado["mover"] = "erro: %s" % e
                    estado["erros_mover"] = estado.get("erros_mover", 0) + 1
                    continue
                if PARAR.is_set() and not final:
                    return n, total
        # a hora terminou: junta os pedaços de CSV e fecha a pasta
        if hora < hora_atual or final:
            fecha_hora(cfg, hora, estado)
    return n, total


def fecha_hora(cfg, hora, estado):
    """Consolida os CSV parciais da hora e manda tudo para o destino."""
    raiz, destino = cfg["buffer"], cfg["destino"]
    pasta = os.path.join(raiz, hora)
    parciais = sorted(f for f in os.listdir(pasta) if f.startswith("parcial_"))
    if parciais:
        alvo = comum.caminho_indice(raiz, hora)
        novo = alvo + ".novo"
        with open(novo, "w", newline="", encoding="utf-8") as saida:
            cabecalho = False
            for nome in parciais:
                with open(os.path.join(pasta, nome), encoding="utf-8") as f:
                    linhas = f.readlines()
                if not linhas:
                    continue
                if not cabecalho:
                    saida.write(linhas[0])
                    cabecalho = True
                saida.writelines(linhas[1:])
        # SEMPRE mescla com o índice que já existir. Antes o índice era
        # regravado do zero: se um filho ainda segurava o seu parcial (o ensaio
        # que atravessa a virada da hora), a remoção abaixo falhava no meio, e
        # na volta seguinte o índice era refeito só com os parciais que
        # sobraram — as linhas dos já apagados sumiam (~21 900 em 36 h, ver
        # recupera_linhas.py). A mescla tira repetidos pelo id.
        if os.path.exists(alvo):
            comum.mescla_indices(alvo, novo)
        os.replace(novo, alvo)
        for nome in parciais:
            try:
                os.remove(os.path.join(pasta, nome))
            except OSError:
                # um filho ainda escreve nele: fica para a próxima volta, que
                # mescla de novo (sem repetir) e só então segue para o destino
                return
    indice = comum.caminho_indice(raiz, hora)
    if os.path.exists(indice):
        alvo_dest = os.path.join(destino, hora, os.path.basename(indice))
        if os.path.exists(alvo_dest):
            # A hora já tinha índice no destino (ela foi retomada depois de
            # uma queda): mescla as linhas, sem perder as que já estavam lá.
            comum.mescla_indices(alvo_dest, indice)
            os.remove(alvo_dest)
        comum.move_verificando(indice, alvo_dest)
    # outros arquivos da hora (cópias de antes de um reparo, linhas retiradas)
    # vão junto para o destino, sem sobrescrever o que já estiver lá
    for nome in os.listdir(pasta):
        org = os.path.join(pasta, nome)
        if os.path.isfile(org) and not nome.startswith("parcial_"):
            alvo = os.path.join(destino, hora, nome)
            if os.path.exists(alvo):
                continue
            try:
                comum.move_verificando(org, alvo)
            except (OSError, IOError) as e:
                estado["mover"] = "erro: %s" % e
    # sobra alguma coisa? só apaga a pasta quando estiver vazia
    audio = os.path.join(pasta, "audio")
    if os.path.isdir(audio) and not os.listdir(audio):
        os.rmdir(audio)
    if os.path.isdir(pasta) and not os.listdir(pasta):
        os.rmdir(pasta)
        estado["ultima_hora_fechada"] = hora


def fio_mudanca(cfg, estado):
    while not PARAR.is_set():
        try:
            n, b = move_prontos(cfg, estado)
            estado["movidos"] = estado.get("movidos", 0) + n
            estado["bytes_movidos"] = estado.get("bytes_movidos", 0) + b
            if n:
                estado["mover"] = "ok"
        except Exception as e:                       # nunca derruba o pai
            estado["mover"] = "falhou: %s" % e
        PARAR.wait(15.0)


# --------------------------------------------------------------- vigilância
class Filho:
    def __init__(self, idx, cfg, python):
        self.idx = idx
        self.cfg = cfg
        self.python = python
        self.proc = None
        self.reinicios = 0
        self.nascido = 0.0
        self.quedas_rapidas = 0
        self.volta_em = 0.0          # não reinicia antes disso (recuo)

    def sobe(self):
        # -E -s: o filho roda com o mesmo Python isolado do pai, sem herdar
        # PYTHONPATH nem pacotes do usuário da máquina
        cmd = [self.python, "-E", "-s", os.path.join(AQUI, "trabalhador.py"),
               "--trabalhador", str(self.idx),
               "--semente", str(int(time.time() * 1000) % (2 ** 31) + self.idx),
               # o filho usa exatamente o buffer do pai: sem isto ele relia a
               # configuração da máquina e ia para outro disco
               "--buffer", self.cfg["buffer"],
               "--passo-ms", str(self.cfg["passo_ms"])]
        # a saída de erro de cada filho vai para um arquivo: quando um cai, o
        # motivo fica registrado em vez de sumir
        os.makedirs(os.path.join(self.cfg["buffer"], "estado"), exist_ok=True)
        self.log = open(os.path.join(self.cfg["buffer"], "estado",
                                     "w%02d.log" % self.idx), "a",
                        encoding="utf-8")
        self.proc = subprocess.Popen(cmd, cwd=AQUI, stdout=self.log,
                                     stderr=subprocess.STDOUT)
        self.nascido = time.time()

    def vivo(self):
        return self.proc is not None and self.proc.poll() is None

    def mata(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trabalhadores", type=int, default=None)
    ap.add_argument("--buffer", default=None)
    ap.add_argument("--destino", default=None)
    ap.add_argument("--horas", type=float, default=0.0,
                    help="para sozinho depois de N horas (0 = sem limite)")
    ap.add_argument("--sem-mover", action="store_true",
                    help="não move nada para o destino (só enche o buffer)")
    a = ap.parse_args()

    cfg = comum.carrega_config({"buffer": a.buffer, "destino": a.destino,
                                "trabalhadores": a.trabalhadores})
    os.makedirs(cfg["buffer"], exist_ok=True)
    # Tudo o que o pai escreve vai também para <buffer>/estado/pai.log: rodando
    # sem janela (iniciado fora de qualquer sessão), é por ali que se acompanha.
    os.makedirs(os.path.join(cfg["buffer"], "estado"), exist_ok=True)
    sys.stdout = Duplica(sys.stdout, os.path.join(cfg["buffer"], "estado",
                                                  "pai.log"))
    if not a.sem_mover:
        os.makedirs(cfg["destino"], exist_ok=True)

    nucleos = os.cpu_count() or 4
    maximo = cfg["trabalhadores_max"] or max(1, nucleos - 2)
    alvo = cfg["trabalhadores"] or max(1, nucleos // 2)
    alvo = min(alvo, maximo)
    python = sys.executable

    print("=" * 74)
    print("GERADOR DE DADOS — pai")
    print("  buffer   %s  (%.0f GB livres)" % (cfg["buffer"],
                                               comum.livre_gb(cfg["buffer"])))
    print("  destino  %s  (%.0f GB livres)" % (cfg["destino"],
                                               comum.livre_gb(cfg["destino"])))
    print("  núcleos %d, começando com %d trabalhadores (máximo %d)"
          % (nucleos, alvo, maximo))
    print("  Ctrl+C para parar")
    print("=" * 74)

    # Nunca dois pais no mesmo buffer: os dois usariam os mesmos números de
    # trabalhador, e dois filhos "w00" gravariam no mesmo arquivo. Um pai vivo
    # atualiza pai.json a cada 30 s; se ele é recente e não diz "parado", há
    # outro pai rodando.
    anterior = os.path.join(cfg["buffer"], "estado", "pai.json")
    if os.path.exists(anterior):
        dados = comum.le_json(anterior) or {}
        idade = time.time() - os.path.getmtime(anterior)
        if idade < 90.0 and not dados.get("parado"):
            print("[pai] já existe um gerador rodando neste buffer (estado de "
                  "%.0f s atrás). Use situacao.bat para ver, parar.bat para "
                  "parar." % idade)
            return 1

    estado = {"inicio": time.time(), "alvo": alvo}
    # parar.bat deixa este arquivo: o pai o lê e sai com calma. Um sinal que
    # tenha sobrado de uma parada anterior é apagado ao subir.
    sinal_parar = os.path.join(cfg["buffer"], "estado", "PARAR")
    if os.path.exists(sinal_parar):
        os.remove(sinal_parar)
    # batimentos de uma rodada anterior não dizem nada sobre esta
    pasta_estado = os.path.join(cfg["buffer"], "estado")
    for nome in os.listdir(pasta_estado):
        if nome.startswith("w") and nome.endswith(".json"):
            try:
                os.remove(os.path.join(pasta_estado, nome))
            except OSError:
                pass
    fio = None
    if not a.sem_mover:
        fio = threading.Thread(target=fio_mudanca, args=(cfg, estado),
                               daemon=True)
        fio.start()

    filhos = {}
    for i in range(alvo):
        filhos[i] = Filho(i, cfg, python)
        filhos[i].sobe()

    t_ajuste = t_relato = time.time()
    try:
        while not PARAR.is_set():
            time.sleep(5.0)
            agora = time.time()
            bat = comum.le_batimentos(cfg["buffer"])

            # --- vigia: morto ou mudo, reinicia -------------------------
            quedas_agora = 0
            for i, f in list(filhos.items()):
                if f.proc is None:               # em recuo depois de cair
                    if agora >= f.volta_em:
                        f.sobe()
                    continue
                if not f.vivo():
                    quedas_agora += 1
                    f.reinicios += 1
                    # caiu logo depois de subir: é laço de queda, e reiniciar
                    # na hora só repete o erro. Espera cada vez mais.
                    if agora - f.nascido < 60.0:
                        f.quedas_rapidas += 1
                    else:
                        f.quedas_rapidas = 0
                    espera = min(300.0, 5.0 * 2 ** max(0, f.quedas_rapidas - 1))
                    print("[pai] trabalhador %d caiu (código %s, %dº reinício); "
                          "volta em %.0f s — motivo em estado/w%02d.log"
                          % (i, f.proc.returncode, f.reinicios,
                             espera if f.quedas_rapidas else 0, i))
                    if f.quedas_rapidas:
                        f.volta_em = agora + espera
                        f.proc = None
                        continue
                    f.sobe()
                    continue
                b = bat.get(i)
                # Um batimento mais velho que o próprio filho é de uma rodada
                # anterior (ficou no disco quando a máquina desligou ou o pai
                # caiu): vale o tempo de vida do filho, senão ele é morto
                # antes de terminar o primeiro ensaio, em laço.
                if b and b["t"] >= f.nascido:
                    mudo = agora - b["t"]
                else:
                    mudo = agora - f.nascido
                if mudo > cfg["silencio_max_s"]:
                    f.reinicios += 1
                    print("[pai] trabalhador %d mudo há %.0f s; reiniciando "
                          "(%dº)" % (i, mudo, f.reinicios))
                    f.mata()
                    f.sobe()

            # --- regula o ritmo pela fila -------------------------------
            estado["quedas_janela"] = estado.get("quedas_janela", 0) + quedas_agora
            if agora - t_ajuste > ASSENTA_S:
                janela_min = (agora - t_ajuste) / 60.0
                t_ajuste = agora
                total = produzidos(cfg, estado)
                ritmo = (total - estado.get("total_ultimo_ajuste", total)) / janela_min
                estado["total_ultimo_ajuste"] = total
                houve_queda = estado.pop("quedas_janela", 0) > 0
                fila_gb = comum.tamanho_pendente(cfg["buffer"]) / 1024 ** 3
                livre = comum.livre_gb(cfg["buffer"])
                estado["fila_gb"] = round(fila_gb, 2)
                estado["ritmo_medido"] = round(ritmo, 2)
                estado.setdefault("ritmos", {})[str(alvo)] = round(ritmo, 2)

                novo, motivo = alvo, ""
                anterior = estado.get("ritmo_antes_do_passo")
                # 1) disco ou nuvem não dão conta: freia, sem discussão
                if fila_gb > cfg["atraso_max_gb"] or \
                        livre < cfg["buffer_livre_min_gb"] * 2:
                    novo = max(1, alvo - 1)
                    motivo = "fila de %.1f GB no buffer" % fila_gb
                # 2) acabou de pôr um trabalhador: valeu a pena?
                elif estado.get("ultimo_passo") == +1 and anterior is not None:
                    ganho = ritmo - anterior
                    por_filho = anterior / max(alvo - 1, 1)
                    if ganho < GANHO_MIN * por_filho:
                        # não rendeu: os núcleos já estavam ocupados (com 8
                        # físicos e 16 lógicos, o 9º filho divide núcleo)
                        novo = alvo - 1
                        estado["teto"] = novo
                        estado["teto_ate"] = agora + REPROVA_S
                        motivo = ("o %dº não rendeu (%.1f -> %.1f ensaios/min); "
                                  "teto em %d por %.0f min"
                                  % (alvo, anterior, ritmo, novo, REPROVA_S / 60))
                    estado["ultimo_passo"] = 0
                # 3) tudo produzindo e sobra: tenta mais um
                if novo == alvo and not motivo:
                    teto = estado.get("teto", maximo)
                    if agora > estado.get("teto_ate", 0):
                        teto = maximo                   # tempo de sondar de novo
                    if fila_gb < cfg["atraso_min_gb"] and alvo < min(maximo, teto) \
                            and ritmo > 0 and not houve_queda:
                        novo = alvo + 1
                        estado["ritmo_antes_do_passo"] = ritmo
                        estado["ultimo_passo"] = +1
                        motivo = "sondando: %.1f ensaios/min com %d" % (ritmo, alvo)

                if novo != alvo:
                    print("[pai] %d -> %d trabalhadores (%s)"
                          % (alvo, novo, motivo))
                    if novo < alvo:
                        for k in range(novo, alvo):
                            filhos.pop(k).mata()
                    else:
                        for k in range(alvo, novo):
                            filhos[k] = Filho(k, cfg, python)
                            filhos[k].sobe()
                    alvo = novo
                    estado["alvo"] = alvo

            # --- relato --------------------------------------------------
            if agora - t_relato > 30.0:
                t_relato = agora
                feitos = produzidos(cfg, estado)
                ritmo = estado.get("ritmo_medido",
                                   sum(b.get("ensaios_por_min", 0.0)
                                       for b in bat.values()))
                horas = (agora - estado["inicio"]) / 3600.0
                print("[pai] %5.2f h | %d trabalhadores | %d ensaios "
                      "(%.1f/min, ~%.0f/h) | fila %.1f GB | movidos %d "
                      "(%.1f GB) | buffer %.0f GB livres | %s"
                      % (horas, alvo, feitos, ritmo, ritmo * 60.0,
                         estado.get("fila_gb", 0.0), estado.get("movidos", 0),
                         estado.get("bytes_movidos", 0) / 1024 ** 3,
                         comum.livre_gb(cfg["buffer"]),
                         estado.get("mover", "-")))
                comum.escreve_json(os.path.join(cfg["buffer"], "estado",
                                                "pai.json"), estado)
            if a.horas and (agora - estado["inicio"]) > a.horas * 3600.0:
                print("[pai] limite de %.1f h atingido" % a.horas)
                break
            if os.path.exists(sinal_parar):
                print("[pai] pedido de parada recebido (parar.bat)")
                os.remove(sinal_parar)
                break
    except KeyboardInterrupt:
        print("\n[pai] parando a pedido")
    finally:
        PARAR.set()
        for f in filhos.values():
            f.mata()
        if not a.sem_mover:
            print("[pai] última mudança para o destino...")
            # o fio de mudança pode estar no meio de uma volta: espera ele
            # sair, para os dois não mexerem nos mesmos arquivos
            if fio is not None:
                fio.join(timeout=120)
            try:
                move_prontos(cfg, estado, final=True)
            except Exception as e:
                print("[pai] falhou ao mover no fim: %s" % e)
        # marca a saída limpa: o próximo pai pode subir na hora
        estado["parado"] = True
        try:
            comum.escreve_json(os.path.join(cfg["buffer"], "estado",
                                            "pai.json"), estado)
        except OSError:
            pass
        print("[pai] fim.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
