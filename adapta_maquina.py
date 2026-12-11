"""
Adapta o gêmeo digital à máquina em que foi instalado. Roda no fim da
instalação (e pode ser rodado de novo a qualquer momento).

O que depende do hardware, e o que se faz com cada coisa:

* CPU (Intel, AMD, ARM): nada a reinstalar. NumPy/SciPy usam OpenBLAS, que
  escolhe as instruções (SSE, AVX2, AVX-512) em tempo de execução. Só se
  registra o que foi detectado.
* Placa de vídeo: o simulador 3D precisa de OpenGL 3.3, que vem do DRIVER da
  máquina (Intel, AMD ou NVIDIA) — não de um pacote Python. Não há ROCm, CUDA
  nem nada específico de fabricante no programa. O teste abre um contexto
  OpenGL 3.3 num processo separado e lê qual placa respondeu.
* Notebook com duas placas (integrada + dedicada): o Windows costuma entregar
  a integrada. Grava a preferência "alto desempenho" do Windows (Configurações
  > Sistema > Tela > Gráficos) só para o python/pythonw DESTA instalação.
* Sem OpenGL 3.3 (máquina virtual, área de trabalho remota, driver antigo): se
  houver um renderizador por software em `portatil/mesa/` (Mesa llvmpipe), ele
  é ativado; senão o simulador avisa e o gerador de dados — que não usa a placa
  de vídeo — continua funcionando.
* Qualidade do simulador: alta (placa dedicada), média (integrada), baixa
  (por software).

O resultado vai para `maquina.json`, que o atalho do simulador lê.

Uso:  portatil\\python\\python.exe -E -s adapta_maquina.py [--sem-preferencia-gpu]
"""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
PY_DIR = os.path.join(AQUI, "portatil", "python")
MESA_DIR = os.path.join(AQUI, "portatil", "mesa")
SAIDA = os.path.join(AQUI, "maquina.json")
CHAVE_GPU = r"Software\Microsoft\DirectX\UserGpuPreferences"
SEM_JANELA = 0x08000000

TESTE_GL = r"""
import json, moderngl
try:
    ctx = moderngl.create_standalone_context(require=330)
    print(json.dumps({"ok": True, "versao": ctx.info.get("GL_VERSION", "?"),
                      "placa": ctx.info.get("GL_RENDERER", "?"),
                      "fabricante": ctx.info.get("GL_VENDOR", "?")}))
except Exception as e:
    print(json.dumps({"ok": False, "erro": str(e)[:300]}))
"""


def powershell(cmd):
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            cmd], capture_output=True, text=True, timeout=60,
                           creationflags=SEM_JANELA)
        return r.stdout.strip()
    except Exception:
        return ""


def cpu():
    ident = os.environ.get("PROCESSOR_IDENTIFIER", platform.processor())
    fab = ("Intel" if "Intel" in ident else "AMD" if "AMD" in ident
           else "ARM" if "ARM" in ident.upper() else "?")
    nome = powershell("(Get-CimInstance Win32_Processor | Select -First 1).Name")
    nucleos = powershell("(Get-CimInstance Win32_Processor | Measure-Object "
                         "NumberOfCores -Sum).Sum")
    simd = []
    try:
        from numpy.core._multiarray_umath import __cpu_features__ as f
        simd = [k for k in ("SSE42", "AVX", "AVX2", "FMA3", "AVX512F") if f.get(k)]
    except Exception:
        pass
    return {"fabricante": fab, "nome": nome or ident,
            "nucleos_fisicos": int(nucleos) if nucleos.isdigit() else None,
            "nucleos_logicos": os.cpu_count(), "instrucoes": simd}


def placas():
    txt = powershell("Get-CimInstance Win32_VideoController | ForEach-Object "
                     "{ $_.Name + '|' + $_.DriverVersion }")
    lista = []
    for linha in txt.splitlines():
        if "|" in linha:
            n, v = linha.split("|", 1)
            lista.append({"nome": n.strip(), "driver": v.strip()})
    return lista


def dedicada(nome):
    n = nome.lower()
    if "nvidia" in n or "geforce" in n or "quadro" in n or "rtx" in n:
        return True
    if ("radeon" in n or "amd" in n) and "graphics" not in n and "vega" not in n:
        return True          # "AMD Radeon(TM) Graphics" é a integrada do Ryzen
    if "arc" in n and "intel" in n:
        return True
    return False


def testa_gl():
    py = os.path.join(PY_DIR, "python.exe")
    if not os.path.exists(py):
        py = sys.executable
    try:
        r = subprocess.run([py, "-E", "-s", "-c", TESTE_GL], capture_output=True,
                           text=True, timeout=60, creationflags=SEM_JANELA)
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception as e:
        return {"ok": False, "erro": str(e)[:300]}


def ativa_mesa():
    """Copia o renderizador por software para junto do python. Devolve se havia."""
    if not os.path.isdir(MESA_DIR):
        return False
    for f in os.listdir(MESA_DIR):
        if f.lower().endswith(".dll"):
            shutil.copy2(os.path.join(MESA_DIR, f), os.path.join(PY_DIR, f))
    return True


def desativa_mesa():
    if not os.path.isdir(MESA_DIR):
        return
    for f in os.listdir(MESA_DIR):
        p = os.path.join(PY_DIR, f)
        if f.lower().endswith(".dll") and os.path.exists(p):
            os.remove(p)


def preferencia_gpu(grava):
    """Marca 'alto desempenho' para os executáveis desta instalação."""
    import winreg
    exes = [os.path.join(PY_DIR, e) for e in ("python.exe", "pythonw.exe")]
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CHAVE_GPU) as k:
        for e in exes:
            if grava:
                winreg.SetValueEx(k, e, 0, winreg.REG_SZ, "GpuPreference=2;")
            else:
                try:
                    winreg.DeleteValue(k, e)
                except OSError:
                    pass
    return exes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sem-preferencia-gpu", action="store_true")
    ap.add_argument("--remove", action="store_true",
                    help="desfaz a preferência de GPU (usado ao desinstalar)")
    a = ap.parse_args()

    if a.remove:
        preferencia_gpu(False)
        return 0

    r = {"quando": time.strftime("%Y-%m-%d %H:%M:%S"),
         "windows": platform.platform(), "cpu": cpu(), "placas": placas()}
    duas = len(r["placas"]) > 1 and any(dedicada(p["nome"]) for p in r["placas"])
    r["preferencia_gpu"] = False
    if duas and not a.sem_preferencia_gpu:
        try:
            preferencia_gpu(True)
            r["preferencia_gpu"] = True
        except OSError as e:
            r["preferencia_gpu_erro"] = str(e)

    desativa_mesa()                       # testa primeiro com o driver de verdade
    gl = testa_gl()
    r["renderizacao"] = "placa de vídeo"
    if not gl.get("ok") and ativa_mesa():
        gl = testa_gl()
        r["renderizacao"] = "software (Mesa llvmpipe)"
    r["opengl"] = gl

    if not gl.get("ok"):
        r["qualidade"] = None
        r["simulador"] = ("sem OpenGL 3.3: atualize o driver de vídeo. O gerador "
                          "de dados funciona mesmo assim.")
    elif r["renderizacao"].startswith("software") or "llvmpipe" in gl["placa"].lower():
        r["qualidade"] = "baixa"
    elif dedicada(gl["placa"]):
        r["qualidade"] = "alta"
    else:
        r["qualidade"] = "media"

    with open(SAIDA, "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=2)

    c = r["cpu"]
    print("CPU      %s (%s, %s núcleos, %s)" % (c["nome"], c["fabricante"],
                                              c["nucleos_logicos"],
                                              " ".join(c["instrucoes"]) or "?"))
    for p in r["placas"]:
        print("Placa    %s (driver %s)%s" % (p["nome"], p["driver"],
                                            "  [dedicada]" if dedicada(p["nome"]) else ""))
    if gl.get("ok"):
        print("OpenGL   %s em %s — %s" % (gl["versao"], gl["placa"], r["renderizacao"]))
    else:
        print("OpenGL   indisponível: %s" % gl.get("erro"))
    if r["preferencia_gpu"]:
        print("Duas placas: o simulador foi associado à placa dedicada.")
    print("Qualidade do simulador: %s" % (r["qualidade"] or "—"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
