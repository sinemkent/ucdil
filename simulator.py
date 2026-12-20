"""
SITL kurulmadan deneme yapabilmek için basit kinematik simülatör.
Güvenlik doğrulayıcısıyla aynı durum modelini kullanır ve uçuş izini çizer.
"""
from .guvenlik import AracDurumu, uygula


class MiniSimulator:
    def __init__(self):
        self.durum = AracDurumu()
        self.durum.iz.append((0.0, 0.0, 0.0))

    def yurut(self, jsonlar, kayit=print):
        for j in jsonlar:
            if j["eylem"] in ("onay", "iptal", "reddet"):
                continue
            uygula(self.durum, j)
            d = self.durum
            kayit(f"[sim] {j['eylem']:8} → konum=({d.x:6.1f},{d.y:6.1f}) irtifa={d.z:5.1f} "
                  f"yön={d.yaw:5.0f}° {'havada' if d.havada else 'yerde'}")

    def iz_ciz(self, dosya="ucus_izi.png", baslik="Uçuş izi"):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        xs, ys, zs = zip(*self.durum.iz)
        fig = plt.figure(figsize=(6, 5))
        ax = fig.add_subplot(projection="3d")
        ax.plot(ys, xs, zs, marker="o", color="#2a6fdb")
        ax.scatter([0], [0], [0], color="#d33", s=60, label="ev")
        ax.set_xlabel("doğu (m)"); ax.set_ylabel("kuzey (m)"); ax.set_zlabel("irtifa (m)")
        ax.set_title(baslik); ax.legend()
        fig.tight_layout(); fig.savefig(dosya, dpi=110); plt.close(fig)
        return dosya
