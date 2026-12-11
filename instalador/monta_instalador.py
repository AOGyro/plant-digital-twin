"""
Monta o instalador de arquivo único do Gêmeo digital PMI.

Gera, em `06_GemeoDigital\\dist\\`:

    PMI_GemeoDigital_Instalador.exe   instalador (Python portátil + código)
    LEIA-ME_INSTALADOR.txt            instruções para quem baixa
    codigo_fonte_GemeoDigital.zip     só o código, para rodar com o próprio Python

Como funciona:
  1. copia o projeto para uma pasta de trabalho (fora do OneDrive), só o que
     interessa: sem .venv, __pycache__, logs, dados do gerador, dist/ e sem
     nenhum config.<COMPUTADOR>.json (caminhos de disco desta máquina);
  2. limpa caminhos pessoais que tenham ficado no código e confere que não
     sobrou nenhum (falha se sobrar);
  3. junta os arquivos do instalador (abrir_simulador.pyw, desinstala.py,
     ícone, leia-me) e comprime tudo num pacote.tar.xz;
  4. o PyInstaller (--onefile) embute o pacote em instalador.py e gera o .exe.

Precisa de um Python 3.11 com PyInstaller e Pillow (o monta_instalador.bat
cria esse ambiente sozinho). O Python portátil em portatil\\python já deve
estar montado (portatil\\monta_portatil.py).

    python monta_instalador.py [--trabalho PASTA] [--versao 1.0]
"""
import argparse
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import zipfile

AQUI = os.path.dirname(os.path.abspath(__file__))
PROJETO = os.path.dirname(AQUI)
DIST = os.path.join(PROJETO, "dist")
NOME_EXE = "PMI_GemeoDigital_Instalador"

# pastas do projeto que entram (o resto, como .venv, dist e instalador, não)
PASTAS_OK = {"gerador", "validacao", "portatil"}
# nunca entram, em qualquer nível
NUNCA_DIR = {"__pycache__", ".venv", "venv", ".git", ".idea", ".vscode",
             "buffer", "build"}
NUNCA_EXT = (".pyc", ".pyo", ".log", ".tmp", ".parcial", ".novo", ".bak")
# palavras que não podem aparecer no pacote (dados pessoais / desta máquina)
# (escrito em pedaços para este próprio arquivo, que vai no código-fonte,
# não acusar a si mesmo)
PROIBIDO = re.compile("|".join([r"con" r"ne\b", "connect" "cairo", "fire" "bee",
                                "@" "gmail", r"Users[\\/]+con" "ne"]),
                      re.IGNORECASE)
EXT_TEXTO = (".py", ".pyw", ".md", ".bat", ".json", ".txt", ".csv")


def entra(rel, completo):
    """Decide se um arquivo do projeto (caminho relativo) vai para o pacote."""
    partes = rel.replace("\\", "/").split("/")
    if any(p in NUNCA_DIR for p in partes[:-1]):
        return False
    nome = partes[-1]
    if nome.lower().endswith(NUNCA_EXT) or nome in NUNCA_DIR:
        return False
    if len(partes) > 1 and partes[0] not in PASTAS_OK:
        return False
    if partes[0] == "gerador":
        if len(partes) > 2 and partes[1].startswith("dados"):
            return False
        # config.json e config.<COMPUTADOR>.json têm discos de uma máquina;
        # só o modelo vai
        if re.fullmatch(r"config(\..+)?\.json", nome) and nome != "config.exemplo.json":
            return False
        if nome in ("PARAR",):
            return False
    if partes[0] == "validacao":
        # só o código, a documentação, as características das gravações reais
        # e os parâmetros finais; os registros das rodadas (logs, rodadas
        # arquivadas, depuração) são saídas desta máquina, com caminhos locais
        if len(partes) == 2:
            if not (nome.endswith((".py", ".md")) or nome == "parametros_por_especie.json"):
                return False
        elif partes[1] != "dados_reais":
            return False
    if nome == "maquina.json":          # resultado de adapta_maquina.py desta máquina
        return False
    if partes[0] == "portatil" and len(partes) > 1 and partes[1] == "python" \
            and completo is False:
        return False
    return True


def copia_projeto(destino, completo):
    """completo=True: com o Python portátil (instalador); False: só código."""
    n = 0
    for pasta, dirs, arqs in os.walk(PROJETO):
        rel_p = os.path.relpath(pasta, PROJETO)
        if rel_p == ".":
            rel_p = ""
        # poda cedo o que nunca entra
        dirs[:] = [d for d in dirs if d not in NUNCA_DIR and not (
            rel_p == "" and d not in PASTAS_OK) and not (
            rel_p == "gerador" and d.startswith("dados")) and not (
            rel_p == "portatil" and d == "python" and not completo) and not (
            rel_p == "validacao" and d != "dados_reais")]
        for a in arqs:
            rel = os.path.join(rel_p, a) if rel_p else a
            if not entra(rel, completo):
                continue
            alvo = os.path.join(destino, rel)
            os.makedirs(os.path.dirname(alvo), exist_ok=True)
            shutil.copy2(os.path.join(pasta, a), alvo)
            n += 1
    return n


def limpa_textos(raiz):
    """Tira caminhos pessoais conhecidos e confere que não sobrou nenhum."""
    # captura_menu.py tinha a pasta do projeto escrita por extenso
    alvo = os.path.join(raiz, "captura_menu.py")
    if os.path.exists(alvo):
        with open(alvo, encoding="utf-8") as f:
            t = f.read()
        t2 = re.sub(r'sys\.path\.insert\(0,\s*r?"[A-Za-z]:\\[^"]*"\)',
                    "sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))",
                    t)
        if t2 != t:
            with open(alvo, "w", encoding="utf-8", newline="") as f:
                f.write(t2)
    ruins = []
    for pasta, _, arqs in os.walk(raiz):
        if os.sep + os.path.join("portatil", "python") in pasta + os.sep:
            continue                      # bibliotecas de terceiros
        for a in arqs:
            if a.lower().endswith(EXT_TEXTO):
                p = os.path.join(pasta, a)
                with open(p, encoding="utf-8", errors="ignore") as f:
                    for i, linha in enumerate(f, 1):
                        if PROIBIDO.search(linha):
                            ruins.append("%s:%d: %s" % (os.path.relpath(p, raiz),
                                                       i, linha.strip()[:100]))
    if ruins:
        raise SystemExit("Dado pessoal/desta máquina no pacote:\n  "
                         + "\n  ".join(ruins))


def faz_icone(caminho):
    """Ícone simples: folha verde com um potencial de ação."""
    from PIL import Image, ImageDraw
    n = 256
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((8, 8, n - 8, n - 8), radius=48, fill=(18, 32, 28, 255))
    d.ellipse((40, 30, 216, 226), fill=(46, 160, 90, 255))
    d.line((128, 210, 128, 60), fill=(20, 90, 50, 255), width=8)
    pts = [(28, 150), (80, 150), (100, 150), (118, 70), (138, 200), (156, 140),
           (176, 150), (228, 150)]
    d.line(pts, fill=(255, 225, 60, 255), width=14, joint="curve")
    im.save(caminho, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
                            (128, 128), (256, 256)])


def tamanho(p):
    if os.path.isfile(p):
        return os.path.getsize(p)
    return sum(os.path.getsize(os.path.join(d, f))
               for d, _, fs in os.walk(p) for f in fs)


def mb(x):
    return "%.0f MB" % (x / 1024 ** 2)


def apaga(p):
    if os.path.isdir(p):
        for k in range(5):
            try:
                shutil.rmtree(p)
                return
            except OSError:
                time.sleep(1 + k)
        shutil.rmtree(p)
    elif os.path.exists(p):
        os.remove(p)


def zera_dono(ti):
    ti.uid = ti.gid = 0
    ti.uname = ti.gname = ""
    return ti


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trabalho", default=os.path.join(
        os.environ.get("TEMP", AQUI), "pmi_instalador_build"),
        help="pasta temporária de montagem (fora do OneDrive)")
    ap.add_argument("--versao", default="1.0")
    ap.add_argument("--nivel", type=int, default=9, help="compressão xz, 0 a 9")
    a = ap.parse_args()

    py = os.path.join(PROJETO, "portatil", "python", "python.exe")
    if not os.path.exists(py):
        raise SystemExit("Falta o Python portátil: rode portatil\\monta_portatil.py")

    trab = os.path.abspath(a.trabalho)
    pacote = os.path.join(trab, "pacote")
    fonte = os.path.join(trab, "fonte", "GemeoDigital")
    for p in (pacote, os.path.dirname(fonte), os.path.join(trab, "build"),
              os.path.join(trab, "dist")):
        apaga(p)
    os.makedirs(pacote)
    os.makedirs(fonte)
    data = time.strftime("%Y-%m-%d")
    versao = "%s.%s" % (a.versao, time.strftime("%Y%m%d"))

    # ---- 1. pacote do instalador (com o Python portátil)
    print("[1/5] copiando o projeto para %s" % pacote)
    n = copia_projeto(pacote, completo=True)
    # instalar.bat cria um .venv com o Python do sistema: não faz sentido
    # numa instalação que já traz o Python
    os.remove(os.path.join(pacote, "instalar.bat"))
    for nome in ("abrir_simulador.pyw", "desinstala.py"):
        shutil.copy2(os.path.join(AQUI, nome), pacote)
    ico = os.path.join(trab, "icone.ico")
    faz_icone(ico)
    shutil.copy2(ico, pacote)
    print("      %d arquivos, %s" % (n, mb(tamanho(pacote))))

    print("[2/5] conferindo dados pessoais")
    limpa_textos(pacote)

    # ---- 2. código-fonte
    print("[3/5] código-fonte em %s" % fonte)
    copia_projeto(fonte, completo=False)
    os.makedirs(os.path.join(fonte, "instalador"))
    for nome in ("instalador.py", "abrir_simulador.pyw", "desinstala.py",
                 "monta_instalador.py", "monta_instalador.bat", "LEIAME.md",
                 "LEIA-ME_INSTALADOR.modelo.txt"):
        shutil.copy2(os.path.join(AQUI, nome), os.path.join(fonte, "instalador"))
    limpa_textos(fonte)

    # ---- leia-me com os tamanhos (o do .exe é preenchido no fim)
    with open(os.path.join(AQUI, "LEIA-ME_INSTALADOR.modelo.txt"),
              encoding="utf-8") as f:
        modelo = f.read()
    instalado = tamanho(pacote)

    # ---- 3. comprime
    print("[4/5] comprimindo (xz nível %d; leva alguns minutos)" % a.nivel)
    with open(os.path.join(trab, "versao.json"), "w", encoding="utf-8") as f:
        # o caminho relativo mais longo: o instalador recusa pasta de destino
        # que faça algum arquivo passar do limite de 260 caracteres do Windows
        maior = max(len(os.path.relpath(os.path.join(d, x), pacote))
                    for d, _, fs in os.walk(pacote) for x in fs)
        json.dump({"versao": versao, "data": data, "maior_caminho": maior}, f)
    # dentro do pacote vai uma versão sem o tamanho do .exe (não se sabe ainda)
    with open(os.path.join(pacote, "LEIA-ME_INSTALADOR.txt"), "w",
              encoding="utf-8-sig", newline="\r\n") as f:
        f.write(re.sub(r".*\{EXE\}.*\n", "", modelo).replace("{VERSAO}", versao)
                .replace("{DATA}", data).replace("{INSTALADO}", mb(instalado)))
    tar_xz = os.path.join(trab, "pacote.tar.xz")
    t0 = time.time()
    with lzma.open(tar_xz, "wb", preset=a.nivel) as xz:
        with tarfile.open(fileobj=xz, mode="w", format=tarfile.PAX_FORMAT) as tar:
            # portatil por último: o resto aparece primeiro na barra
            nomes = sorted(os.listdir(pacote), key=lambda x: (x == "portatil", x))
            for nome in nomes:
                tar.add(os.path.join(pacote, nome), arcname=nome, filter=zera_dono)
    print("      %s -> %s em %.0f s" % (mb(instalado), mb(tamanho(tar_xz)),
                                        time.time() - t0))

    # ---- 4. PyInstaller
    print("[5/5] PyInstaller --onefile")
    sep = os.pathsep
    cmd = [sys.executable, "-m", "PyInstaller", "--onefile", "--windowed",
           "--noconfirm", "--clean", "--name", NOME_EXE, "--icon", ico,
           "--add-data", tar_xz + sep + ".",
           "--add-data", os.path.join(trab, "versao.json") + sep + ".",
           "--add-data", ico + sep + ".",
           "--distpath", os.path.join(trab, "dist"),
           "--workpath", os.path.join(trab, "build"),
           "--specpath", trab,
           # nada disso é usado pelo instalador; deixa o .exe menor
           "--exclude-module", "numpy", "--exclude-module", "PIL",
           "--exclude-module", "unittest", "--exclude-module", "pydoc",
           os.path.join(AQUI, "instalador.py")]
    subprocess.check_call(cmd)
    exe = os.path.join(trab, "dist", NOME_EXE + ".exe")

    # ---- entrega
    os.makedirs(DIST, exist_ok=True)
    shutil.copy2(exe, os.path.join(DIST, NOME_EXE + ".exe"))
    zip_fonte = os.path.join(DIST, "codigo_fonte_GemeoDigital.zip")
    if os.path.exists(zip_fonte):
        os.remove(zip_fonte)
    with zipfile.ZipFile(zip_fonte, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        base = os.path.dirname(fonte)
        for d, _, fs in os.walk(fonte):
            for f in fs:
                p = os.path.join(d, f)
                z.write(p, os.path.relpath(p, base))
    t_exe = os.path.getsize(exe)
    with open(os.path.join(DIST, "LEIA-ME_INSTALADOR.txt"), "w",
              encoding="utf-8-sig", newline="\r\n") as f:
        f.write(modelo.replace("{VERSAO}", versao).replace("{DATA}", data)
                .replace("{INSTALADO}", mb(instalado)).replace("{EXE}", mb(t_exe)))
    print()
    print("pronto (versão %s):" % versao)
    print("  %s  %s" % (os.path.join(DIST, NOME_EXE + ".exe"), mb(t_exe)))
    print("  %s  %.1f MB" % (zip_fonte, os.path.getsize(zip_fonte) / 1024 ** 2))
    print("  instalado ocupa %s" % mb(instalado))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
