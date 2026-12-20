"""
UçDil — Türkçe sesli komutla İHA kontrolü, uçtan uca boru hattı.

   ses ──Whisper tiny──▶ Türkçe metin ──MiniÇevirmen (≈1 MB)──▶ UçDil kodu
       ──LL(1) parser──▶ AST ──dönüştürücü──▶ JSON ──güvenlik──▶ MAVLink ──▶ ArduPilot SITL

Kullanım:
  python ana.py metin                    # klavyeden Türkçe cümle yaz (mikrofonsuz deneme)
  python ana.py ses                      # mikrofonla konuş (faster-whisper + sounddevice gerekir)
  python ana.py kod "kalk 3; git ileri 2; in;"   # UçDil kodunu doğrudan çalıştır
  python ana.py demo                     # hazır senaryo, uçuş izini ucus_izi.png'ye çizer

  --sitl udp:127.0.0.1:14551             # mini simülatör yerine ArduPilot SITL'e bağlan
"""
import argparse
import json
import sys
import time

from ucdil.donusturucu import donustur, DonusturmeHatasi
from ucdil.guvenlik import dogrula
from ucdil.lexer import SozcukHatasi
from ucdil.parser import SozdizimHatasi
from ucdil.simulator import MiniSimulator


def geri_bildirim(metin):
    """7. aşama: anlaşılan komutu operatöre bildir (pyttsx3 varsa sesli)."""
    print(f"🔊 {metin}")
    try:
        import pyttsx3
        motor = pyttsx3.init()
        motor.say(metin)
        motor.runAndWait()
    except Exception:
        pass


class Sistem:
    def __init__(self, sitl=None, sitl_arm=False, model_yolu="model/agirliklar/ucdil_model.pt"):
        self.sim = MiniSimulator()
        self.kopru = None
        if sitl:
            from ucdil.mavlink_kopru import Kopru
            self.kopru = Kopru(sitl, sitl_arm=sitl_arm)
        self.cevirmen = None
        self.model_yolu = model_yolu
        self.bekleyen = None   # onay bekleyen (jsonlar, mavlinkler)

    def _cevirmen(self):
        if self.cevirmen is None:
            from model.cikarim import Cevirmen
            self.cevirmen = Cevirmen(self.model_yolu)
        return self.cevirmen

    def cumle_isle(self, cumle):
        t0 = time.perf_counter()
        kod, guven = self._cevirmen().cevir(cumle)
        print(f"   UçDil  : {kod}   (güven {guven:.2f}, {1000 * (time.perf_counter() - t0):.0f} ms)")
        self.kod_isle(kod, guven)

    def kod_isle(self, kod, guven=1.0):
        try:
            jsonlar, mesajlar = donustur(kod)
        except (SozcukHatasi, SozdizimHatasi, DonusturmeHatasi) as h:
            geri_bildirim(f"Kod hatalı: {h}")
            return
        # onay / iptal akışı
        if len(jsonlar) == 1 and jsonlar[0]["eylem"] in ("onay", "iptal"):
            if not self.bekleyen:
                geri_bildirim("Onay bekleyen komut yok.")
            elif jsonlar[0]["eylem"] == "iptal":
                self.bekleyen = None
                geri_bildirim("İptal edildi.")
            else:
                j, m = self.bekleyen
                self.bekleyen = None
                self._yurut(j, m)
            return
        karar = dogrula(jsonlar, self.sim.durum, guven)
        if not karar.onay:
            geri_bildirim(f"Uygulanmadı: {karar.neden}")
            return
        print("   JSON   :", json.dumps(jsonlar, ensure_ascii=False))
        if karar.onay_gerekli:
            self.bekleyen = (jsonlar, mesajlar)
            geri_bildirim(f"Anlaşılan: {kod} — kritik komut, 'onayla' ya da 'iptal' deyin.")
            return
        self._yurut(jsonlar, mesajlar)

    def _yurut(self, jsonlar, mesajlar):
        geri_bildirim("Uygulanıyor: " + ", ".join(j["eylem"] for j in jsonlar))
        self.sim.yurut(jsonlar)
        if self.kopru:
            self.kopru.yurut(mesajlar)


DEMO = [
    "üç metreye kalk", "onayla",
    "kenarı dört metre olan bir kare çiz",
    "iki metre yüksel ardından doksan derece sola dön",
    "elli metre ileri git",              # güvenlik: tek seferde 20 m sınırı
    "bugün hava çok güzel",              # reddet
    "beş metre ileri git sonra eve dön", "onayla",
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kip", choices=["metin", "ses", "kod", "demo"])
    ap.add_argument("kaynak", nargs="?", help="kod kipi için UçDil programı")
    ap.add_argument("--sitl", default=None)
    ap.add_argument("--sitl-arm", action="store_true", help="YALNIZCA SITL: aracı köprü arm etsin")
    ap.add_argument("--model", default="model/agirliklar/ucdil_model.pt")
    a = ap.parse_args()
    s = Sistem(a.sitl, a.sitl_arm, a.model)

    if a.kip == "kod":
        s.kod_isle(a.kaynak or sys.stdin.read())
        if s.bekleyen:
            s.kod_isle("onayla;")
    elif a.kip == "demo":
        for c in DEMO:
            print(f"\n🎤 {c}")
            s.cumle_isle(c)
        print("\nUçuş izi:", s.sim.iz_ciz("ucus_izi.png", "UçDil demo uçuşu"))
    elif a.kip == "metin":
        print("Türkçe komut yazın (çıkmak için boş satır).")
        while (c := input("\n🎤 > ").strip()):
            s.cumle_isle(c)
    else:
        from ses.ses_tanima import SesTanima, mikrofondan_kaydet
        st = SesTanima()
        print(f"Konuşma tanıma: Whisper tiny ({st.motor}). Enter'a basıp konuşun, çıkmak için q.")
        while input("\n[Enter] ").strip().lower() != "q":
            t0 = time.perf_counter()
            metin = st.metne_cevir(mikrofondan_kaydet())
            print(f"🎤 {metin}   ({1000 * (time.perf_counter() - t0):.0f} ms)")
            if metin:
                s.cumle_isle(metin)


if __name__ == "__main__":
    main()
