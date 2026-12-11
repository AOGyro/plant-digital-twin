"""
Modo narração do gêmeo digital: teleprompter e roteiro automático.

Abre o simulador normal (app.App) e, por cima, mostra numa faixa embaixo o
texto que o autor lê em cada passo. Quando o tempo de leitura estimado acaba,
o passo seguinte entra sozinho e executa a ação dele no simulador (troca de
espécie, toque, chama, gaiola, aceleração do tempo...). As setas adiantam ou
voltam, o espaço pausa.

Ao fechar (e a cada troca de passo) grava em `narracao_saida/` uma legenda
.srt com os tempos REAIS em que cada passo ficou na tela, e um .txt com o
roteiro.

Teclas (na janela do simulador ou no painel do navegador)
  →        próximo passo (no começo: inicia)
  ←        passo anterior (refaz a ação dele)
  espaço   pausa / continua (a simulação também para)
  T        mostra / oculta o teleprompter na janela do simulador
  Shift+Esc  sai

Uso
  python narracao.py [--roteiro narracao_roteiro.json] [--ocultar-texto]
                     [--painel] [--largura 1920 --altura 1080] [--qualidade alta]
  python narracao.py --teste 30 --rapido 0.2      (sem janela, para conferir)

O app.py não foi alterado: a narração é uma subclasse do App e entra pelo
gancho `roteiro` que o laço principal já chama a cada quadro.
"""
import argparse, datetime, json, math, os, queue, re, sys, textwrap, threading, time
import traceback

import numpy as np
import glfw
from PIL import Image, ImageDraw

import aquisicao as aq
import eletrodos
import planta as pl
from app import App, ESCALAS, T_DIVS
from ferramentas import FERRAMENTAS
from hud import Hud, _fonte, BORDA, TXT, FRACO, VERDE, AMBAR

AQUI = os.path.dirname(os.path.abspath(__file__))
CIANO = (90, 215, 235, 255)


# ---------------------------------------------------------------------------
# roteiro
# ---------------------------------------------------------------------------
def _limpa(p):
    """Palavra sem pontuação, em minúsculas (para achar "na_palavra")."""
    return re.sub(r"[^\wÀ-ÿ]", "", p.lower())


def carrega_roteiro(caminho):
    with open(caminho, encoding="utf-8") as f:
        r = json.load(f)
    pps = float(r.get("palavras_por_segundo", 2.6))
    passos = []
    for p in r["passos"]:
        texto = " ".join(str(p["texto"]).split())
        palavras = texto.split()
        taxa = float(p.get("palavras_por_segundo", pps))
        dur = (float(p["duracao"]) if p.get("duracao")
               else max(len(palavras), 1) / taxa)
        passos.append({"texto": texto, "palavras": palavras, "duracao": dur,
                       "acoes": list(p.get("acoes", []))})
    if not passos:
        raise SystemExit("o roteiro não tem passos")
    return passos, pps


def mmss(s):
    s = max(0, int(s))
    return "%d:%02d" % (s // 60, s % 60)


# ---------------------------------------------------------------------------
# legenda .srt
# ---------------------------------------------------------------------------
def blocos_legenda(texto, max_c=84):
    """Quebra o texto de um passo em blocos de até duas linhas."""
    frases = [f for f in re.split(r"(?<=[.!?])\s+", texto) if f]
    blocos = []
    for f in frases:
        if len(f) <= max_c:
            blocos.append(f)
            continue
        cur = ""
        for parte in re.split(r"(?<=[,;:])\s+", f):
            if not cur:
                cur = parte
            elif len(cur) + 1 + len(parte) <= max_c:
                cur += " " + parte
            else:
                blocos.append(cur)
                cur = parte
        if cur:
            blocos.append(cur)
    final = []
    for b in blocos:                         # o que ainda passou do limite
        if len(b) <= max_c:
            final.append(b)
            continue
        n = math.ceil(len(b) / max_c)
        alvo = len(b) / n
        cur = ""
        for w in b.split():
            if cur and len(cur) + 1 + len(w) > alvo + 6:
                final.append(cur)
                cur = w
            else:
                cur = (cur + " " + w).strip()
        if cur:
            final.append(cur)
    # junta pedaço muito curto com o vizinho, se couber
    junto = []
    for b in final:
        if junto and (len(b) < 22 or len(junto[-1]) < 22) \
                and len(junto[-1]) + 1 + len(b) <= max_c:
            junto[-1] += " " + b
        else:
            junto.append(b)
    return junto


def duas_linhas(b, max_l=42):
    if len(b) <= max_l:
        return b
    meio = len(b) // 2
    esp = [i for i, c in enumerate(b) if c == " "]
    if not esp:
        return b
    i = min(esp, key=lambda k: abs(k - meio))
    return b[:i] + "\n" + b[i + 1:]


def ts_srt(s):
    ms = int(round(max(0.0, s) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return "%02d:%02d:%02d,%03d" % (h, m, s, ms)


def monta_srt(visitas, passos):
    """visitas: [(idx, ini, fim)] em segundos desde o início da narração."""
    linhas, n = [], 1
    for idx, ini, fim in visitas:
        if fim is None or fim - ini < 0.3:
            continue
        bl = blocos_legenda(passos[idx]["texto"])
        pesos = np.array([len(b) + 8 for b in bl], float)
        cortes = ini + (fim - ini) * np.concatenate([[0], np.cumsum(pesos)]) / pesos.sum()
        for k, b in enumerate(bl):
            a, z = cortes[k], cortes[k + 1] - 0.04
            linhas.append("%d\n%s --> %s\n%s\n" % (n, ts_srt(a), ts_srt(z),
                                                    duas_linhas(b)))
            n += 1
    return "\n".join(linhas)


# ---------------------------------------------------------------------------
# geometria da câmera
# ---------------------------------------------------------------------------
TAN30 = math.tan(math.radians(30))


def _base_cam(yaw, pitch):
    y, p = math.radians(yaw), math.radians(pitch)
    f = np.array([math.cos(y) * math.cos(p), math.sin(p), math.sin(y) * math.cos(p)])
    s = np.cross(f, [0.0, 1.0, 0.0])
    s /= np.linalg.norm(s) + 1e-9
    u = np.cross(s, f)
    return f, s, u


def projeta_ndc(pos, yaw, pitch, p, aspecto):
    """Ponto do mundo -> coordenadas normalizadas (-1..1), como Camera.raio."""
    f, s, u = _base_cam(yaw, pitch)
    v = np.asarray(p, float) - np.asarray(pos, float)
    z = float(v @ f)
    if z <= 1e-4:
        return None
    return (float(v @ s) / (z * TAN30 * aspecto), float(v @ u) / (z * TAN30))


def pose_olhando(pos, alvo, ndc, aspecto):
    """yaw e pitch para o ponto `alvo` aparecer na posição `ndc` da tela."""
    d = np.asarray(alvo, float) - np.asarray(pos, float)
    yaw = math.degrees(math.atan2(d[2], d[0]))
    pitch = math.degrees(math.asin(d[1] / (np.linalg.norm(d) + 1e-9)))
    for _ in range(8):
        q = projeta_ndc(pos, yaw, pitch, alvo, aspecto)
        if q is None:
            break
        yaw += (math.degrees(math.atan(q[0] * TAN30 * aspecto))
                - math.degrees(math.atan(ndc[0] * TAN30 * aspecto)))
        pitch += (math.degrees(math.atan(q[1] * TAN30))
                  - math.degrees(math.atan(ndc[1] * TAN30)))
        pitch = float(np.clip(pitch, -89, 89))
    return yaw, pitch


# ---------------------------------------------------------------------------
# HUD com a faixa do teleprompter
# ---------------------------------------------------------------------------
class HudNarrado(Hud):
    """O HUD normal, mais a faixa do teleprompter embaixo.

    Com a faixa visível, o HUD normal é desenhado numa imagem mais baixa e
    colado no alto: os painéis de baixo (osciloscópio) sobem e ficam acima
    da faixa, e os de cima continuam no mesmo lugar (os retângulos de clique
    não mudam).
    """
    LINHAS = 3

    def __init__(self, larg, alt, escala, narr):
        super().__init__(larg, alt, escala)
        self.narr = narr
        self._fontes = {}

    def fonte(self, tam):
        tam = max(8, int(round(tam)))
        if tam not in self._fontes:
            self._fontes[tam] = _fonte(tam)
        return self._fontes[tam]

    def desenha(self, est):
        n = self.narr
        est = dict(est)
        # sem as faixas de "cursor solto": na narração o mouse não mexe em nada
        est["mira_mouse"] = False
        est["modo_mouse"] = False
        est["mira"] = n.alvo_tela(self.e)
        est["eletrodo_px"] = n.eletrodo_tela(self.e)
        info = n.info_tela()
        if info is None:
            return super().desenha(est)
        alt_total = self.alt
        hb = self._altura_faixa(alt_total)
        self.alt = alt_total - hb
        try:
            topo = super().desenha(est)
        finally:
            self.alt = alt_total
        img = Image.new("RGBA", (self.larg, alt_total), (0, 0, 0, 0))
        img.paste(Image.fromarray(topo), (0, 0))
        self._faixa_narr(ImageDraw.Draw(img), info, alt_total - hb, alt_total)
        return np.asarray(img)

    def desenha_carga(self, info_carga):
        """Tela de carregamento: o teleprompter continua embaixo."""
        arr = super().desenha_carga(info_carga)
        info = self.narr.info_tela()
        if info is None:
            return arr
        img = Image.fromarray(arr)
        hb = self._altura_faixa(self.alt)
        self._faixa_narr(ImageDraw.Draw(img), info, self.alt - hb, self.alt)
        return np.asarray(img)

    # ------------------------------------------------------------------
    def _tamanhos(self, alt_total):
        fs = max(10, int(0.047 * alt_total))        # texto lido
        fp = max(8, int(0.022 * alt_total))         # indicadores
        return fs, fp

    def _altura_faixa(self, alt_total):
        fs, fp = self._tamanhos(alt_total)
        return int(fp * 2.0) + self.LINHAS * int(fs * 1.3) + int(fs * 0.45)

    def _quebra(self, d, palavras, fonte, largura):
        esp = d.textlength(" ", font=fonte)
        linhas, atual, w = [], [], 0.0
        for k, p in enumerate(palavras):
            wp = d.textlength(p, font=fonte)
            if atual and w + esp + wp > largura:
                linhas.append(atual)
                atual, w = [], 0.0
            atual.append((k, p, wp))
            w += (esp if len(atual) > 1 else 0.0) + wp
        if atual:
            linhas.append(atual)
        return linhas, esp

    def _faixa_narr(self, d, info, y0, y1):
        L = self.larg
        fs, fp = self._tamanhos(y1)
        m = int(0.03 * L)
        d.rectangle([0, y0, L, y1], fill=(6, 8, 10, 212))
        # barra fina de progresso do passo, na borda de cima da faixa
        hbar = max(2, int(fp * 0.22))
        d.rectangle([0, y0, L, y0 + hbar], fill=(40, 52, 60, 255))
        if info["frac"] > 0:
            d.rectangle([0, y0, L * min(1.0, info["frac"]), y0 + hbar], fill=AMBAR)
        # cabeçalho: passo, cronômetro, pausa; à direita as teclas
        fpt = self.fonte(fp)
        yc = y0 + hbar + int(fp * 0.35)
        cab = info["cabecalho"]
        d.text((m, yc), cab, font=fpt, fill=FRACO)
        if info.get("pausado"):
            x = m + d.textlength(cab + "    ", font=fpt)
            d.text((x, yc), "PAUSADO", font=fpt, fill=AMBAR)
        dica = "→ próximo    ← volta    espaço pausa    T oculta"
        d.text((L - m - d.textlength(dica, font=fpt), yc), dica, font=fpt,
               fill=(110, 124, 134, 255))
        # o texto, quebrado em linhas; as palavras já lidas ficam mais fracas
        palavras = info["palavras"]
        tam = fs
        while True:
            fonte = self.fonte(tam)
            linhas, esp = self._quebra(d, palavras, fonte, L - 2 * m)
            if len(linhas) <= self.LINHAS or tam <= 10:
                break
            tam = int(tam * 0.92)
        lh = int(tam * 1.3)
        y = y0 + int(fp * 2.0)
        lidas = info["lidas"]
        for linha in linhas[:self.LINHAS + 1]:
            x = m
            for k, p, wp in linha:
                d.text((x, y), p, font=fonte,
                       fill=(128, 140, 150, 255) if k < lidas else (255, 255, 255, 255))
                x += wp + esp
            y += lh

    # ------------------------------------------------------------------
    def _ferramentas(self, d, est):
        """Na narração o inventário inteiro vira uma etiqueta pequena."""
        i = est["ferramenta_idx"]
        if i == 0:
            return
        nome, intens = est["ferramentas"][i]
        texto = "FERRAMENTA   " + nome + (("   " + intens) if intens else "")
        w = int(d.textlength(texto, font=self.fb)) + self.px(26)
        h = self.px(34)
        x, y = self.px(16), self.alt - h - self.px(16)
        self._painel(d, x, y, w, h)
        d.text((x + self.px(13), y + self.px(7)), texto, font=self.fb, fill=AMBAR)

    def _mira(self, d, est):
        """Sem cruz no centro: só o círculo na folha alvo e a marca do eletrodo."""
        if est.get("aviso"):
            self._faixa(d, est["aviso"], self.px(16), VERDE)
        lw = max(1, self.px(2))
        el = est.get("eletrodo_px")
        if el is not None:
            ex, ey = el
            # rótulo com uma linha até o eletrodo 3D (sem círculo por cima dele)
            ox, oy = self.px(46), -self.px(34)
            d.line([ex, ey, ex - ox, ey + oy], fill=CIANO, width=lw)
            tw = d.textlength("eletrodo", font=self.fp)
            d.text((ex - ox - tw - self.px(4), ey + oy - self.px(9)), "eletrodo",
                   font=self.fp, fill=CIANO)
        pos = est.get("mira")
        if pos is None:
            return
        cx, cy = int(pos[0]), int(pos[1])
        r1 = self.px(16)
        d.ellipse([cx - r1 - lw, cy - r1 - lw, cx + r1 + lw, cy + r1 + lw],
                  outline=(0, 0, 0, 230), width=lw)
        d.ellipse([cx - r1, cy - r1, cx + r1, cy + r1], outline=AMBAR,
                  width=max(2, self.px(3)))
        if est.get("alvo_txt"):
            cy = min(cy, self.alt - self.px(60))
            tw = d.textlength(est["alvo_txt"], font=self.f)
            d.rectangle([cx - tw / 2 - self.px(8), cy + self.px(20),
                         cx + tw / 2 + self.px(8), cy + self.px(44)],
                        fill=(12, 16, 20, 205), outline=BORDA)
            d.text((cx - tw / 2, cy + self.px(24)), est["alvo_txt"],
                   font=self.f, fill=TXT)


# ---------------------------------------------------------------------------
# o App com as teclas e o mouse da narração
# ---------------------------------------------------------------------------
_raio_original = pl.raio_segmento


def _raio_narrado(origem, direcao, arv, *a, **k):
    """Na narração, o segmento apontado é a folha alvo do roteiro.

    O laço do App procura o segmento apontado com planta.raio_segmento; aqui
    ele devolve a folha do roteiro, para o destaque na tela ser exatamente o
    segmento que recebe o estímulo (o raio pela folha às vezes pega outra
    folha na frente). Só vale dentro deste processo.
    """
    n = AppNarrado.ativa
    if n is not None and arv is getattr(n.app, "arv", None):
        if n.alvo is not None and n.alvo < len(arv.segmentos):
            return n.alvo, arv.centros()[n.alvo]
        return None, None
    return _raio_original(origem, direcao, arv, *a, **k)


pl.raio_segmento = _raio_narrado


class AppNarrado(App):
    """O App de sempre, com três diferenças: as setas, o espaço e o T vão
    para a narração; o mouse não gira a câmera (a câmera é do roteiro); e a
    mira vem da folha alvo do roteiro, não do centro da tela."""

    narr = None
    ativa = None          # a Narracao em andamento (para _raio_narrado)

    @property
    def modo_mouse(self):
        # True faz o laço apontar pelo (_mx, _my), que a narração põe em
        # cima da folha alvo a cada quadro
        return True

    def _aplica_cursor(self):
        if not self.visivel:
            return
        # cursor escondido sobre a janela (vídeo limpo), mas livre: dá para
        # sair da janela e clicar no painel ou no gravador
        glfw.set_input_mode(self.win, glfw.CURSOR, glfw.CURSOR_HIDDEN)
        self._primeiro_mouse = True

    def _mouse(self, win, x, y):
        self._mouse_real = (x, y)

    def _tecla(self, win, key, sc, acao, mods):
        n = self.narr
        if n is not None and key in (glfw.KEY_RIGHT, glfw.KEY_LEFT,
                                     glfw.KEY_SPACE, glfw.KEY_T):
            if acao == glfw.PRESS:
                n.comando({glfw.KEY_RIGHT: "prox", glfw.KEY_LEFT: "volta",
                           glfw.KEY_SPACE: "pausa", glfw.KEY_T: "tele"}[key])
            return
        super()._tecla(win, key, sc, acao, mods)

    def _resize(self, win, w, h):
        super()._resize(win, w, h)
        if self.narr is not None:
            self.hud = HudNarrado(self.hud.larg, self.hud.alt, self.hud_escala,
                                  self.narr)


# ---------------------------------------------------------------------------
# painel no navegador (segunda janela com o texto)
# ---------------------------------------------------------------------------
PAINEL_HTML = """<!doctype html>
<html lang="pt-br"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Teleprompter</title>
<style>
 :root { color-scheme: dark; }
 body { margin:0; background:#0b0e11; color:#fff; font-family: "Segoe UI", Arial, sans-serif; }
 #barra { height:6px; background:#28343c; }
 #prog { height:6px; width:0; background:#ffbe46; }
 #cab { display:flex; justify-content:space-between; padding:14px 28px; color:#8c9eaa;
        font-size: clamp(16px, 1.6vw, 26px); }
 #pausa { color:#ffbe46; margin-left:24px; }
 #texto { padding: 8px 28px 28px; font-size: clamp(26px, 4.6vw, 72px); line-height:1.35; }
 #texto span.lida { color:#7f8c96; }
 #prox { padding: 0 28px 28px; color:#6e7c86; font-size: clamp(14px, 1.5vw, 24px); }
 #teclas { position:fixed; bottom:10px; right:20px; color:#56636c; font-size:14px; }
</style></head><body>
<div id="barra"><div id="prog"></div></div>
<div id="cab"><span><span id="passo"></span><span id="pausa"></span></span><span id="crono"></span></div>
<div id="texto"></div>
<div id="prox"></div>
<div id="teclas">&rarr; próximo &nbsp; &larr; volta &nbsp; espaço pausa &nbsp; T teleprompter no simulador</div>
<script>
let chave = null, spans = [];
function cmd(c) { fetch('/cmd?c=' + c, {method:'POST'}).catch(()=>{}); }
document.addEventListener('keydown', e => {
  if (e.key === 'ArrowRight') { cmd('prox'); e.preventDefault(); }
  else if (e.key === 'ArrowLeft') { cmd('volta'); e.preventDefault(); }
  else if (e.key === ' ') { cmd('pausa'); e.preventDefault(); }
  else if (e.key === 't' || e.key === 'T') { cmd('tele'); }
});
async function atualiza() {
  try {
    const r = await fetch('/estado', {cache:'no-store'});
    const s = await r.json();
    document.getElementById('passo').textContent = s.cabecalho;
    document.getElementById('pausa').textContent = s.pausado ? 'PAUSADO' : '';
    document.getElementById('crono').textContent = s.crono;
    document.getElementById('prog').style.width = (100 * s.frac) + '%';
    document.getElementById('prox').textContent = s.proximo ? ('a seguir: ' + s.proximo) : '';
    if (s.chave !== chave) {
      chave = s.chave;
      const t = document.getElementById('texto');
      t.innerHTML = '';
      spans = s.palavras.map(p => { const e = document.createElement('span');
        e.textContent = p + ' '; t.appendChild(e); return e; });
    }
    spans.forEach((e, k) => e.className = k < s.lidas ? 'lida' : '');
  } catch (e) {}
  setTimeout(atualiza, 200);
}
atualiza();
</script></body></html>
"""


class Painel:
    """Servidor local mínimo: a página mostra o texto e manda as teclas de volta."""

    def __init__(self, narr, abrir=True):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        painel = self
        self.narr = narr
        self.estado = {}

        class H(BaseHTTPRequestHandler):
            def _manda(self, corpo, tipo):
                dados = corpo.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", tipo + "; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)

            def do_GET(self):
                if self.path.startswith("/estado"):
                    self._manda(json.dumps(painel.estado, ensure_ascii=False),
                                "application/json")
                elif self.path.startswith("/cmd"):
                    self.do_POST()
                else:
                    self._manda(PAINEL_HTML, "text/html")

            def do_POST(self):
                m = re.search(r"[?&]c=(\w+)", self.path)
                if m and m.group(1) in ("prox", "volta", "pausa", "tele"):
                    narr.fila_cmd.put(m.group(1))
                self._manda("ok", "text/plain")

            def log_message(self, *a):
                pass

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d/" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True,
                         name="painel").start()
        print("Painel do teleprompter:", self.url)
        if abrir:
            import webbrowser
            webbrowser.open(self.url)


# ---------------------------------------------------------------------------
# a narração
# ---------------------------------------------------------------------------
class Narracao:
    def __init__(self, app, passos, saida_dir, tele_visivel=True, rapido=1.0,
                 roteiro_nome=""):
        self.app = app
        self.passos = passos
        self.N = len(passos)
        self.saida_dir = saida_dir
        self.tele_visivel = tele_visivel
        self.rapido = rapido
        self.roteiro_nome = roteiro_nome
        self.estado = "pronto"          # pronto -> rodando -> fim
        self.i = -1
        self.pausado = False
        self.relogio = 0.0              # segundos de narração, sem as pausas
        self.t_passo = 0.0              # relógio no início do passo atual
        self.parede0 = None             # perf_counter do início (para a .srt)
        self.visitas = []               # [idx, ini, fim] em segundos de parede
        self.fila = []                  # ações pendentes
        self.fila_cmd = queue.Queue()   # teclas vindas do painel
        self.alvo = None                # folha alvo do roteiro
        self.especie = None             # espécie carregada pelo roteiro
        self.fim_chama = None
        self.cam_anim = None
        self.painel = None
        self._ult = time.perf_counter()
        self._ult_painel = 0.0
        self._nome_arq = None
        self._px_alvo = None
        self._px_eletrodo = None
        self._ja = False

    # --- duração e leitura --------------------------------------------
    def dur(self, i):
        return self.passos[i]["duracao"] * self.rapido

    def decorrido(self):
        return self.relogio - self.t_passo

    def agora_parede(self):
        return time.perf_counter() - self.parede0 if self.parede0 else 0.0

    # --- comandos -----------------------------------------------------
    def comando(self, c):
        if c == "tele":
            self.tele_visivel = not self.tele_visivel
            self.app._ultimo_hud = 0.0
            return
        if self.estado == "pronto":
            if c in ("prox", "pausa"):
                self.inicia()
            return
        if c == "prox":
            self.vai_para(self.i + 1)
        elif c == "volta":
            self.vai_para(max(0, self.i - 1) if self.estado != "fim" else self.N - 1)
        elif c == "pausa" and self.estado == "rodando":
            self.pausado = not self.pausado
            self.app.pausado = self.pausado
            if self.pausado and self.visitas:
                print("  (pausado)")
        self.app._ultimo_hud = 0.0

    def inicia(self):
        self.parede0 = time.perf_counter()
        self.relogio = 0.0
        self.estado = "rodando"
        self._nome_arq = os.path.join(
            self.saida_dir, "narracao_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
        print("\n=== narração iniciada: %s ===" % datetime.datetime.now().strftime("%H:%M:%S"))
        self.vai_para(0)

    def vai_para(self, j):
        t = self.agora_parede()
        if self.visitas and self.visitas[-1][2] is None:
            self.visitas[-1][2] = t
        # o que ficou pendente do passo anterior roda já, na ordem
        for item in self.fila:
            item["ja"] = True
        if j >= self.N:
            self.estado = "fim"
            self.pausado = False
            self.app.pausado = False
            self.grava()
            print("\n=== fim do roteiro (%s) ===" % mmss(t))
            print("legenda:", self._nome_arq + ".srt")
            return
        self.estado = "rodando"
        self.i = j
        self.t_passo = self.relogio
        self.visitas.append([j, t, None])
        p = self.passos[j]
        for a in p["acoes"]:
            item = {"a": a, "t": None, "ja": False}
            if "aos" in a:
                item["t"] = self.t_passo + float(a["aos"]) * self.rapido
            elif "na_palavra" in a:
                alvo = _limpa(a["na_palavra"])
                k = next((k for k, w in enumerate(p["palavras"]) if _limpa(w) == alvo), 0)
                item["t"] = self.t_passo + k / max(len(p["palavras"]), 1) * self.dur(j)
            self.fila.append(item)
        print("\n[passo %d/%d  %s  ~%.0f s]" % (j + 1, self.N, mmss(t), self.dur(j)))
        print(textwrap.fill(p["texto"], 100))
        self.grava()
        self.app._ultimo_hud = 0.0

    # --- a cada quadro (gancho do App.roda) ---------------------------
    def quadro(self, app):
        agora = time.perf_counter()
        dt = min(agora - self._ult, 0.25)
        self._ult = agora
        while not self.fila_cmd.empty():
            self.comando(self.fila_cmd.get_nowait())
        if self.estado == "rodando" and not self.pausado:
            self.relogio += dt
        self._roda_fila()
        if self.fim_chama is not None and self.relogio >= self.fim_chama:
            app.queimando = None
            self.fim_chama = None
        self._anima_camera(dt)
        if (self.estado == "rodando" and not self.pausado
                and self.decorrido() >= self.dur(self.i)):
            self.vai_para(self.i + 1)
        self._atualiza_mira()
        if self.painel is not None and agora - self._ult_painel > 0.1:
            self._ult_painel = agora
            self.painel.estado = self.estado_painel()

    def _roda_fila(self):
        while self.fila:
            item = self.fila[0]
            if self.app.carga is not None:
                return                       # espera a planta nova terminar
            a = item["a"]
            if not item["ja"]:
                if item["t"] is None and "espera" in a:
                    item["t"] = self.relogio + float(a["espera"]) * self.rapido
                if item["t"] is not None and self.relogio < item["t"]:
                    return
            self.fila.pop(0)
            self._ja = item["ja"]
            try:
                self.executa(a)
            except Exception:
                print("ação com erro:", a)
                traceback.print_exc()

    # --- ações --------------------------------------------------------
    def executa(self, a):
        app = self.app
        if "camera" in a:
            self.camera(a["camera"])
        elif "menu" in a:
            app.menu = bool(a["menu"])
            app._arrastando = None
        elif "especie" in a:
            idx = acha_especie(a["especie"])
            if idx == self.especie and not a.get("nova"):
                return
            if a.get("pelo_menu"):
                # mostra o menu do Esc com a espécie marcada, e só então carrega
                sub = [{"menu": True}, {"_marca_especie": idx, "espera": 1.2},
                       {"menu": False, "espera": 1.0},
                       {"_carrega_especie": idx}]
                self.fila[0:0] = [{"a": s, "t": None, "ja": self._ja} for s in sub]
                return
            self._carrega(idx)
        elif "_marca_especie" in a:
            app.especie_idx = int(a["_marca_especie"])
        elif "_carrega_especie" in a:
            self._carrega(int(a["_carrega_especie"]))
        elif "nova_planta" in a:
            self._carrega(self.especie if self.especie is not None else 0)
        elif "alvo" in a:
            self.escolhe_alvo(**(a["alvo"] or {}))
        elif "ferramenta" in a:
            app.ferramenta_idx = acha_ferramenta(a["ferramenta"])
        elif "toque" in a:
            o = a["toque"] or {}
            if self.alvo is None:
                self.escolhe_alvo()
            app.ferramenta_idx = 1                      # mão
            app.intensidade[1] = float(o.get("forca", 1.0))
            app.alvo = self.alvo
            app._usa_evento()
        elif "chama" in a:
            o = a["chama"] or {}
            if self.alvo is None:
                self.escolhe_alvo()
            app.ferramenta_idx = 4                      # isqueiro
            app.intensidade[4] = float(o.get("intensidade", 1.0))
            app.queimando = self.alvo
            app._chegada(self.alvo, "chama no segmento %d" % self.alvo)
            self.fim_chama = self.relogio + float(o.get("segundos", 2.0)) * self.rapido
        elif "contato" in a:
            o = a["contato"] or {}
            app.ferramenta_idx = 1
            app.contato_ate = time.perf_counter() + float(o.get("segundos", 10.0)) * self.rapido
        elif "gaiola" in a:
            app.gaiola = bool(a["gaiola"])
        elif "tempo" in a:
            escalas = [e for e, _ in ESCALAS]
            app.muda_escala_tempo(escalas.index(int(a["tempo"])))
        elif "osciloscopio" in a:
            o = a["osciloscopio"] or {}
            if "t_div" in o:
                app.t_div_idx = int(np.argmin([abs(t - float(o["t_div"])) for t in T_DIVS]))
            if "v_div" in o:
                if o["v_div"] == "auto":
                    app.auto_escala = True
                else:
                    app.auto_escala = False
                    app.v_div = float(o["v_div"])
        elif "aviso" in a:
            app._diz(str(a["aviso"]), segundos=float(a.get("segundos", 3.0)))
        elif "espera" in a:
            pass
        else:
            print("ação desconhecida no roteiro:", a)

    def _carrega(self, idx):
        self.alvo = None
        self.especie = idx
        self.fim_chama = None
        self.app._aplica_menu("especie:%d" % idx)

    def escolhe_alvo(self, altura=0.6, chegada_s=40.0):
        """Escolhe uma folha e prende o eletrodo no ramo dela.

        O sinal anda a milímetros por segundo; com o eletrodo na base do caule
        ele levaria minutos. Por isso o eletrodo sobe pelo ramo da folha até
        o caminho dar `chegada_s` segundos simulados.
        """
        app = self.app
        arv, fis = app.arv, app.fisio
        c = arv.centros()
        fora = app.ausentes()
        folhas = [int(f) for f in np.where(arv.eh_folha())[0] if f not in fora]
        if not folhas:
            return
        y0, y1 = c[:, 1].min(), c[:, 1].max()
        hf = (c[folhas, 1] - y0) / max(y1 - y0, 1e-6)
        ordem = [folhas[k] for k in np.argsort(np.abs(hf - altura))[:14]]
        melhor = None
        for f in ordem:
            no, el, t = arv.segmentos[f].pai, None, 0.0
            while no >= 0:
                if not arv.segmentos[no].folha:
                    el, t = no, fis.tempo_ate(f, no)
                    if t >= chegada_s:
                        break
                no = arv.segmentos[no].pai
            if el is None or not np.isfinite(t):
                continue
            nota = abs(t - chegada_s)
            if melhor is None or nota < melhor[0]:
                melhor = (nota, f, el, t)
        if melhor is None:
            return
        _, f, el, t = melhor
        self.alvo = f
        app.eletrodo = el
        # cadeia nova: o eletrodo mudou de lugar
        app.cadeia = aq.Cadeia(dt=app.dt_passo, captura=app.metodo)
        app.buf_bruto[:] = 0.0
        app.buf_adc[:] = 0.0
        print("  alvo: folha %d, eletrodo no segmento %d, %.0f s simulados de caminho"
              % (f, el, t))

    # --- câmera -------------------------------------------------------
    def camera(self, modo):
        app = self.app
        asp = app.larg / app.alt
        c = app.arv.centros()
        if modo == "alvo" and self.alvo is not None:
            p = c[self.alvo]
            eixo = c[int(np.argmin(c[:, 1]))]
            h = np.array([p[0] - eixo[0], 0.0, p[2] - eixo[2]])
            if np.linalg.norm(h) < 0.02:
                h = np.array([0.6, 0.0, 0.8])
            h /= np.linalg.norm(h)
            # um pouco para o lado da placa, que fica em +x
            h = h + np.array([0.35, 0.0, 0.35])
            h /= np.linalg.norm(h)
            pos = p + h * 0.60 + np.array([0.0, 0.17, 0.0])
            # a folha um pouco à esquerda e acima do centro: o osciloscópio
            # ocupa o canto de baixo à direita
            ndc, olhar = (-0.18, 0.22), p
        else:
            alt = float(getattr(app, "altura_planta", 0.4))
            olhar = np.array([0.11, 0.06 + 0.5 * alt, 0.0])
            d = np.array([0.55, 0.30, 0.78])
            d /= np.linalg.norm(d)
            pos = olhar + d * max(0.75, 1.55 * (alt + 0.15))
            ndc = (-0.12, 0.16)
        yaw, pitch = pose_olhando(pos, olhar, ndc, asp)
        cam = app.cam
        # ajusta o yaw para o caminho mais curto
        while yaw - cam.yaw > 180:
            yaw -= 360
        while yaw - cam.yaw < -180:
            yaw += 360
        self.cam_anim = {"de": (cam.pos.copy(), cam.yaw, cam.pitch),
                         "para": (np.asarray(pos, float), yaw, pitch),
                         "t": 0.0, "dur": 1.4 * min(self.rapido, 1.0) + 1e-3}

    def _anima_camera(self, dt):
        a = self.cam_anim
        if a is None:
            return
        a["t"] += dt
        u = min(1.0, a["t"] / a["dur"])
        s = u * u * (3 - 2 * u)
        (p0, y0, q0), (p1, y1, q1) = a["de"], a["para"]
        cam = self.app.cam
        cam.pos = p0 + (p1 - p0) * s
        cam.yaw = y0 + (y1 - y0) * s
        cam.pitch = q0 + (q1 - q0) * s
        if u >= 1.0:
            self.cam_anim = None

    # --- mira e marcas na tela ----------------------------------------
    def _tela(self, p):
        app = self.app
        q = projeta_ndc(app.cam.pos, app.cam.yaw, app.cam.pitch, p, app.larg / app.alt)
        if q is None or abs(q[0]) > 1.05 or abs(q[1]) > 1.05:
            return None
        return ((q[0] + 1) / 2 * app.larg, (1 - q[1]) / 2 * app.alt)

    def _atualiza_mira(self):
        app = self.app
        if app.carga is not None or not hasattr(app, "arv"):
            self._px_alvo = self._px_eletrodo = None
            return
        c = app.arv.centros()
        self._px_alvo = (self._tela(c[self.alvo])
                         if self.alvo is not None and self.alvo < len(c) else None)
        # o eletrodo agora existe em 3D (eletrodos.py): o rótulo aponta para o
        # grampo vermelho (+), no mesmo ponto onde o app desenha o eletrodo
        self._px_eletrodo = (self._tela(eletrodos.pontos(app.arv, app.eletrodo)["+"][0])
                             if app.eletrodo < len(c) else None)
        # o laço do App aponta por (_mx, _my): em cima da folha alvo, ou fora
        app._mx, app._my = self._px_alvo if self._px_alvo else (-1e5, -1e5)

    def alvo_tela(self, e):
        p = self._px_alvo
        return (p[0] * e, p[1] * e) if p else None

    def eletrodo_tela(self, e):
        p = self._px_eletrodo
        return (p[0] * e, p[1] * e) if p else None

    # --- o que mostrar ------------------------------------------------
    def _conteudo(self):
        if self.estado == "pronto":
            return {"palavras": ("Pronto. Comece a gravar e aperte → (ou espaço) "
                                 "para iniciar.").split(),
                    "lidas": 0, "frac": 0.0,
                    "cabecalho": "%d passos   ~%s de fala" % (
                        self.N, mmss(sum(self.dur(i) for i in range(self.N)))),
                    "crono": "0:00", "proximo": ""}
        if self.estado == "fim":
            nome = os.path.basename(self._nome_arq or "") + ".srt"
            return {"palavras": ("Fim do roteiro. Legenda gravada em "
                                 "narracao_saida\\%s. ← volta, Shift+Esc fecha."
                                 % nome).split(),
                    "lidas": 0, "frac": 1.0,
                    "cabecalho": "fim   %s" % mmss(self.visitas[-1][2] if self.visitas else 0),
                    "crono": mmss(self.visitas[-1][2] if self.visitas else 0),
                    "proximo": ""}
        p = self.passos[self.i]
        frac = min(1.0, self.decorrido() / max(self.dur(self.i), 1e-6))
        prox = ""
        if self.i + 1 < self.N:
            prox = " ".join(self.passos[self.i + 1]["palavras"][:10]) + " …"
        return {"palavras": p["palavras"],
                "lidas": int(frac * len(p["palavras"]) + 0.5),
                "frac": frac,
                "cabecalho": "passo %d/%d    %s" % (self.i + 1, self.N,
                                                   mmss(self.agora_parede())),
                "crono": mmss(self.agora_parede()), "proximo": prox}

    def info_tela(self):
        if not self.tele_visivel:
            return None
        info = self._conteudo()
        info["pausado"] = self.pausado
        return info

    def estado_painel(self):
        s = self._conteudo()
        s["pausado"] = self.pausado
        s["chave"] = "%s:%d:%d" % (self.estado, self.i, len(self.visitas))
        return s

    # --- arquivos -----------------------------------------------------
    def grava(self):
        if self._nome_arq is None:
            return
        os.makedirs(self.saida_dir, exist_ok=True)
        t = self.agora_parede()
        vis = [(i, a, (z if z is not None else t)) for i, a, z in self.visitas]
        with open(self._nome_arq + ".srt", "w", encoding="utf-8") as f:
            f.write(monta_srt(vis, self.passos))
        linhas = ["Roteiro da narração do gêmeo digital",
                  "roteiro: %s" % self.roteiro_nome,
                  "gravado em %s" % datetime.datetime.now().strftime("%d/%m/%Y %H:%M"), ""]
        tot_p = sum(len(p["palavras"]) for p in self.passos)
        tot_s = sum(p["duracao"] for p in self.passos)
        linhas.append("%d passos, %d palavras, ~%s de fala estimada" % (self.N, tot_p, mmss(tot_s)))
        linhas.append("")
        for k, p in enumerate(self.passos):
            linhas.append("%d. (%d palavras, ~%.0f s)" % (k + 1, len(p["palavras"]), p["duracao"]))
            linhas.append(textwrap.fill(p["texto"], 90))
            linhas.append("")
        linhas.append("Tempos reais desta execução (desde o início da narração):")
        for i, a, z in vis:
            linhas.append("  passo %d: %s -> %s  (%.1f s)" % (i + 1, ts_srt(a), ts_srt(z), z - a))
        with open(self._nome_arq + ".txt", "w", encoding="utf-8") as f:
            f.write("\n".join(linhas) + "\n")

    def finaliza(self):
        if self.estado == "rodando":
            self.grava()
            print("\nlegenda:", self._nome_arq + ".srt")
            print("roteiro:", self._nome_arq + ".txt")


def acha_especie(v):
    if isinstance(v, int):
        return v
    v = str(v).lower()
    for i, e in enumerate(pl.ESPECIES):
        if v in e["nome"].lower():
            return i
    raise ValueError("espécie não encontrada: %s" % v)


def acha_ferramenta(v):
    if isinstance(v, int):
        return v
    v = str(v).lower()
    for i, f in enumerate(FERRAMENTAS):
        if v in f["nome"].lower():
            return i
    raise ValueError("ferramenta não encontrada: %s" % v)


def tamanho_padrao():
    """A maior janela 16:9 que cabe folgada no monitor principal."""
    try:
        if glfw.init():
            m = glfw.get_video_mode(glfw.get_primary_monitor())
            w, h = m.size.width, m.size.height
            for lw, lh in ((1920, 1080), (1600, 900), (1280, 720)):
                if lw <= 0.94 * w and lh <= 0.88 * h:
                    return lw, lh
    except Exception:
        pass
    return 1280, 720


# ---------------------------------------------------------------------------
def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Modo narração do gêmeo digital")
    ap.add_argument("--roteiro", default=os.path.join(AQUI, "narracao_roteiro.json"))
    ap.add_argument("--ocultar-texto", action="store_true",
                    help="esconde o teleprompter do simulador e abre o painel no navegador")
    ap.add_argument("--painel", action="store_true",
                    help="abre o painel do navegador mesmo com o teleprompter visível")
    ap.add_argument("--sem-painel", action="store_true")
    ap.add_argument("--qualidade", default="media", choices=["baixa", "media", "alta"])
    ap.add_argument("--largura", type=int, default=0)
    ap.add_argument("--altura", type=int, default=0)
    ap.add_argument("--saida", default=os.path.join(AQUI, "narracao_saida"))
    ap.add_argument("--rapido", type=float, default=1.0,
                    help="multiplica a duração dos passos (teste: 0.2)")
    ap.add_argument("--teste", type=float, default=0.0,
                    help="roda N segundos sem janela, começando sozinho")
    ap.add_argument("--segundos", type=float, default=0.0,
                    help="fecha sozinho depois de N segundos (teste rápido com janela)")
    ap.add_argument("--png", default="", help="no teste, grava um quadro em PNG")
    ap.add_argument("--png-passo", default="4",
                    help="passo do PNG; vários separados por vírgula")
    ap.add_argument("--png-frac", type=float, default=0.85,
                    help="em que fração do passo o PNG é tirado")
    a = ap.parse_args()

    passos, pps = carrega_roteiro(a.roteiro)
    tot_p = sum(len(p["palavras"]) for p in passos)
    tot_s = sum(p["duracao"] for p in passos)
    print("roteiro: %s — %d passos, %d palavras, ~%s de fala (%.1f palavras/s)"
          % (os.path.basename(a.roteiro), len(passos), tot_p, mmss(tot_s), pps))

    larg, alt = a.largura, a.altura
    if not (larg and alt):
        larg, alt = tamanho_padrao()
    teste = a.teste > 0
    app = AppNarrado(larg, alt, a.qualidade, visivel=not teste)
    narr = Narracao(app, passos, a.saida, tele_visivel=not a.ocultar_texto,
                    rapido=a.rapido, roteiro_nome=os.path.basename(a.roteiro))
    app.narr = narr
    AppNarrado.ativa = narr
    app.hud =HudNarrado(app.hud.larg, app.hud.alt, app.hud_escala, narr)
    app.ferramenta_idx = 0
    app._aplica_cursor()
    if not teste:
        glfw.set_window_title(app.win, "Gêmeo digital — narração")
    if (a.ocultar_texto or a.painel) and not a.sem_painel and not teste:
        narr.painel = Painel(narr)
    narr.camera("planta")
    print("\nTeclas: → próximo (no começo, inicia)  ← volta  espaço pausa  "
          "T mostra/oculta o texto  Shift+Esc sai")

    gancho = narr.quadro
    if teste:
        narr.inicia()
        # "4" grava a.png; "1,4,6" grava a.png com _p1, _p4, _p6 no nome
        lista = [int(x) for x in str(a.png_passo).split(",") if x.strip()] if a.png else []
        base, ext = os.path.splitext(a.png)
        faltam = {k: (a.png if len(lista) == 1 else "%s_p%d%s" % (base, k, ext))
                  for k in lista}

        def gancho(ap_):
            narr.quadro(ap_)
            k = narr.i + 1
            if (k in faltam and narr.estado == "rodando"
                    and narr.decorrido() >= a.png_frac * narr.dur(narr.i)
                    and ap_.carga is None):
                dados = ap_.ctx.screen.read(components=3, alignment=1)
                img = Image.frombytes("RGB", (ap_.larg, ap_.alt), dados).transpose(
                    Image.FLIP_TOP_BOTTOM)
                destino = faltam.pop(k)
                os.makedirs(os.path.dirname(os.path.abspath(destino)), exist_ok=True)
                img.save(destino)
                print("PNG:", destino)
    try:
        app.roda(a.teste if teste else a.segundos, roteiro=gancho)
    finally:
        narr.finaliza()


if __name__ == "__main__":
    main()
