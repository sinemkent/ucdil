"""
Kural tabanlı güvenlik doğrulayıcısı (anlamsal çözümleme).

Gramer sözdizimini garanti eder; bu katman ANLAMI denetler. Program önce
sanal bir durum üzerinde baştan sona "kuru çalıştırılır"; tek bir kural
bozulursa programın TAMAMI reddedilir (atomik onay).
"""
import math
from dataclasses import dataclass, field

SINIRLAR = {
    "azami_mesafe": 20.0,      # tek komutta en fazla öteleme (m)
    "asgari_irtifa": 1.0,      # havadayken en düşük irtifa (m)
    "azami_irtifa": 30.0,      # (m)
    "cografi_yaricap": 50.0,   # eve göre yatay sınır (m)
    "asgari_hiz": 0.5, "azami_hiz": 10.0,   # m/s
    "azami_bekleme": 60,       # s
}
IZINLI_EYLEMLER = {"kalk", "in", "eve_dön", "bekle", "git", "irtifa", "dön", "hız", "onay", "iptal"}
KRITIK_EYLEMLER = {"kalk", "in", "eve_dön"}   # operatör onayı ister


@dataclass
class AracDurumu:
    havada: bool = False
    x: float = 0.0   # kuzey (m)
    y: float = 0.0   # doğu (m)
    z: float = 0.0   # irtifa (m, yukarı +)
    yaw: float = 0.0  # derece, 0 = kuzey, saat yönü +
    hiz: float = 2.0
    iz: list = field(default_factory=list)

    def kopya(self):
        return AracDurumu(self.havada, self.x, self.y, self.z, self.yaw, self.hiz, list(self.iz))


@dataclass
class Karar:
    onay: bool
    neden: str = ""
    onay_gerekli: bool = False
    son_durum: AracDurumu | None = None


def uygula(d: AracDurumu, j: dict):
    """Bir JSON komutunu durum üzerinde uygular; kural ihlalinde ValueError."""
    S, e = SINIRLAR, j["eylem"]
    if e not in IZINLI_EYLEMLER:
        raise ValueError(f"'{e}' izinli komut listesinde değil")
    if e == "kalk":
        if d.havada:
            raise ValueError("araç zaten havada")
        if not S["asgari_irtifa"] <= j["irtifa"] <= S["azami_irtifa"]:
            raise ValueError(f"kalkış irtifası {S['asgari_irtifa']}-{S['azami_irtifa']} m aralığında olmalı")
        d.havada, d.z = True, float(j["irtifa"])
    elif e in ("in", "eve_dön"):
        if not d.havada:
            raise ValueError("araç yerde, iniş/eve dönüş anlamsız")
        if e == "eve_dön":
            d.x = d.y = 0.0
        d.havada, d.z = False, 0.0
    elif e == "bekle":
        if j.get("süre", 0) > S["azami_bekleme"]:
            raise ValueError(f"bekleme en fazla {S['azami_bekleme']} s")
    elif e == "git":
        if not d.havada:
            raise ValueError("önce kalkış yapılmalı")
        m = j["mesafe"]
        if not 0 < m <= S["azami_mesafe"]:
            raise ValueError(f"tek seferde en fazla {S['azami_mesafe']} m gidilebilir")
        aci = math.radians(d.yaw + {"ileri": 0, "sağ": 90, "geri": 180, "sol": 270}[j["yön"]])
        d.x += m * math.cos(aci)
        d.y += m * math.sin(aci)
        if math.hypot(d.x, d.y) > S["cografi_yaricap"]:
            raise ValueError(f"coğrafi sınır ({S['cografi_yaricap']} m) aşılıyor")
    elif e == "irtifa":
        if not d.havada:
            raise ValueError("önce kalkış yapılmalı")
        if abs(j["değişim"]) > S["azami_mesafe"]:
            raise ValueError(f"tek seferde en fazla {S['azami_mesafe']} m irtifa değişimi")
        yeni = d.z + j["değişim"]
        if yeni < S["asgari_irtifa"]:
            raise ValueError(f"irtifa {S['asgari_irtifa']} m altına inemez (iniş için 'in')")
        if yeni > S["azami_irtifa"]:
            raise ValueError(f"irtifa {S['azami_irtifa']} m üstüne çıkamaz")
        d.z = yeni
    elif e == "dön":
        if not d.havada:
            raise ValueError("önce kalkış yapılmalı")
        if not 0 < j["açı"] <= 360:
            raise ValueError("dönüş açısı 1-360 derece olmalı")
        d.yaw = (d.yaw + (j["açı"] if j["yön"] == "sağ" else -j["açı"])) % 360
    elif e == "hız":
        if not S["asgari_hiz"] <= j["değer"] <= S["azami_hiz"]:
            raise ValueError(f"hız {S['asgari_hiz']}-{S['azami_hiz']} m/s aralığında olmalı")
        d.hiz = j["değer"]
    d.iz.append((d.x, d.y, d.z))


def dogrula(jsonlar, durum: AracDurumu, guven: float = 1.0, guven_esigi: float = 0.6) -> Karar:
    if not jsonlar:
        return Karar(False, "boş program")
    if any(j["eylem"] == "reddet" for j in jsonlar):
        return Karar(False, "komut olarak anlaşılmadı (reddet)")
    if guven < guven_esigi:
        return Karar(False, f"düşük güven ({guven:.2f} < {guven_esigi}); lütfen tekrarlayın")
    d = durum.kopya()
    for i, j in enumerate(jsonlar, 1):
        if j["eylem"] in ("onay", "iptal"):
            if len(jsonlar) > 1:
                return Karar(False, "onay/iptal başka komutlarla birlikte verilemez")
            continue
        try:
            uygula(d, j)
        except ValueError as hata:
            return Karar(False, f"{i}. komut ({j['eylem']}): {hata}")
    kritik = any(j["eylem"] in KRITIK_EYLEMLER for j in jsonlar)
    return Karar(True, "uygun", onay_gerekli=kritik, son_durum=d)
