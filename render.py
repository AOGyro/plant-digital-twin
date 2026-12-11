"""
Renderização OpenGL 3.3 do gêmeo digital.

OpenGL 3.3 core é o alvo porque roda tanto na GPU do desktop quanto na Intel
UHD e na GTX 1650 do notebook da apresentação. Nada aqui usa extensão de
fabricante, compute shader ou bindless.

O estado de cada segmento vem de uma textura 1D enviada a cada quadro, com
quatro canais:

    R  ativação elétrica (0 a 1)        — a despolarização acende o segmento
    G  carbonização (0 a 1)             — o isqueiro escurece o que queima
    B  descarga (0 a 1)                 — a faísca do taser
    A  estado da folha                  — 0 normal, 0..1 caindo, -1..0 rebrotando

É barato e evita reconstruir a malha a cada evento. O deslocamento da planta
(sacudida e vento) é feito no vertex shader: cada vértice carrega a base do
seu segmento, e o deslocamento cresce com a altura dessa base, que é o que dá
o aspecto de haste flexível.

A textura tem uma segunda linha, só de animação de folha (mimosa e
orvalhinha), que comanda os três giros de cada vértice:

    R  giro e1, com varredura pela posição (folíolos da mimosa fechando aos
       pares; tentáculos da orvalhinha se curvando em onda)
    G  giro e3 (queda do pecíolo da mimosa)
    B  giro e2 (pinas da mimosa se juntando; lâmina da orvalhinha enrolando)

Cada vértice da planta traz cor, material (brilho, expoente e posição do
folíolo na pina) e os pivôs/eixos dos três giros da folha da mimosa
(ver visual.py, onde o formato de 31 floats está descrito). Malhas no
formato antigo de 10 floats (vaso, placa) são completadas com zeros, que
quer dizer "cor padrão, sem giro".
"""
import numpy as np
import moderngl

VERT = """
#version 330
uniform mat4 mvp;
uniform mat4 modelo;
uniform sampler2D dados;
uniform int tipo_cena;          // 0 = planta, 1 = vaso/terra, 2 = placa, 3 = eletrodos/fios
uniform float tempo;            // segundos
uniform vec3 balanco;           // deslocamento do topo ao sacudir, em metros
uniform float vento;            // 0 a 1
uniform float altura;           // altura da planta, em metros
in vec3 in_pos;
in vec3 in_normal;
in float in_seg;
in vec3 in_base;                // base do segmento: pivô das animações
in vec3 in_cor;                 // cor da espécie (0 = verde padrão)
in vec3 in_mat;                 // brilho, expoente, posição na pina (0..1)
in vec3 in_p1;                  // folíolo: pivô da dobra
in vec3 in_e1;                  //          eixo * ângulo máximo
in vec3 in_p2;                  // pina: pivô (ponta do pecíolo)
in vec3 in_e2;                  //       eixo * ângulo máximo
in vec3 in_e3;                  // pecíolo: eixo * ângulo (pivô = in_base)
out vec3 v_normal;
out vec3 v_mundo;
out float v_estado;
out vec3 v_cor;
out vec2 v_mat;
flat out int v_seg;

// giro de v em torno do eixo unitário k (Rodrigues)
vec3 gira(vec3 v, vec3 k, float a) {
    float c = cos(a), s = sin(a);
    return v * c + cross(k, v) * s + k * dot(k, v) * (1.0 - c);
}

void main() {
    v_seg = int(in_seg);
    v_estado = 0.0;
    v_cor = in_cor;
    v_mat = in_mat.xy;
    vec3 p = in_pos;
    vec3 nrm = in_normal;
    if (tipo_cena == 0) {
        // movimento da folha (mimosa): o folíolo dobra sobre a ráquis, a
        // pina gira para junto das outras e o pecíolo cai no pulvino. Os
        // giros são aplicados do filho para o pai, todos na pose de
        // repouso, então os pivôs não precisam ser transformados.
        float l1 = length(in_e1), l2 = length(in_e2), l3 = length(in_e3);
        if (l1 + l2 + l3 > 1e-6) {
            vec4 mov = texelFetch(dados, ivec2(v_seg, 1), 0);
            // os pares fecham em sequência, da base para a ponta da pina
            float cv = clamp(mov.r * 1.6 - in_mat.z * 0.6, 0.0, 1.0);
            cv = cv * cv * (3.0 - 2.0 * cv);
            float qv = clamp(mov.g, 0.0, 1.0);
            qv = qv * qv * (3.0 - 2.0 * qv);
            if (l1 > 1e-6) {
                p = in_p1 + gira(p - in_p1, in_e1 / l1, l1 * cv);
                nrm = gira(nrm, in_e1 / l1, l1 * cv);
            }
            float c2 = clamp(mov.b, 0.0, 1.0);
            c2 = c2 * c2 * (3.0 - 2.0 * c2);
            if (l2 > 1e-6) {
                p = in_p2 + gira(p - in_p2, in_e2 / l2, l2 * c2);
                nrm = gira(nrm, in_e2 / l2, l2 * c2);
            }
            if (l3 > 1e-6) {
                p = in_base + gira(p - in_base, in_e3 / l3, l3 * qv);
                nrm = gira(nrm, in_e3 / l3, l3 * qv);
            }
        }
        float est = texelFetch(dados, ivec2(v_seg, 0), 0).a;
        v_estado = est;
        if (est < -0.999) {
            // folha arrancada e ainda não rebrotada: joga o triângulo fora
            // do volume de visão, que é mais barato que refazer a malha
            v_mundo = p;
            gl_Position = vec4(0.0, 0.0, -2.0, 1.0);
            return;
        }
        if (est < 0.0) {
            // rebrota: a folha cresce a partir da própria base
            p = in_base + (p - in_base) * (1.0 + est);
        } else if (est > 0.0) {
            // queda: 3 s de animação, com deriva lateral e parada na terra
            float t = est * 3.0;
            p += vec3(sin(t * 2.3) * 0.04 * t, -0.45 * t * t,
                      cos(t * 1.9) * 0.04 * t);
            p.y = max(p.y, -0.112);
        }
        // haste flexível: a parte alta se desloca mais que a base
        float w = clamp(in_base.y / max(altura, 0.01), 0.0, 1.0);
        w = w * w * 1.25;
        p += balanco * w;
        p.x += vento * 0.012 * w * sin(tempo * 2.1 + in_base.y * 5.0);
        p.z += vento * 0.008 * w * sin(tempo * 1.7 + in_base.y * 4.0 + 1.3);
    }
    v_normal = mat3(modelo) * nrm;
    v_mundo = (modelo * vec4(p, 1.0)).xyz;
    gl_Position = mvp * vec4(p, 1.0);
}
"""

FRAG = """
#version 330
uniform sampler2D dados;
uniform int selecionado;
uniform vec3 luz;
uniform vec3 camera;
uniform int tipo_cena;
uniform float tempo;
uniform int brasa_seg;          // segmento onde o isqueiro está encostado
uniform float brasa;            // 0 a 1
uniform float solo;             // terra molhada
uniform float vigor;            // turgor recuperado depois de regar
in vec3 v_normal;
in vec3 v_mundo;
in float v_estado;
in vec3 v_cor;
in vec2 v_mat;
flat in int v_seg;
out vec4 cor;

void main() {
    vec3 n = normalize(v_normal);
    vec3 vis = normalize(camera - v_mundo);
    // folha é lâmina fina: a face de trás é iluminada como a da frente
    if (tipo_cena == 0 && dot(n, vis) < 0.0) n = -n;
    float lam = max(dot(n, normalize(luz)), 0.0);
    vec3 base;
    float ativ = 0.0;
    float choque = 0.0;
    if (tipo_cena == 0) {
        vec4 d = texelFetch(dados, ivec2(v_seg, 0), 0);
        ativ = d.r;
        float queimado = d.g;
        choque = d.b;
        // folhas e ramos têm verdes diferentes; o id par/ímpar dá variação
        float f = fract(sin(float(v_seg) * 12.9898) * 43758.5453);
        if (v_cor.r + v_cor.g + v_cor.b > 0.0)
            base = v_cor * (0.88 + 0.24 * f);       // cor própria da espécie
        else
            base = mix(vec3(0.21, 0.42, 0.16), vec3(0.33, 0.55, 0.20), f);
        base = mix(base, vec3(0.30, 0.62, 0.22), clamp(vigor, 0.0, 1.0) * 0.5);
        if (v_seg == selecionado) base = mix(base, vec3(1.0, 0.95, 0.4), 0.55);
        // a despolarização acende o segmento: é o sinal viajando
        base = mix(base, vec3(1.0, 0.35, 0.12), clamp(ativ * 1.4, 0.0, 1.0));
        // carbonização: perde a cor e fica fosca
        base = mix(base, vec3(0.045, 0.040, 0.038), clamp(queimado, 0.0, 1.0));
        // folha caindo amarelece
        if (v_estado > 0.0)
            base = mix(base, vec3(0.45, 0.36, 0.14), clamp(v_estado * 1.6, 0.0, 0.85));
    } else if (tipo_cena == 3) {
        base = v_cor;                    // eletrodos e fios (eletrodos.py)
    } else if (tipo_cena == 1) {
        base = mix(vec3(0.34, 0.26, 0.22), vec3(0.13, 0.09, 0.07),
                   clamp(solo, 0.0, 1.0));
    } else {
        base = vec3(0.07, 0.30, 0.16);
    }
    vec3 c = base * (0.35 + 0.75 * lam);
    // brilho especular fraco, só para dar volume; a terra molhada reflete mais
    vec3 h = normalize(vis + normalize(luz));
    float esp = tipo_cena == 2 ? 1.0 : (tipo_cena == 1 ? 0.3 + solo * 1.8 : 0.3);
    float expo = 24.0;
    if (tipo_cena == 0 && v_mat.y > 0.0) {
        esp = v_mat.x;                   // folha lustrosa, fosca, gota...
        expo = v_mat.y;
    }
    c += vec3(0.25) * pow(max(dot(n, h), 0.0), expo) * esp;
    c += vec3(1.0, 0.3, 0.1) * ativ * 0.45;
    if (tipo_cena == 0) {
        // brasa do isqueiro: laranja piscando no ponto encostado
        if (brasa > 0.0 && v_seg == brasa_seg)
            c += vec3(1.0, 0.45, 0.05) * brasa * (0.45 + 0.25 * sin(tempo * 37.0));
        // descarga do taser: faísca azulada, pisca depressa
        c += vec3(0.45, 0.70, 1.0) * choque * (0.55 + 0.45 * sin(tempo * 73.0)) * 1.6;
    }
    cor = vec4(c, 1.0);
}
"""

HUD_VERT = """
#version 330
in vec2 in_pos;
out vec2 v_uv;
void main() {
    v_uv = in_pos * 0.5 + 0.5;
    v_uv.y = 1.0 - v_uv.y;
    gl_Position = vec4(in_pos, 0.0, 1.0);
}
"""

HUD_FRAG = """
#version 330
uniform sampler2D hud;
in vec2 v_uv;
out vec4 cor;
void main() {
    cor = texture(hud, v_uv);
}
"""


def perspectiva(fov, aspecto, perto, longe):
    f = 1.0 / np.tan(np.radians(fov) / 2)
    m = np.zeros((4, 4), dtype="f4")
    m[0, 0] = f / aspecto
    m[1, 1] = f
    m[2, 2] = (longe + perto) / (perto - longe)
    m[2, 3] = (2 * longe * perto) / (perto - longe)
    m[3, 2] = -1.0
    return m


def olhar(pos, alvo, cima=np.array([0, 1, 0], dtype="f4")):
    f = alvo - pos
    f = f / (np.linalg.norm(f) + 1e-9)
    s = np.cross(f, cima)
    s = s / (np.linalg.norm(s) + 1e-9)
    u = np.cross(s, f)
    m = np.eye(4, dtype="f4")
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = -m[:3, :3] @ pos
    return m


class Cena:
    # valores neutros das animações, usados quando o app não manda nada
    ANIM_PADRAO = {"tempo": 0.0, "balanco": (0.0, 0.0, 0.0), "vento": 0.0,
                   "altura": 1.0, "brasa_seg": -1, "brasa": 0.0, "solo": 0.0,
                   "vigor": 0.0,
                   # (n, 4) por segmento: fechamento e queda da folha (mimosa)
                   "movimento": None}

    def __init__(self, ctx, n_seg):
        self.ctx = ctx
        self.prog = ctx.program(vertex_shader=VERT, fragment_shader=FRAG)
        self.hud_prog = ctx.program(vertex_shader=HUD_VERT, fragment_shader=HUD_FRAG)
        self.n_seg = n_seg
        self.n_triangulos = 0
        # linha 0: estado por segmento; linha 1: movimento da folha
        self.tex = ctx.texture((max(n_seg, 1), 2), 4, dtype="f4")
        self.tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
        self.objetos = []
        quad = np.array([-1, -1, 1, -1, -1, 1, 1, 1], dtype="f4")
        self.hud_vbo = ctx.buffer(quad.tobytes())
        self.hud_vao = ctx.vertex_array(self.hud_prog, [(self.hud_vbo, "2f", "in_pos")])
        self.hud_tex = None

    # atributos do vértice, na ordem do VBO (ver visual.py)
    ATRIBUTOS = (("in_pos", 3), ("in_normal", 3), ("in_seg", 1), ("in_base", 3),
                 ("in_cor", 3), ("in_mat", 3), ("in_p1", 3), ("in_e1", 3),
                 ("in_p2", 3), ("in_e2", 3), ("in_e3", 3))
    NF = sum(n for _, n in ATRIBUTOS)

    def adiciona(self, vertices, indices, tipo):
        vertices = np.asarray(vertices, dtype="f4")
        if vertices.shape[1] < self.NF:
            # formato antigo (10 floats): completa com zeros = sem cor própria
            # e sem giro de folha
            v = np.zeros((len(vertices), self.NF), dtype="f4")
            v[:, :vertices.shape[1]] = vertices
            vertices = v
        vbo = self.ctx.buffer(np.ascontiguousarray(vertices).tobytes())
        ibo = self.ctx.buffer(np.asarray(indices, dtype="i4").tobytes())
        # atributo que o compilador GLSL removeu vira enchimento ("12x"):
        # sem isso o moderngl recusa o formato
        fmt, nomes = [], []
        for nome, n in self.ATRIBUTOS:
            if self.prog.get(nome, None) is not None:
                fmt.append("%df" % n)
                nomes.append(nome)
            else:
                fmt.append("%dx" % (4 * n))
        vao = self.ctx.vertex_array(self.prog, [(vbo, " ".join(fmt), *nomes)], ibo)
        if tipo == 0:
            self.n_triangulos += len(indices) // 3
        self.objetos.append((vao, tipo))
        self._buffers = getattr(self, "_buffers", []) + [vbo, ibo]
        return vao

    def define_eletrodos(self, vertices, indices):
        """Troca a malha dos eletrodos e fios (tipo 3), que muda de lugar.
        Chamada só quando o eletrodo ou o método de captura mudam."""
        for b in getattr(self, "_eletr", ()):
            b.release()
        self._eletr = ()
        if len(indices) == 0:
            return
        v = np.ascontiguousarray(vertices, dtype="f4")
        vbo = self.ctx.buffer(v.tobytes())
        ibo = self.ctx.buffer(np.asarray(indices, dtype="i4").tobytes())
        fmt, nomes = [], []
        for nome, n in self.ATRIBUTOS:
            if self.prog.get(nome, None) is not None:
                fmt.append("%df" % n)
                nomes.append(nome)
            else:
                fmt.append("%dx" % (4 * n))
        vao = self.ctx.vertex_array(self.prog, [(vbo, " ".join(fmt), *nomes)], ibo)
        self._eletr = (vao, vbo, ibo)

    def libera(self):
        """Devolve à placa de vídeo o que esta cena ocupava.

        Chamado na troca de planta: sem isto cada troca deixava os buffers,
        os programas e as texturas da planta anterior presos na GPU.
        """
        for vao, _ in self.objetos:
            vao.release()
        for b in getattr(self, "_buffers", []):
            b.release()
        self.objetos, self._buffers = [], []
        for b in getattr(self, "_eletr", ()):
            b.release()
        self._eletr = ()
        for obj in (self.hud_vao, self.hud_vbo, self.hud_tex, self.tex,
                    self.prog, self.hud_prog):
            if obj is not None:
                obj.release()
        self.hud_tex = None

    def hud(self, img):
        """Envia a imagem do HUD (RGBA, numpy uint8)."""
        h, w = img.shape[:2]
        if self.hud_tex is None or self.hud_tex.size != (w, h):
            if self.hud_tex:
                self.hud_tex.release()
            self.hud_tex = self.ctx.texture((w, h), 4, dtype="f1")
            self.hud_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.hud_tex.write(np.ascontiguousarray(img).tobytes())

    def _uni(self, nome, valor):
        """Atribui um uniform se ele existir.

        O compilador GLSL remove uniforms que o shader nao usa; sem esta
        protecao o programa quebra ao tentar escrever num deles."""
        u = self.prog.get(nome, None)
        if u is not None:
            u.value = valor

    def desenha(self, mvp, modelo, dados, selecionado, camera, luz, anim=None):
        """Desenha a cena.

        `dados` é (n, 4) — ativação, carbonização, choque, estado da folha —
        ou um vetor só com a ativação. `anim` traz os uniforms de animação
        (ver ANIM_PADRAO).
        """
        ctx = self.ctx
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.BLEND)
        n = max(self.n_seg, 1)
        d = np.zeros((2, n, 4), dtype="f4")
        dados = np.asarray(dados, dtype="f4")
        if dados.ndim == 1:
            d[0, :len(dados), 0] = dados[:n]
        else:
            d[0, :len(dados), :dados.shape[1]] = dados[:n]
        mov = (anim or {}).get("movimento")
        if mov is not None:
            mov = np.asarray(mov, dtype="f4")
            d[1, :len(mov), :mov.shape[1]] = mov[:n]
        self.tex.write(np.ascontiguousarray(d).tobytes())
        self.tex.use(0)
        self._uni("dados", 0)
        self.prog["mvp"].write(mvp.T.astype("f4").tobytes())
        self.prog["modelo"].write(modelo.T.astype("f4").tobytes())
        self._uni("selecionado", int(selecionado if selecionado is not None else -1))
        self._uni("camera", tuple(float(x) for x in camera))
        self._uni("luz", tuple(float(x) for x in luz))
        a = dict(self.ANIM_PADRAO)
        a.update(anim or {})
        self._uni("tempo", float(a["tempo"]))
        self._uni("balanco", tuple(float(x) for x in a["balanco"]))
        self._uni("vento", float(a["vento"]))
        self._uni("altura", float(a["altura"]))
        self._uni("brasa_seg", int(a["brasa_seg"]))
        self._uni("brasa", float(a["brasa"]))
        self._uni("solo", float(a["solo"]))
        self._uni("vigor", float(a["vigor"]))
        for vao, tipo in self.objetos:
            self._uni("tipo_cena", tipo)
            vao.render()
        if getattr(self, "_eletr", ()):
            self._uni("tipo_cena", 3)
            self._eletr[0].render()
        if self.hud_tex is not None:
            ctx.disable(moderngl.DEPTH_TEST)
            ctx.enable(moderngl.BLEND)
            ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
            self.hud_tex.use(0)
            u = self.hud_prog.get("hud", None)
            if u is not None:
                u.value = 0
            self.hud_vao.render(moderngl.TRIANGLE_STRIP)


class Camera:
    """Câmera livre: WASD anda, mouse olha, espaço sobe, Q desce."""

    def __init__(self, pos=(0.0, 0.5, 1.4)):
        self.pos = np.array(pos, dtype="f8")
        self.yaw = -90.0
        self.pitch = -8.0
        self.vel = 1.1

    def frente(self):
        y, p = np.radians(self.yaw), np.radians(self.pitch)
        return np.array([np.cos(y) * np.cos(p), np.sin(p), np.sin(y) * np.cos(p)])

    def move(self, teclas, dt):
        f = self.frente()
        d = np.array([f[0], 0, f[2]])
        d /= np.linalg.norm(d) + 1e-9
        e = np.cross(d, [0, 1, 0])
        v = self.vel * (3.0 if teclas.get("shift") else 1.0)
        p = np.zeros(3)
        if teclas.get("w"): p += d
        if teclas.get("s"): p -= d
        if teclas.get("a"): p -= e
        if teclas.get("d"): p += e
        if teclas.get("space"): p += [0, 1, 0]
        if teclas.get("baixo"): p -= [0, 1, 0]
        if np.linalg.norm(p) > 0:
            self.pos += p / np.linalg.norm(p) * v * dt

    def olha(self, dx, dy, sens=0.12):
        self.yaw += dx * sens
        self.pitch = float(np.clip(self.pitch - dy * sens, -89, 89))

    def matriz(self, aspecto):
        return (perspectiva(60, aspecto, 0.02, 60.0)
                @ olhar(self.pos.astype("f4"),
                        (self.pos + self.frente()).astype("f4")))

    def raio(self, mx, my, larg, alt):
        """Raio do mouse em coordenadas de mundo (para apontar na planta)."""
        x = (2.0 * mx) / larg - 1.0
        y = 1.0 - (2.0 * my) / alt
        f = self.frente()
        up = np.array([0, 1, 0], dtype="f8")
        s = np.cross(f, up); s /= np.linalg.norm(s) + 1e-9
        u = np.cross(s, f)
        tan = np.tan(np.radians(60) / 2)
        d = f + s * (x * tan * (larg / alt)) + u * (y * tan)
        return d / np.linalg.norm(d)
