"""README ve rapor için demo uçuşunun hareketli görselini üretir:
    python docs/gorsel_uret.py      → docs/demo_ucus.gif
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter

from model.cikarim import Cevirmen
from ucdil.donusturucu import donustur
from ucdil.guvenlik import AracDurumu, uygula

CUMLELER = ["üç metreye kalk", "kenarı dört metre olan bir kare çiz",
            "iki metre yüksel ardından doksan derece sola dön", "beş metre ileri git sonra eve dön"]

c = Cevirmen()
d = AracDurumu()
noktalar, etiketler = [(0.0, 0.0, 0.0)], [""]
for cumle in CUMLELER:
    kod, _ = c.cevir(cumle)
    for j in donustur(kod)[0]:
        uygula(d, j)
        noktalar.append((d.x, d.y, d.z))
        etiketler.append(f'🎤 "{cumle}"\n→ {kod}')

# her ara bölümü birkaç kareye böl
ADIM = 6
kareler = []
for i in range(1, len(noktalar)):
    a, b = noktalar[i - 1], noktalar[i]
    for k in range(1, ADIM + 1):
        t = k / ADIM
        kareler.append((i, tuple(a[n] + (b[n] - a[n]) * t for n in range(3))))
kareler += [kareler[-1]] * 10

fig = plt.figure(figsize=(6.4, 5.2))
ax = fig.add_subplot(projection="3d")


def ciz(f):
    i, p = kareler[f]
    ax.cla()
    yol = noktalar[:i] + [p]
    xs, ys, zs = zip(*yol)
    ax.plot(ys, xs, zs, color="#2a6fdb", lw=2)
    ax.scatter([p[1]], [p[0]], [p[2]], color="#2a6fdb", s=60)
    ax.scatter([0], [0], [0], color="#d33", s=50)
    ax.set_xlim(-6, 6); ax.set_ylim(-1, 10); ax.set_zlim(0, 6)
    ax.set_xlabel("doğu (m)"); ax.set_ylabel("kuzey (m)"); ax.set_zlabel("irtifa (m)")
    ax.set_title(etiketler[i].replace("🎤 ", ""), fontsize=9)


anim = FuncAnimation(fig, ciz, frames=len(kareler))
cikti = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo_ucus.gif")
anim.save(cikti, writer=PillowWriter(fps=8))
print(cikti)
