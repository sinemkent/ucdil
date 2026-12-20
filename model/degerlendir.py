"""
Modeli ölçer:
  python -m model.degerlendir                       # ince ayarlı model
  python -m model.degerlendir --model model/agirliklar/temel_model.pt

Ölçütler (proje belgesi, Bölüm 8):
  - tam eşleşme doğruluğu (üretilen UçDil == beklenen)
  - kısıtsız çözümlemede sözdizim geçerliliği (gramer kısıtının katkısını görmek için)
  - yanlış kabul: komut olmayan cümlenin komut olarak üretilme oranı
  - ortalama çıkarım süresi
"""
import argparse
import csv
import os
import time

from .cikarim import Cevirmen
from .veri_uret import kume_uret
from ucdil.parser import ayristir


def normal(d):
    try:
        return repr(ayristir(d))
    except Exception:
        return "GEÇERSİZ:" + d


def olc(c, veri, egitimde=None):
    tam = tam_kisitsiz = gecerli_kisitsiz = 0
    red_toplam = yanlis_kabul = 0
    gorulmemis = gorulmemis_dogru = 0
    sure, hatalar = 0.0, []
    for s, d in veri:
        t = time.perf_counter()
        p, _ = c.cevir(s)
        sure += time.perf_counter() - t
        pk, _ = c.cevir(s, kisitli=False)
        dogru = normal(p) == normal(d)
        tam += dogru
        tam_kisitsiz += normal(pk) == normal(d)
        gecerli_kisitsiz += not normal(pk).startswith("GEÇERSİZ")
        if d.strip() == "reddet;":
            red_toplam += 1
            yanlis_kabul += "reddet" not in p
        if egitimde is not None and s not in egitimde:
            gorulmemis += 1
            gorulmemis_dogru += dogru
        if not dogru and len(hatalar) < 8:
            hatalar.append((s, d, p))
    n = len(veri)
    sonuc = {
        "örnek": n,
        "tam eşleşme (kısıtlı)": tam / n,
        "tam eşleşme (kısıtsız)": tam_kisitsiz / n,
        "sözdizim geçerliliği (kısıtsız)": gecerli_kisitsiz / n,
        "yanlış kabul": yanlis_kabul / max(1, red_toplam),
        "ort. çıkarım (ms)": 1000 * sure / n,
    }
    if egitimde is not None:
        sonuc["eğitimde görülmemiş cümle doğruluğu"] = gorulmemis_dogru / max(1, gorulmemis)
        sonuc["görülmemiş oranı"] = gorulmemis / n
    return sonuc, hatalar


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="model/agirliklar/ucdil_model.pt")
    ap.add_argument("--adet", type=int, default=1000)
    a = ap.parse_args()
    c = Cevirmen(a.model)
    egitim = {s for s, _ in kume_uret(80_000, False, 0.0, 1)} | {s for s, _ in kume_uret(60_000, True, 0.5, 2)} \
        | {s for s, _ in kume_uret(15_000, False, 0.0, 3)}
    kok = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(kok, "ornekler", "elle_yazilmis_test.csv"), encoding="utf-8") as f:
        elle = [(r["cumle"], r["ucdil"]) for r in csv.DictReader(f)]
    kumeler = {
        "Temiz şablon testi": kume_uret(a.adet, False, 0.0, 98),
        "Gerçekçi test (geniş söyleyiş + tanıma hataları)": kume_uret(a.adet, True, 0.5, 99),
        "Elle yazılmış test (üreticiden bağımsız)": elle,
    }
    print(f"Model: {a.model}  ({os.path.getsize(a.model) / 1e6:.2f} MB)\n")
    for ad, veri in kumeler.items():
        sonuc, hatalar = olc(c, veri, egitim)
        print(f"== {ad}")
        for k, v in sonuc.items():
            print(f"   {k:40} {v:.3f}" if isinstance(v, float) else f"   {k:40} {v}")
        for s, d, p in hatalar[:4]:
            print(f"   ✗ {s!r}\n       beklenen: {d}\n       üretilen: {p}")
        print()


if __name__ == "__main__":
    main()
