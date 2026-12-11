"""Mede o que o modelo de `fisiologia.py` produz, sem gráficos.

Confere: repouso, limiar, amplitude e duração do AP, refratariedade,
velocidade de propagação, forma do VP e amplitude extracelular.

As referências de comparação vêm das 171 respostas medidas na Libreria de
MADARIAGA et al. (2024), Plant Signaling & Behavior, 19(1):2310977:
velocidade de condução de 2 a 9 mm/s e largura a meia altura com mediana de
2,35 s (quartis de 0,90 e 4,97 s).
"""
import sys, numpy as np
sys.path.insert(0, __file__.rsplit("\\", 1)[0])
from fisiologia import Planta, Ambiente, EM_REPOUSO


def cadeia(n=60, passo_m=0.02):
    viz = np.array([[i, i + 1] for i in range(n - 1)])
    pos = np.zeros((n, 3))
    pos[:, 1] = np.arange(n) * passo_m
    return Planta(n=n, vizinhos=viz, pos=pos)


def roda(p, dur_s, dt=1.0, grava=(0,)):
    passos = int(dur_s * 1000 / dt)
    hist = {no: np.empty(passos) for no in grava}
    extra = np.empty(passos)
    for k in range(passos):
        p.passo(dt)
        for no in grava:
            hist[no][k] = p.Em[no]
        extra[k] = p.potencial_extracelular(grava[0])
    t = np.arange(passos) * dt / 1000.0
    return t, hist, extra


def roda_com_estimulo(p, dur_s, dt=1.0, grava=(0,), t_estim=1.0, forca=1.0):
    passos = int(dur_s * 1000 / dt)
    hist = {no: np.empty(passos) for no in grava}
    extra = np.empty(passos)
    k_estim = int(t_estim * 1000 / dt)
    for k in range(passos):
        if k == k_estim:
            p.estimulo_mecanico(grava[0], forca=forca)
        p.passo(dt)
        for no in grava:
            hist[no][k] = p.Em[no]
        extra[k] = p.potencial_extracelular(grava[0])
    return np.arange(passos) * dt / 1000.0, hist, extra


def metricas(t, v):
    base = v[0]
    pico = v.max()
    amp = pico - base
    i_pico = int(np.argmax(v))
    meia = base + amp / 2
    acima = np.where(v > meia)[0]
    dur = (t[acima[-1]] - t[acima[0]]) if len(acima) > 1 else 0.0
    subida = t[i_pico] - t[acima[0]] if len(acima) else 0.0
    return amp, dur, subida, base, pico


print("=" * 72)
print("1. REPOUSO (30 s sem estímulo)")
p = cadeia()
t, h, e = roda(p, 30, grava=(0, 30))
print(f"   Em repouso = {p.Em[0]:8.2f} mV (esperado perto de {EM_REPOUSO})")
print(f"   deriva     = {p.deriva[0]:8.3f} mV   Ca = {p.ca[0]:.3f} uM")
print(f"   extracelular = {e[-1]*1e3:8.3f} uV")

print("\n2. LIMIAR: estímulo mecânico de força crescente")
for f in (0.2, 0.4, 0.6, 0.8, 1.0, 1.5):
    p = cadeia(n=10)
    for _ in range(2000):
        p.passo()
    p.estimulo_mecanico(0, forca=f)
    pico = EM_REPOUSO
    for _ in range(6000):
        p.passo()
        pico = max(pico, p.Em[0])
    print(f"   forca {f:3.1f} -> pico {pico:8.2f} mV  "
          f"{'DISPAROU' if pico > -60 else 'sublimiar'}")

print("\n3. FORMA DO POTENCIAL DE ACAO (nó estimulado)")
p = cadeia(n=40)
for _ in range(2000):
    p.passo()
# grava 1 s antes do estímulo, para a linha de base entrar na medida
import threading
class _Gatilho:
    pass
p._disparar_em = 1000
t, h, e = roda_com_estimulo(p, 14, grava=(0, 5, 20))
amp, dur, sub, base, pico = metricas(t, h[0])
print(f"   amplitude      {amp:7.1f} mV   (literatura: 50 a 100 mV intracelular)")
print(f"   pico           {pico:7.1f} mV")
print(f"   subida         {sub:7.2f} s")
print(f"   largura a meia {dur:7.2f} s    (Libreria: mediana 2,35 s, "
      f"quartis 0,90 a 4,97 s)")
print(f"   extracelular   {np.ptp(e)*1e3:7.1f} uV  (alvo: poucos mV = milhares de uV)")

print("\n4. PROPAGACAO")
# a frente anda na velocidade de condução: num nó a cada 4 s (2 cm a 5 mm/s)
p2 = cadeia(n=12)
for _ in range(2000):
    p2.passo()
p2.estimulo_mecanico(0, forca=1.2)
chegada = np.full(12, np.nan)
for k in range(120000):
    p2.passo()
    novo = (p2.Em > -40) & np.isnan(chegada)
    chegada[novo] = p2.t / 1000.0
    if not np.isnan(chegada).any():
        break
ok = ~np.isnan(chegada)
print(f"   nos que dispararam: {ok.sum()}/12")
if ok.sum() > 2:
    d = np.arange(12)[ok] * 0.02
    vel = np.polyfit(chegada[ok] - chegada[ok][0], d - d[0], 1)[0]
    print(f"   velocidade = {vel*1000:.1f} mm/s   (em planta: 2 a 9 mm/s)")
    print(f"   atraso por nó de 2 cm = {np.diff(chegada[ok]).mean():.1f} s")
else:
    print("   NAO PROPAGOU")

print("\n5. POTENCIAL DE VARIACAO (onda lenta isolada, medindo a 20 cm)")
# A onda e lancada sozinha, sem estimulo termico: com a chama o que chega ao
# no 10 primeiro e a frente do AP (20 cm a 5 mm/s = 40 s), e a medida do VP
# sairia contaminada por ela.
p = cadeia(n=40)
for _ in range(2000):
    p.passo()
p.lanca_vp(0, amplitude=1.1)
reg = []
for _ in range(200000):
    p.passo(2.0)
    reg.append((p.Em[10], p.potencial_extracelular(10)))
reg = np.array(reg)
tt = np.arange(len(reg)) * 2.0 / 1000.0
base = reg[0, 0]
amp = reg[:, 0].max() - base
meia = np.where(reg[:, 0] > base + amp / 2)[0]
dur = (tt[meia[-1]] - tt[meia[0]]) if len(meia) > 1 else 0.0
chegada = tt[int(np.argmax(reg[:, 0]))]
disparou = reg[:, 0].max() > -40.0
print(f"   amplitude      {amp:7.1f} mV   (literatura: dezenas de mV longe da ferida)")
print(f"   chegada ao no 10 (20 cm) {chegada:6.1f} s  (20 cm a 2,5 mm/s = 80 s)")
print(f"   largura a meia {dur:7.1f} s    (alvo: dezenas de segundos)")
print(f"   extracelular   {np.ptp(reg[:, 1])*1e3:7.1f} uV")
print(f"   disparou AP a 20 cm da ferida: {'SIM' if disparou else 'nao'} "
      f"(deve ser nao: longe da ferida o VP fica subliminar)")

print("\n6. TEMPERATURA E LUZ (deriva lenta)")
for temp, luz in ((22, 1.0), (35, 1.0), (22, 0.0)):
    p = cadeia(n=5)
    p.amb = Ambiente(temperatura=temp, luz=luz)
    for _ in range(180000):
        p.passo()
    print(f"   T={temp}C luz={luz} -> Em {p.Em[0]:8.2f} mV | "
          f"deriva {p.deriva[0]:6.2f} mV | extra {p.potencial_extracelular(0)*1e3:8.1f} uV")
