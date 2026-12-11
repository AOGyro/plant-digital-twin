"""
Trabalhador: roda ensaios do gêmeo em laço infinito e grava os resultados.

Cada ensaio vira **uma linha** no CSV da hora e **um arquivo de áudio** sem
compressão com o sinal medido. A linha guarda a configuração inteira e um
resumo; a série temporal fica no áudio, porque um minuto a 1 kHz já são
60 000 amostras e não cabe em célula de planilha.

O áudio é WAV PCM de 32 bits em ponto flutuante, com dois canais:

    canal 0   sinal bruto referido à entrada, em milivolts
    canal 1   saída do conversor (depois do SINC³ a 20 amostras por segundo),
              em milivolts, mantida entre atualizações

A taxa do arquivo é 1/passo: com o passo de 1 ms, 1000 amostras por segundo.

É um processo filho: quem o vigia e reinicia é `pai.py`. Ele não decide nada
sobre paralelismo nem sobre mover arquivos — só produz.

Uso (normalmente quem chama é o pai):
    python trabalhador.py --trabalhador 0 --semente 1234
"""
import argparse
import os
import sys
import time
import traceback

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.dirname(AQUI))      # a pasta do gêmeo

import comum
import planta as pl
import fisiologia as fis
import aquisicao as aq
import ferramentas as fr

PASSO_GRAFO_M = 0.01             # resolução espacial da fisiologia


def versao_modelo():
    """Os parâmetros que definem a forma do sinal, gravados em cada linha.

    Se algum deles mudar, os dados antigos continuam identificáveis pela
    própria tabela, sem depender de lembrar quando a mudança foi feita.
    """
    import hashlib
    import json
    # parâmetros por espécie (calibrados): entram por um resumo curto; o
    # conteúdo completo está em planta.ESPECIES[...]["fisiologia"]
    por_esp = json.dumps([e.get("fisiologia", {}) for e in pl.ESPECIES]
                         + [fis.VARIAB_PADRAO], sort_keys=True)
    return ("2026-11-21 v0.4d grafo=%.0fmm lam=%.0fmm k_e=%.3f vista=%.2f "
            "recruta=%.0fms tauCa=%.0fms tauH=%.0fms vp_bomba=%.2f especies=%s"
            % (PASSO_GRAFO_M * 1000, fis.LAM_ELETRODO * 1000, aq.K_E_SUPERFICIE,
               fis.VISTA_FATOR, fis.T_RECRUTA, fis.TAU_CA,
               fis.TAU_HCA_FECHA, fis.VP_BOMBA,
               hashlib.sha1(por_esp.encode()).hexdigest()[:8]))

MATERIAIS = ("prata", "cobre", "ouro")
FAIXAS_AMBIENTE = {
    "temperatura": (10.0, 36.0),
    "luz": (0.0, 1.0),
    "vento": (0.0, 0.9),
    "umidade": (0.15, 0.95),
}


def sorteia(rng):
    """Uma configuração completa de ensaio, tirada ao acaso."""
    ferr_idx = int(rng.choice([i for i, f in enumerate(fr.FERRAMENTAS)
                               if f["efeito"] != "olhar"]))
    f = fr.FERRAMENTAS[ferr_idx]
    lo, hi, _ = f["faixa"]
    inten = float(rng.uniform(lo, hi)) if hi > lo else float(f["val"])
    return {
        "especie_idx": int(rng.integers(0, len(pl.ESPECIES))),
        "ferramenta_idx": ferr_idx,
        "intensidade": round(inten, 4),
        "distancia_alvo_cm": round(float(rng.uniform(2.0, 35.0)), 2),
        # desde a 0.4 a velocidade de condução é do indivíduo (fisiologia,
        # CV_VEL calibrado); a chave fica em 1 para as linhas antigas
        "v_ap_rel": 1.0,
        "ambiente": {k: round(float(rng.uniform(*v)), 4)
                     for k, v in FAIXAS_AMBIENTE.items()},
        "captura": {
            "material": str(rng.choice(MATERIAIS)),
            "gel": bool(rng.random() < 0.7),
            "fios": int(rng.choice([2, 3])),
            "intracelular": bool(rng.random() < 0.15),
        },
        "gaiola": bool(rng.random() < 0.25),
        "semente": int(rng.integers(1, 2 ** 31 - 1)),
    }


def roda(cfg, passo_ms, pre_s, janela_min, janela_max, passo_fis_ms=None):
    """Executa um ensaio. Devolve (bruto, adc, fs, resumo).

    Duas escalas de tempo: a planta avança em `passo_fis_ms` e o sinal no
    eletrodo é interpolado para `passo_ms`, onde roda a cadeia de aquisição
    (vetorizada, de uma vez, porque ela não realimenta a planta).
    """
    passo_fis_ms = passo_fis_ms or passo_ms
    esp = pl.ESPECIES[cfg["especie_idx"]]
    arv = pl.gera(semente=cfg["semente"], **esp["geo"])
    # a fisiologia roda no grafo fino (nós de 1 cm); ver Arvore.grafo_fino
    viz, cent, mapa = arv.grafo_fino(PASSO_GRAFO_M)
    folha_no = arv.eh_folha()[mapa]
    eletrodo = int(np.argmin(cent[:, 1] + 1e3 * folha_no))
    d = np.linalg.norm(cent - cent[eletrodo], axis=1)
    ferr = fr.FERRAMENTAS[cfg["ferramenta_idx"]]
    alvo_m = cfg["distancia_alvo_cm"] / 100.0
    ferida = None
    if ferr["efeito"] == "arranca":
        folhas = [i for i, s in enumerate(arv.segmentos) if s.folha]
        if folhas:
            base = {seg: int(np.where(mapa == seg)[0][0]) for seg in folhas}
            seg = min(folhas, key=lambda s_: abs(d[base[s_]] - alvo_m))
            alvo = base[seg]                       # nó fino da base da folha
            pai = arv.segmentos[seg].pai
            ferida = int(np.where(mapa == pai)[0][-1]) if pai >= 0 else alvo
        else:
            alvo = eletrodo
    elif fr.de_toque(ferr):
        alvo = int(np.argmin(np.abs(d - alvo_m)))
    else:
        alvo = eletrodo
    distancia_cm = float(d[alvo] * 100.0)

    v_ap = esp["v_ap"] * cfg["v_ap_rel"]
    # A planta nasce JÁ no ambiente sorteado: ela assenta (define o repouso
    # que o eletrodo toma como zero) nas condições do ensaio. Criar a 22 °C e
    # mudar depois era um salto brusco de temperatura — o repouso deslocava,
    # o arquivo começava com um degrau falso e, no frio, a planta disparava
    # sozinha a cada ~10 s enquanto se reacomodava.
    e = cfg["ambiente"]
    amb = fis.Ambiente(temperatura=e["temperatura"], alvo_temp=e["temperatura"],
                       luz=e["luz"], alvo_luz=e["luz"],
                       vento=e["vento"], alvo_vento=e["vento"],
                       umidade=e["umidade"], alvo_umid=e["umidade"])
    p = fis.Planta(n=len(cent), vizinhos=viz, pos=cent, v_ap=v_ap, amb=amb,
                   semente=cfg["semente"], prm=esp.get("fisiologia"),
                   variab=fis.VARIAB_PADRAO)
    v_ap = p.v_ap                    # a do indivíduo sorteado

    captura = aq.Captura(**cfg["captura"])
    cadeia = aq.Cadeia(dt=passo_ms / 1000.0, semente=cfg["semente"],
                       captura=captura)

    chegada = distancia_cm / 100.0 / v_ap if fr.de_toque(ferr) else 0.0
    janela = float(np.clip(1.5 * chegada + 25.0, janela_min, janela_max))
    dur_ms = (pre_s + janela) * 1000.0

    # --- 1) a planta, no passo grosso -----------------------------------
    n_fis = int(round(dur_ms / passo_fis_ms))
    i_estimulo = int(round(pre_s * 1000.0 / passo_fis_ms))
    v_fis = np.empty(n_fis + 1)
    u_fis = np.empty(n_fis + 1)
    v_fis[0] = p.potencial_extracelular(eletrodo, k_e=captura.k_e)
    u_fis[0] = p.amb.umidade
    ondas_antes = 0
    for i in range(n_fis):
        if i == i_estimulo:
            # controle: nada pode ter disparado antes do estímulo
            ondas_antes = int(p._prox_onda) - 1
            if ferr["efeito"] == "arranca":
                # no grafo fino a folha é uma fileira de nós: solta a base
                # dela e fere o último nó do ramo que a sustentava
                p.arranca_folha(alvo, ferida)
            else:
                fr.aplica(p, ferr, alvo, cfg["intensidade"], arv=arv)
        p.passo(passo_fis_ms)
        v_fis[i + 1] = p.potencial_extracelular(eletrodo, k_e=captura.k_e)
        u_fis[i + 1] = p.amb.umidade

    # --- 2) a cadeia, no passo fino, de uma vez -------------------------
    n = int(round(dur_ms / passo_ms))
    t_fino = (np.arange(1, n + 1)) * passo_ms
    t_fis = np.arange(n_fis + 1) * passo_fis_ms
    v = np.interp(t_fino, t_fis, v_fis)
    umid = np.interp(t_fino, t_fis, u_fis)
    t_est = pre_s * 1000.0
    contato = (t_fino >= t_est) & (t_fino < t_est + 500.0)
    acopl_pf = np.where(contato, aq.ACOPLAMENTO.get(ferr["acopl"], 0.0), 0.0)
    bruto, adc = cadeia.processa(v, acopl_pf, gaiola=cfg["gaiola"],
                                 umidade=umid)
    bruto = bruto.astype("f4")
    adc = adc.astype("f4")
    n_pre = int(round(pre_s * 1000.0 / passo_ms))

    base = float(np.mean(adc[:n_pre]))
    ruido = float(np.std(adc[:n_pre]))
    dep = adc[n_pre:] - base
    ip = int(np.argmax(np.abs(dep)))
    amp = float(dep[ip])
    pico = abs(amp)
    s = np.sign(amp) * (adc[n_pre:] - base)
    acima = np.where(s > 0.5 * pico)[0]
    largura = float((acima[-1] - acima[0]) * passo_ms / 1000.0) \
        if len(acima) > 1 else 0.0
    resumo = {
        "distancia_cm": round(distancia_cm, 2),
        "v_ap_mm_s": round(v_ap * 1000.0, 3),
        "segmento": int(mapa[alvo]),
        "n_segmentos": len(arv.segmentos),
        "n_nos": len(cent),
        "chegada_prevista_s": round(chegada, 2),
        "duracao_s": round(n * passo_ms / 1000.0, 3),
        "amplitude_mV": round(amp, 6),
        "latencia_s": round(ip * passo_ms / 1000.0, 3),
        "ruido_rms_mV": round(ruido, 8),
        "snr": round(pico / max(ruido, 1e-12), 3),
        "largura_meia_s": round(largura, 3),
        "ondas": int(p._prox_onda) - 1 - ondas_antes,
        "ondas_antes": ondas_antes,
        "respondeu": int(pico > 5.0 * ruido),
    }
    return bruto, adc, 1000.0 / passo_ms, resumo


def grava_wav(caminho, bruto, adc, fs):
    """WAV PCM float32 de dois canais, sem compressão."""
    from scipy.io import wavfile
    dados = np.empty((len(bruto), 2), dtype="f4")
    dados[:, 0] = bruto
    dados[:, 1] = adc
    wavfile.write(caminho, int(round(fs)), dados)
    return os.path.getsize(caminho)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trabalhador", type=int, required=True)
    ap.add_argument("--semente", type=int, default=0)
    ap.add_argument("--buffer", default=None)
    ap.add_argument("--passo-ms", type=float, default=None)
    ap.add_argument("--limite", type=int, default=0,
                    help="para depois de N ensaios (0 = infinito)")
    a = ap.parse_args()

    cfg = comum.carrega_config({"buffer": a.buffer, "passo_ms": a.passo_ms})
    raiz = cfg["buffer"]
    semente = a.semente or (int(time.time() * 1000) % (2 ** 31) + a.trabalhador)
    rng = np.random.default_rng(semente)

    versao = versao_modelo()
    # Marca desta rodada do filho (hora de início + processo) no identificador.
    # Sem ela o contador recomeçava em zero a cada reinício e um filho novo
    # gravava "<hora>_w00_000000.wav" por cima do de uma rodada anterior na
    # mesma hora — perdendo o áudio e duplicando o id na tabela.
    rodada = "%s%05d" % (time.strftime("%H%M%S"), os.getpid() % 100000)
    hora_atual, fh, wr = None, None, None
    feitos, falhas, t0 = 0, 0, time.perf_counter()
    try:
        while True:
            hora = comum.chave_hora()
            if hora != hora_atual:
                if fh:
                    fh.close()
                # um HD que estava dormindo responde "dispositivo inexistente"
                # (WinError 433) até girar; tenta de novo antes de desistir
                for tentativa in range(6):
                    try:
                        comum.prepara(raiz, hora)
                        break
                    except OSError:
                        if tentativa == 5:
                            raise
                        time.sleep(5.0 * (tentativa + 1))
                fh, wr = comum.abre_csv(
                    comum.caminho_indice(raiz, hora, a.trabalhador))
                hora_atual = hora

            livre = comum.livre_gb(raiz)
            if livre < cfg["buffer_livre_min_gb"]:
                comum.batimento(raiz, a.trabalhador,
                                {"estado": "esperando espaço",
                                 "livre_gb": round(livre, 1), "feitos": feitos})
                time.sleep(20.0)
                continue

            ensaio = sorteia(rng)
            t_ini = time.time()
            try:
                bruto, adc, fs, resumo = roda(
                    ensaio, cfg["passo_ms"], cfg["pre_estimulo_s"],
                    cfg["janela_min_s"], cfg["janela_max_s"],
                    cfg["passo_fis_ms"])
            except Exception:
                falhas += 1
                traceback.print_exc()
                time.sleep(1.0)
                continue

            ident = "%s_w%02d_%s_%05d" % (hora, a.trabalhador, rodada, feitos)
            rel = os.path.join("audio", ident + ".wav").replace("\\", "/")
            grava_wav(os.path.join(raiz, hora, "audio", ident + ".wav"),
                      bruto, adc, fs)

            f = fr.FERRAMENTAS[ensaio["ferramenta_idx"]]
            esp = pl.ESPECIES[ensaio["especie_idx"]]
            cap = ensaio["captura"]
            linha = {
                "id": ident,
                "data": time.strftime("%Y-%m-%d", time.localtime(t_ini)),
                "horario": time.strftime("%H:%M:%S", time.localtime(t_ini)),
                "t_inicio_unix": round(t_ini, 3),
                "especie": esp["nome"],
                "ferramenta": f["nome"],
                "efeito": f["efeito"],
                "tipo": "toque" if fr.de_toque(f) else "ambiente",
                "intensidade": ensaio["intensidade"],
                # "×" vira "x": o Excel em português lê CSV UTF-8 sem BOM
                # como ANSI e estraga caracteres fora do ASCII
                "unidade": f["uni"].strip().replace("×", "x") or "x",
                "temperatura_C": ensaio["ambiente"]["temperatura"],
                "luz": ensaio["ambiente"]["luz"],
                "vento": ensaio["ambiente"]["vento"],
                "umidade": ensaio["ambiente"]["umidade"],
                "material": cap["material"],
                "gel": int(cap["gel"]),
                "fios": cap["fios"],
                "intracelular": int(cap["intracelular"]),
                "gaiola": int(ensaio["gaiola"]),
                "arquivo_audio": rel,
                "fs_hz": fs,
                "canais": 2,
                "unidade_audio": "mV (canal 0 = bruto, canal 1 = ADC)",
                "passo_ms": cfg["passo_ms"],
                "passo_fis_ms": cfg["passo_fis_ms"],
                "pre_estimulo_s": cfg["pre_estimulo_s"],
                "semente": ensaio["semente"],
                "trabalhador": a.trabalhador,
                "versao_modelo": versao,
                "config_resumo": "%s | %s %.2f%s | %.0f cm | %s | %s%s" % (
                    esp["nome"], f["nome"], ensaio["intensidade"],
                    f["uni"].strip().replace("×", "x"), resumo["distancia_cm"],
                    aq.Captura(**cap).resumo(),
                    "gaiola" if ensaio["gaiola"] else "sem gaiola",
                    ""),
            }
            linha.update(resumo)
            wr.writerow(linha)
            fh.flush()
            feitos += 1

            comum.batimento(raiz, a.trabalhador, {
                "estado": "rodando", "feitos": feitos, "falhas": falhas,
                "hora": hora, "ultimo": ident,
                "ensaios_por_min": round(feitos / max(
                    (time.perf_counter() - t0) / 60.0, 1e-9), 2),
            })
            if a.limite and feitos >= a.limite:
                break
    finally:
        if fh:
            fh.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
