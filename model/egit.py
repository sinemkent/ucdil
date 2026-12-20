"""
Eğitim betiği — iki aşama:

  1) Ön eğitim (pre-training), sıfırdan:
       python -m model.egit on_egitim
     temel şablon verisiyle rastgele ağırlıklardan başlar → model/agirliklar/temel_model.pt

  2) İnce ayar (fine-tuning):
       python -m model.egit ince_ayar [--veri kendi_verimiz.csv]
     temel modeli yükler; geniş söyleyişler + Whisper benzeri hatalar + (varsa)
     ekibin topladığı gerçek veriyle düşük öğrenme hızında eğitir → model/agirliklar/ucdil_model.pt

  CSV biçimi (başlıklı):  cumle,ucdil
                           "iki metre ileri git","git ileri 2;"
"""
import argparse
import csv
import os
import random
import time
import torch
import torch.nn.functional as F

from .model import MiniCevirmen, GirisJetonlastirici, CikisJetonlastirici, parametre_sayisi, PAD, BOS, EOS
from .veri_uret import kume_uret

KLASOR = os.path.join(os.path.dirname(__file__), "agirliklar")
GJ, CJ = GirisJetonlastirici(), CikisJetonlastirici()


def kodla(veri, azami_giris=200, azami_cikis=72):
    sonuc = []
    for s, d in veri:
        g = GJ.kodla(s)
        c = CJ.kodla(d)
        if 0 < len(g) <= azami_giris and len(c) + 2 <= azami_cikis:
            sonuc.append((g, [BOS] + c + [EOS]))
    return sonuc


def yigin_yap(ornekler):
    G = max(len(g) for g, _ in ornekler)
    C = max(len(c) for _, c in ornekler)
    giris = torch.full((len(ornekler), G), PAD, dtype=torch.long)
    cikis = torch.full((len(ornekler), C), PAD, dtype=torch.long)
    for i, (g, c) in enumerate(ornekler):
        giris[i, :len(g)] = torch.tensor(g)
        cikis[i, :len(c)] = torch.tensor(c)
    return giris, cikis


def yiginlar(veri, boyut):
    """Benzer uzunluktakileri bir araya getirerek dolgu (padding) israfını azaltır."""
    random.shuffle(veri)
    kovalar = [sorted(veri[i:i + boyut * 50], key=lambda x: len(x[0])) for i in range(0, len(veri), boyut * 50)]
    ys = [k[i:i + boyut] for k in kovalar for i in range(0, len(k), boyut)]
    random.shuffle(ys)
    return ys


def egit(model, veri, adim, oh, yigin=128, isinma=300, kayit_her=250):
    opt = torch.optim.AdamW(model.parameters(), lr=oh, weight_decay=0.01, betas=(0.9, 0.98))
    model.train()
    sayac, bas, ort = 0, time.time(), None
    while sayac < adim:
        for y in yiginlar(veri, yigin):
            if sayac >= adim:
                break
            lr = oh * min(1, (sayac + 1) / isinma) * max(0.1, 0.5 * (1 + __import__("math").cos(3.14159 * sayac / adim)))
            for gr in opt.param_groups:
                gr["lr"] = lr
            giris, cikis = yigin_yap(y)
            logit = model(giris, cikis[:, :-1])
            kayip = F.cross_entropy(logit.reshape(-1, logit.size(-1)), cikis[:, 1:].reshape(-1),
                                    ignore_index=PAD, label_smoothing=0.05)
            opt.zero_grad()
            kayip.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            ort = kayip.item() if ort is None else 0.98 * ort + 0.02 * kayip.item()
            sayac += 1
            if sayac % kayit_her == 0:
                print(f"  adım {sayac:5d}/{adim}  kayıp {ort:.4f}  lr {lr:.2e}  {time.time() - bas:.0f}s", flush=True)
    return model


def kaydet(model, yol, yarim=True):
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    agirlik = {k: (v.half() if yarim else v) for k, v in model.state_dict().items()
               if k != "cikis.weight"}  # paylaşılan ağırlık bir kez saklanır
    torch.save({"ayar": model.ayar, "agirliklar": agirlik}, yol)
    return os.path.getsize(yol)


def yukle(yol):
    v = torch.load(yol, map_location="cpu", weights_only=False)
    m = MiniCevirmen(**v["ayar"])
    m.load_state_dict({k: t.float() for k, t in v["agirliklar"].items()}, strict=False)
    m.cikis.weight = m.cikis_gomme.weight
    return m


def csv_oku(yol):
    with open(yol, encoding="utf-8") as f:
        return [(r["cumle"], r["ucdil"]) for r in csv.DictReader(f)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("asama", choices=["on_egitim", "ince_ayar"])
    ap.add_argument("--adim", type=int, default=None)
    ap.add_argument("--veri", default=None, help="ince ayar için ek CSV (cumle,ucdil)")
    ap.add_argument("--tohum", type=int, default=0)
    a = ap.parse_args()
    torch.manual_seed(a.tohum)
    random.seed(a.tohum)

    if a.asama == "on_egitim":
        veri = kodla(kume_uret(80_000, genis=False, gurultu_olasilik=0.0, tohum=1))
        model = MiniCevirmen(GJ.boyut, CJ.boyut)
        print(f"Ön eğitim: {len(veri)} örnek, {parametre_sayisi(model):,} parametre "
              f"(≈{parametre_sayisi(model) * 4 / 1e6:.2f} MB float32)")
        egit(model, veri, a.adim or 6000, oh=2e-3)
        boyut = kaydet(model, os.path.join(KLASOR, "temel_model.pt"))
    else:
        model = yukle(os.path.join(KLASOR, "temel_model.pt"))
        veri = kume_uret(60_000, genis=True, gurultu_olasilik=0.5, tohum=2)
        veri += kume_uret(15_000, genis=False, gurultu_olasilik=0.0, tohum=3)   # unutmayı önlemek için tekrar
        if a.veri:
            kendi = csv_oku(a.veri)
            print(f"  ek veri: {len(kendi)} örnek (x10 ağırlıkla)")
            veri += kendi * 10
        veri = kodla(veri)
        print(f"İnce ayar: {len(veri)} örnek")
        egit(model, veri, a.adim or 4000, oh=7e-4, isinma=100)
        boyut = kaydet(model, os.path.join(KLASOR, "ucdil_model.pt"))
    print(f"Kaydedildi ({boyut / 1e6:.2f} MB, float16)")


if __name__ == "__main__":
    main()
