"""
Instalador do Gêmeo digital PMI (arquivo único).

Este script vira o `PMI_GemeoDigital_Instalador.exe` pelo PyInstaller
(`--onefile`), carregando dentro dele o pacote `pacote.tar.xz` montado por
`monta_instalador.py`: o código do gêmeo, o gerador de dados e uma cópia
portátil do Python 3.11 com todas as bibliotecas. Quem instala não precisa
ter Python.

Instala no perfil do usuário, sem pedir administrador:

    programa   %LOCALAPPDATA%\\PMI_GemeoDigital
    dados      Documentos\\PMI_Dados          (o que o gerador produz)
    atalhos    Menu Iniciar\\Gêmeo digital PMI  (e, se pedido, na Área de trabalho)
    registro   HKCU\\...\\Uninstall\\PMI_GemeoDigital  (aparece em "Aplicativos instalados")

Uso pela linha de comando (opcional):

    PMI_GemeoDigital_Instalador.exe                       janela normal
    PMI_GemeoDigital_Instalador.exe --silencioso          sem perguntas
        [--destino PASTA] [--dados PASTA]
        [--sem-area-de-trabalho] [--sem-atalhos] [--sem-registro]
        [--log ARQUIVO]
"""
import argparse
import base64
import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import traceback

APP_ID = "PMI_GemeoDigital"
NOME = "Gêmeo digital PMI"
PASTA_MENU = "Gêmeo digital PMI"
MARCA = ".pmi_gemeo_instalado.json"   # prova de que a pasta é nossa
CHAVE_REG = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\%s" % APP_ID

SEM_JANELA = 0x08000000               # CREATE_NO_WINDOW


# ------------------------------------------------------------------ caminhos
def recurso(nome):
    """Arquivo embutido pelo PyInstaller (ou ao lado do script, ao testar)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, nome)


def pasta_especial(csidl):
    """Pasta do Windows pelo CSIDL (respeita redirecionamento para OneDrive)."""
    buf = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0:
        return buf.value
    return None


def documentos():
    return pasta_especial(0x0005) or os.path.join(os.path.expanduser("~"),
                                                  "Documents")


def area_de_trabalho():
    return pasta_especial(0x0010) or os.path.join(os.path.expanduser("~"),
                                                  "Desktop")


def menu_programas():
    return pasta_especial(0x0002) or os.path.join(
        os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs")


def destino_padrao():
    return os.path.join(os.environ.get("LOCALAPPDATA")
                        or os.path.expanduser("~\\AppData\\Local"), APP_ID)


def dados_padrao():
    return os.path.join(documentos(), "PMI_Dados")


def versao():
    try:
        with open(recurso("versao.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"versao": "dev", "data": "?"}


# ------------------------------------------------------------- verificações
def windows_64():
    arq = (os.environ.get("PROCESSOR_ARCHITEW6432")
           or os.environ.get("PROCESSOR_ARCHITECTURE") or platform.machine())
    return arq.upper() in ("AMD64", "X86_64", "ARM64")


def pasta_vazia_ou_nossa(p):
    if not os.path.exists(p):
        return True
    if not os.path.isdir(p):
        return False
    return not os.listdir(p) or os.path.exists(os.path.join(p, MARCA))


def gerador_rodando(destino):
    """O pai grava estado/pai.json a cada 30 s enquanto vive."""
    for buf in (os.path.join(destino, "buffer"),
                os.path.join(destino, "gerador", "dados")):
        est = os.path.join(buf, "estado", "pai.json")
        if os.path.exists(est):
            try:
                with open(est, encoding="utf-8") as f:
                    d = json.load(f)
            except (OSError, ValueError):
                d = {}
            if time.time() - os.path.getmtime(est) < 90 and not d.get("parado"):
                return True
    return False


def processos_na_pasta(destino):
    """PIDs de programas rodando a partir da pasta (simulador aberto etc.)."""
    ps = ("$p = '%s'; Get-CimInstance Win32_Process | Where-Object { "
          "$_.ExecutablePath -and $_.ExecutablePath.StartsWith($p + '\\', "
          "[StringComparison]::OrdinalIgnoreCase) } | ForEach-Object { $_.ProcessId }"
          % destino.replace("'", "''"))
    try:
        r = _powershell(ps)
        return [int(x) for x in r.split() if x.strip().isdigit()]
    except Exception:
        return []


# ---------------------------------------------------------------- PowerShell
def _powershell(script):
    cod = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive",
                        "-ExecutionPolicy", "Bypass", "-EncodedCommand", cod],
                       capture_output=True, text=True, creationflags=SEM_JANELA,
                       timeout=120)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "powershell falhou")
    return r.stdout


def cria_atalhos(lista):
    """lista de dicts: lnk, alvo, args, pasta, icone, descricao."""
    linhas = ["$s = New-Object -ComObject WScript.Shell"]
    for a in lista:
        q = lambda t: "'" + str(t).replace("'", "''") + "'"
        linhas += [
            "$l = $s.CreateShortcut(%s)" % q(a["lnk"]),
            "$l.TargetPath = %s" % q(a["alvo"]),
            "$l.Arguments = %s" % q(a.get("args", "")),
            "$l.WorkingDirectory = %s" % q(a.get("pasta", "")),
            "$l.Description = %s" % q(a.get("descricao", "")),
        ]
        if a.get("icone"):
            linhas.append("$l.IconLocation = %s" % q(a["icone"] + ",0"))
        linhas.append("$l.Save()")
    _powershell("\n".join(linhas))


# ------------------------------------------------------------------- registro
def registra(destino, dados, tamanho_kb, v):
    import winreg
    pyw = os.path.join(destino, "portatil", "python", "pythonw.exe")
    des = os.path.join(destino, "desinstala.py")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CHAVE_REG) as k:
        val = {
            "DisplayName": NOME,
            "DisplayVersion": v.get("versao", "1.0"),
            "Publisher": "TCC - Interface planta-máquina",
            "InstallLocation": destino,
            "DisplayIcon": os.path.join(destino, "icone.ico"),
            "UninstallString": '"%s" -E -s "%s"' % (pyw, des),
            "QuietUninstallString": '"%s" -E -s "%s" --silencioso' % (pyw, des),
            "Comments": "Dados do gerador em %s" % dados,
        }
        for nome, valor in val.items():
            winreg.SetValueEx(k, nome, 0, winreg.REG_SZ, valor)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, int(tamanho_kb))
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)


# --------------------------------------------------------------- instalação
class Falha(Exception):
    pass


def tamanho_pasta(p):
    t = 0
    for d, _, fs in os.walk(p):
        for f in fs:
            try:
                t += os.path.getsize(os.path.join(d, f))
            except OSError:
                pass
    return t


def apaga_programa_antigo(destino, relata):
    """Reinstalação: tira o programa antigo, mas preserva o buffer do gerador."""
    for nome in os.listdir(destino):
        if nome in ("buffer",):
            continue
        p = os.path.join(destino, nome)
        relata("Removendo versão anterior: %s" % nome)
        for k in range(6):
            try:
                if os.path.isdir(p):
                    shutil.rmtree(p)
                else:
                    os.remove(p)
                break
            except OSError:
                time.sleep(1.0 + k)
        else:
            raise Falha("Não consegui remover %s. Feche o simulador e o gerador "
                        "e tente de novo." % p)


def instala(op, relata, progresso):
    """op: destino, dados, atalhos(bool), area(bool), registro(bool).
    relata(texto) e progresso(fração 0..1) informam a interface."""
    destino = os.path.abspath(op["destino"])
    dados = os.path.abspath(op["dados"])
    v = versao()

    if not windows_64():
        raise Falha("Este programa precisa do Windows 10 ou 11 de 64 bits.")
    if os.path.normcase(dados).startswith(os.path.normcase(destino + os.sep)) \
            or os.path.normcase(dados) == os.path.normcase(destino):
        raise Falha("A pasta de dados não pode ficar dentro da pasta do "
                    "programa (ela seria apagada ao desinstalar).")
    folga = 259 - 1 - int(v.get("maior_caminho", 130))
    if len(destino) > folga:
        raise Falha("O caminho da pasta de instalação é longo demais (%d "
                    "caracteres; o máximo é %d, por causa do limite de "
                    "caminhos do Windows).\nEscolha uma pasta mais curta, por "
                    "exemplo C:\\PMI_GemeoDigital." % (len(destino), folga))
    if not pasta_vazia_ou_nossa(destino):
        raise Falha("A pasta de instalação já existe e tem outros arquivos:\n%s\n"
                    "Escolha uma pasta nova ou vazia." % destino)

    pacote = recurso("pacote.tar.xz")
    if not os.path.exists(pacote):
        raise Falha("Pacote interno não encontrado (%s)." % pacote)

    if os.path.exists(os.path.join(destino, MARCA)):
        if gerador_rodando(destino):
            raise Falha("O gerador de dados desta instalação está rodando.\n"
                        "Pare-o pelo atalho \"Gerador de dados – parar\", espere "
                        "um minuto e rode o instalador de novo.")
        if processos_na_pasta(destino):
            raise Falha("O simulador ou o gerador ainda está aberto. Feche-o e "
                        "rode o instalador de novo.")
        apaga_programa_antigo(destino, relata)

    os.makedirs(destino, exist_ok=True)
    os.makedirs(dados, exist_ok=True)

    # --- extração -------------------------------------------------------
    relata("Lendo o pacote...")
    with tarfile.open(pacote, "r:xz") as tar:
        membros = tar.getmembers()
        total = sum(m.size for m in membros) or 1
        feito = 0
        for i, m in enumerate(membros):
            if hasattr(tarfile, "data_filter"):
                tar.extract(m, destino, filter="data")
            else:
                if m.name.startswith(("/", "\\")) or ".." in m.name.split("/"):
                    raise Falha("Pacote corrompido (caminho inválido).")
                tar.extract(m, destino)
            feito += m.size
            if i % 50 == 0:
                progresso(0.9 * feito / total)
                relata("Copiando arquivos... %d de %d" % (i + 1, len(membros)))
    progresso(0.9)

    # --- configuração do gerador ----------------------------------------
    relata("Configurando o gerador de dados...")
    cfg = {
        "_comentario": ("Escrito pelo instalador. 'buffer' (relativo a esta "
                        "pasta) é onde os ensaios nascem; 'destino' é onde ficam "
                        "os dados prontos. Edite à vontade com o gerador parado."),
        "buffer": "..\\buffer",
        "destino": dados,
        "buffer_livre_min_gb": 2.0,
        "destino_livre_min_gb": 2.0,
        "atraso_max_gb": 5.0,
        "atraso_min_gb": 1.0,
    }
    with open(os.path.join(destino, "gerador", "config.json"), "w",
              encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    leia = os.path.join(dados, "LEIA-ME.txt")
    if not os.path.exists(leia):
        with open(leia, "w", encoding="utf-8-sig") as f:
            f.write(
                "Pasta de dados do gerador do Gêmeo digital PMI.\r\n\r\n"
                "Cada hora de produção vira uma pasta AAAA-MM-DDTHH com:\r\n"
                "  indice_<hora>.csv   uma linha por ensaio (configuração e resumo do sinal)\r\n"
                "  audio\\<id>.wav      o sinal medido: WAV 32 bits float, 1000 amostras/s,\r\n"
                "                      2 canais (bruto e saída do conversor), em milivolts\r\n\r\n"
                "Enquanto o gerador roda, os ensaios nascem em\r\n  %s\r\n"
                "e são trazidos para cá assim que fecham. O índice da hora chega\r\n"
                "quando a hora termina (ou quando o gerador é parado).\r\n\r\n"
                "Desinstalar o programa NÃO apaga esta pasta.\r\n"
                % os.path.join(destino, "buffer"))

    # --- adaptação ao hardware desta máquina -------------------------------
    # Nenhum pacote depende do fabricante (sem ROCm/CUDA; o OpenBLAS escolhe as
    # instruções da CPU sozinho; o OpenGL vem do driver). O que muda de máquina
    # para máquina é configuração: qual placa responde, se há duas placas, se
    # existe OpenGL 3.3, e a qualidade do simulador. Ver adapta_maquina.py.
    relata("Detectando processador e placa de vídeo...")
    progresso(0.92)
    try:
        r = subprocess.run(
            [os.path.join(destino, "portatil", "python", "python.exe"), "-E", "-s",
             os.path.join(destino, "adapta_maquina.py")],
            cwd=destino, capture_output=True, text=True, timeout=180,
            creationflags=SEM_JANELA)
        for linha in (r.stdout or "").strip().splitlines():
            relata(linha)
    except Exception as e:                     # não impede a instalação
        relata("Não consegui testar a placa de vídeo (%s); o simulador usará a "
               "qualidade média." % e)

    # --- atalhos ----------------------------------------------------------
    criados = []
    if op.get("atalhos", True):
        relata("Criando atalhos...")
        pyw = os.path.join(destino, "portatil", "python", "pythonw.exe")
        ico = os.path.join(destino, "icone.ico")
        base = [
            dict(nome="Gêmeo digital (simulador 3D)", alvo=pyw,
                 args='-E -s "%s"' % os.path.join(destino, "abrir_simulador.pyw"),
                 descricao="Simulador 3D da planta e da cadeia de medição",
                 area=True),
            dict(nome="Gêmeo digital (qualidade baixa, máquina fraca)", alvo=pyw,
                 args='-E -s "%s" --qualidade baixa'
                 % os.path.join(destino, "abrir_simulador.pyw"),
                 descricao="Simulador 3D com menos detalhes", area=False),
            dict(nome="Gerador de dados – iniciar",
                 alvo=os.path.join(destino, "iniciar.bat"),
                 descricao="Inicia o gerador de dados em segundo plano", area=True),
            dict(nome="Gerador de dados – situação",
                 alvo=os.path.join(destino, "situacao.bat"),
                 descricao="Mostra se o gerador está rodando e o que já fez",
                 area=True),
            dict(nome="Gerador de dados – parar",
                 alvo=os.path.join(destino, "parar.bat"),
                 descricao="Pede ao gerador para parar com calma", area=True),
            dict(nome="Pasta de dados do gerador", alvo=dados,
                 descricao="Onde ficam os dados gerados", area=False, sem_icone=True),
            dict(nome="Leia-me", alvo=os.path.join(destino, "LEIA-ME_INSTALADOR.txt"),
                 descricao="Como usar", area=False, sem_icone=True),
            dict(nome="Desinstalar o Gêmeo digital PMI", alvo=pyw,
                 args='-E -s "%s"' % os.path.join(destino, "desinstala.py"),
                 descricao="Remove o programa (os dados ficam)", area=False),
        ]
        menu = os.path.join(menu_programas(), PASTA_MENU)
        os.makedirs(menu, exist_ok=True)
        lista = []
        for b in base:
            alvos = [os.path.join(menu, b["nome"] + ".lnk")]
            if b["area"] and op.get("area", True):
                alvos.append(os.path.join(area_de_trabalho(), b["nome"] + ".lnk"))
            for lnk in alvos:
                lista.append(dict(lnk=lnk, alvo=b["alvo"], args=b.get("args", ""),
                                  pasta=destino, descricao=b["descricao"],
                                  icone=None if b.get("sem_icone") else ico))
                criados.append(lnk)
        cria_atalhos(lista)
        criados.append(menu)          # a pasta do menu, removida por último

    # --- marca e registro ------------------------------------------------
    progresso(0.95)
    marca = {"app": APP_ID, "versao": v.get("versao"), "data_pacote": v.get("data"),
             "instalado_em": time.strftime("%Y-%m-%d %H:%M:%S"),
             "destino": destino, "dados": dados, "atalhos": criados,
             "registro": bool(op.get("registro", True))}
    with open(os.path.join(destino, MARCA), "w", encoding="utf-8") as f:
        json.dump(marca, f, ensure_ascii=False, indent=2)
    if op.get("registro", True):
        relata("Registrando em Aplicativos instalados...")
        registra(destino, dados, tamanho_pasta(destino) // 1024, v)
    progresso(1.0)
    relata("Pronto.")
    return marca


# ------------------------------------------------------------------ janela
def janela(args):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    v = versao()
    try:                          # texto nítido em telas com escala > 100 %
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    raiz = tk.Tk()
    raiz.title("Instalar o %s" % NOME)
    raiz.resizable(False, False)
    try:
        raiz.iconbitmap(recurso("icone.ico"))
    except Exception:
        pass

    f = ttk.Frame(raiz, padding=16)
    f.grid()
    ttk.Label(f, text=NOME, font=("Segoe UI", 15, "bold")).grid(
        row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(f, justify="left", wraplength=int(560 * raiz.winfo_fpixels("1i") / 96), text=(
        "Simulador 3D da interface planta–máquina (TCC) e gerador de dados em "
        "lote. Já vem com o Python e as bibliotecas: não é preciso instalar "
        "mais nada. Requer Windows 10/11 de 64 bits e placa de vídeo com "
        "OpenGL 3.3.\nVersão %s (%s). Não pede administrador: instala só "
        "para este usuário." % (v.get("versao"), v.get("data")))).grid(
        row=1, column=0, columnspan=3, sticky="w", pady=(4, 12))

    var_dest = tk.StringVar(value=args.destino or destino_padrao())
    var_dados = tk.StringVar(value=args.dados or dados_padrao())
    var_area = tk.BooleanVar(value=not args.sem_area_de_trabalho)
    var_abrir = tk.BooleanVar(value=False)

    def escolhe(var, sufixo):
        p = filedialog.askdirectory(initialdir=os.path.dirname(var.get()),
                                    mustexist=False)
        if p:
            p = os.path.normpath(p)
            if sufixo and os.path.basename(p).lower() != sufixo.lower():
                p = os.path.join(p, sufixo)
            var.set(p)

    ttk.Label(f, text="Instalar o programa em:").grid(row=2, column=0,
                                                       columnspan=3, sticky="w")
    ttk.Entry(f, textvariable=var_dest, width=70).grid(row=3, column=0,
                                                       columnspan=2, sticky="we")
    ttk.Button(f, text="Procurar...",
               command=lambda: escolhe(var_dest, APP_ID)).grid(row=3, column=2,
                                                               padx=(6, 0))
    ttk.Label(f, text="Gravar os dados do gerador em:").grid(
        row=4, column=0, columnspan=3, sticky="w", pady=(10, 0))
    ttk.Entry(f, textvariable=var_dados, width=70).grid(row=5, column=0,
                                                        columnspan=2, sticky="we")
    ttk.Button(f, text="Procurar...",
               command=lambda: escolhe(var_dados, "PMI_Dados")).grid(
        row=5, column=2, padx=(6, 0))
    ttk.Label(f, foreground="#555", wraplength=int(560 * raiz.winfo_fpixels("1i") / 96), justify="left", text=(
        "O gerador roda até ser parado e pode produzir de centenas de MB a alguns GB por hora; "
        "escolha um disco com espaço. Se a pasta Documentos estiver no "
        "OneDrive, os dados também serão enviados para a nuvem.")).grid(
        row=6, column=0, columnspan=3, sticky="w", pady=(2, 8))
    ttk.Checkbutton(f, text="Criar atalhos também na Área de trabalho",
                    variable=var_area).grid(row=7, column=0, columnspan=3,
                                            sticky="w")
    ttk.Checkbutton(f, text="Abrir o simulador 3D ao terminar",
                    variable=var_abrir).grid(row=8, column=0, columnspan=3,
                                             sticky="w")

    barra = ttk.Progressbar(f, length=560, maximum=1000)
    barra.grid(row=9, column=0, columnspan=3, sticky="we", pady=(14, 4))
    var_msg = tk.StringVar(value="")
    ttk.Label(f, textvariable=var_msg, width=80).grid(row=10, column=0,
                                                      columnspan=3, sticky="w")
    botoes = ttk.Frame(f)
    botoes.grid(row=11, column=0, columnspan=3, sticky="e", pady=(10, 0))
    b_inst = ttk.Button(botoes, text="Instalar")
    b_sair = ttk.Button(botoes, text="Cancelar", command=raiz.destroy)
    b_inst.grid(row=0, column=0, padx=4)
    b_sair.grid(row=0, column=1)

    fila = []

    def relata(t):
        fila.append(("msg", t))

    def progresso(x):
        fila.append(("prog", x))

    def trabalho(op):
        try:
            fila.append(("ok", instala(op, relata, progresso)))
        except Falha as e:
            fila.append(("erro", str(e)))
        except Exception:
            fila.append(("erro", "Erro inesperado:\n" + traceback.format_exc()))

    def vigia():
        while fila:
            tipo, x = fila.pop(0)
            if tipo == "msg":
                var_msg.set(x)
            elif tipo == "prog":
                barra["value"] = 1000 * x
            elif tipo == "erro":
                messagebox.showerror("Instalação não concluída", x)
                b_inst.state(["!disabled"])
                b_sair.state(["!disabled"])
                var_msg.set("Instalação não concluída.")
                return
            elif tipo == "ok":
                messagebox.showinfo("Instalado", (
                    "%s instalado em:\n%s\n\nDados do gerador:\n%s\n\n"
                    "Use os atalhos no Menu Iniciar (pasta \"%s\").\n"
                    "Para remover: Configurações > Aplicativos > Aplicativos "
                    "instalados, ou o atalho \"Desinstalar\"."
                    % (NOME, x["destino"], x["dados"], PASTA_MENU)))
                if var_abrir.get():
                    d = x["destino"]
                    subprocess.Popen([os.path.join(d, "portatil", "python",
                                                   "pythonw.exe"), "-E", "-s",
                                      os.path.join(d, "abrir_simulador.pyw")],
                                     cwd=d)
                raiz.destroy()
                return
        raiz.after(100, vigia)

    def comeca():
        op = dict(destino=var_dest.get().strip(), dados=var_dados.get().strip(),
                  atalhos=not args.sem_atalhos, area=var_area.get(),
                  registro=not args.sem_registro)
        if not op["destino"] or not op["dados"]:
            messagebox.showerror("Faltam pastas", "Escolha as duas pastas.")
            return
        b_inst.state(["disabled"])
        b_sair.state(["disabled"])
        threading.Thread(target=trabalho, args=(op,), daemon=True).start()
        raiz.after(100, vigia)

    b_inst.configure(command=comeca)
    raiz.mainloop()
    return 0


# --------------------------------------------------------------------- main
def main():
    # o .exe não tem console: sem isto o argparse quebraria ao escrever
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    ap = argparse.ArgumentParser(prog="PMI_GemeoDigital_Instalador",
                                 description="Instalador do %s" % NOME)
    ap.add_argument("--silencioso", action="store_true",
                    help="instala sem janela, com os valores padrão (ou /S)")
    ap.add_argument("--destino", help="pasta do programa")
    ap.add_argument("--dados", help="pasta onde o gerador grava os dados")
    ap.add_argument("--sem-area-de-trabalho", action="store_true")
    ap.add_argument("--sem-atalhos", action="store_true")
    ap.add_argument("--sem-registro", action="store_true")
    ap.add_argument("--log", help="arquivo de registro (modo silencioso)")
    args = ap.parse_args(["--silencioso" if a in ("/S", "/s") else a
                          for a in sys.argv[1:]])

    if not args.silencioso:
        return janela(args)

    if args.log:
        os.makedirs(os.path.dirname(os.path.abspath(args.log)), exist_ok=True)
    log = open(args.log, "a", encoding="utf-8") if args.log else None

    def relata(t):
        if log:
            log.write(time.strftime("%H:%M:%S ") + t + "\n")
            log.flush()

    op = dict(destino=args.destino or destino_padrao(),
              dados=args.dados or dados_padrao(),
              atalhos=not args.sem_atalhos, area=not args.sem_area_de_trabalho,
              registro=not args.sem_registro)
    try:
        m = instala(op, relata, lambda x: None)
        relata("instalado: " + json.dumps(m, ensure_ascii=False))
        return 0
    except Exception as e:
        relata("FALHOU: %s\n%s" % (e, traceback.format_exc()))
        return 1


if __name__ == "__main__":
    sys.exit(main())
