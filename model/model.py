"""
Sıfırdan yazılmış küçük kodlayıcı-çözücü (encoder-decoder) transformer.

  Giriş : Türkçe cümle, karakter düzeyinde
  Çıkış : UçDil jetonları (anahtar sözcükler, ; { }, rakamlar, '.')

Varsayılan yapılandırma ≈ 270 bin parametre ≈ 1.1 MB (float32), ≈ 0.55 MB (float16).
Hazır model kütüphanesi kullanılmaz; dikkat (attention) dahil her katman burada yazılıdır.
"""
import math
import re
import torch
import torch.nn as nn
import torch.nn.functional as F

from ucdil.gramer import ANAHTAR_SOZCUKLER, SEMBOLLER

# ---------------------------------------------------------------------------
# Jetonlaştırıcılar
# ---------------------------------------------------------------------------
PAD, BOS, EOS, UNK = 0, 1, 2, 3
GIRIS_KARAKTERLERI = list("abcçdefgğhıijklmnoöprsştuüvyzqwx0123456789 '.,?!-")


def tr_kucuk(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


class GirisJetonlastirici:
    def __init__(self):
        self.sozluk = {c: i + 4 for i, c in enumerate(GIRIS_KARAKTERLERI)}
        self.boyut = len(self.sozluk) + 4

    def kodla(self, s, azami=200):
        s = re.sub(r"\s+", " ", tr_kucuk(s).strip())[:azami]
        return [self.sozluk.get(c, UNK) for c in s]


CIKIS_JETONLARI = list(ANAHTAR_SOZCUKLER.values()) + list(SEMBOLLER.values()) + list("0123456789") + ["."]


class CikisJetonlastirici:
    def __init__(self):
        self.jetonlar = ["<pad>", "<bos>", "<eos>", "<unk>"] + CIKIS_JETONLARI
        self.sozluk = {j: i for i, j in enumerate(self.jetonlar)}
        self.boyut = len(self.jetonlar)
        anahtar = sorted(ANAHTAR_SOZCUKLER.values(), key=len, reverse=True)
        self._desen = re.compile("|".join(map(re.escape, anahtar)) + r"|[0-9]|\.|;|\{|\}")

    def kodla(self, dsl):
        return [self.sozluk[j] for j in self._desen.findall(dsl)]

    def coz(self, kimlikler):
        parcalar = []
        for i in kimlikler:
            j = self.jetonlar[i]
            if j in ("<pad>", "<bos>", "<eos>", "<unk>"):
                continue
            onceki = parcalar[-1] if parcalar else ""
            if (j.isdigit() or j == ".") and onceki and (onceki[-1].isdigit() or onceki[-1] == "."):
                parcalar[-1] += j
            elif j == ";" and parcalar:
                parcalar[-1] += j
            else:
                parcalar.append(j)
        return " ".join(parcalar)


# ---------------------------------------------------------------------------
# Katmanlar
# ---------------------------------------------------------------------------
class CokBasliDikkat(nn.Module):
    def __init__(self, d, basliklar):
        super().__init__()
        assert d % basliklar == 0
        self.h, self.dk = basliklar, d // basliklar
        self.q, self.k, self.v, self.o = (nn.Linear(d, d) for _ in range(4))

    def forward(self, x, bellek, maske=None):
        B, Tq, D = x.shape
        Tk = bellek.shape[1]
        q = self.q(x).view(B, Tq, self.h, self.dk).transpose(1, 2)
        k = self.k(bellek).view(B, Tk, self.h, self.dk).transpose(1, 2)
        v = self.v(bellek).view(B, Tk, self.h, self.dk).transpose(1, 2)
        skor = q @ k.transpose(-2, -1) / math.sqrt(self.dk)        # (B, h, Tq, Tk)
        if maske is not None:
            skor = skor.masked_fill(~maske, float("-inf"))
        a = torch.softmax(skor, dim=-1) @ v
        return self.o(a.transpose(1, 2).reshape(B, Tq, D))


class IleriBesleme(nn.Module):
    def __init__(self, d, ara):
        super().__init__()
        self.a, self.b = nn.Linear(d, ara), nn.Linear(ara, d)

    def forward(self, x):
        return self.b(F.gelu(self.a(x)))


class KodlayiciKatman(nn.Module):
    def __init__(self, d, h, ara, birakma):
        super().__init__()
        self.n1, self.n2 = nn.LayerNorm(d), nn.LayerNorm(d)
        self.dikkat, self.ff = CokBasliDikkat(d, h), IleriBesleme(d, ara)
        self.drop = nn.Dropout(birakma)

    def forward(self, x, maske):
        y = self.n1(x)
        x = x + self.drop(self.dikkat(y, y, maske))
        return x + self.drop(self.ff(self.n2(x)))


class CozucuKatman(nn.Module):
    def __init__(self, d, h, ara, birakma):
        super().__init__()
        self.n1, self.n2, self.n3 = nn.LayerNorm(d), nn.LayerNorm(d), nn.LayerNorm(d)
        self.oz, self.capraz, self.ff = CokBasliDikkat(d, h), CokBasliDikkat(d, h), IleriBesleme(d, ara)
        self.drop = nn.Dropout(birakma)

    def forward(self, x, bellek, oz_maske, capraz_maske):
        y = self.n1(x)
        x = x + self.drop(self.oz(y, y, oz_maske))
        x = x + self.drop(self.capraz(self.n2(x), bellek, capraz_maske))
        return x + self.drop(self.ff(self.n3(x)))


class MiniCevirmen(nn.Module):
    """Türkçe cümle → UçDil çeviren küçük transformer."""

    def __init__(self, giris_sozluk, cikis_sozluk, d=80, basliklar=4, ara=160,
                 kodlayici_katman=2, cozucu_katman=2, azami_giris=200, azami_cikis=72, birakma=0.1):
        super().__init__()
        self.ayar = dict(giris_sozluk=giris_sozluk, cikis_sozluk=cikis_sozluk, d=d, basliklar=basliklar,
                         ara=ara, kodlayici_katman=kodlayici_katman, cozucu_katman=cozucu_katman,
                         azami_giris=azami_giris, azami_cikis=azami_cikis, birakma=birakma)
        self.giris_gomme = nn.Embedding(giris_sozluk, d, padding_idx=PAD)
        self.cikis_gomme = nn.Embedding(cikis_sozluk, d, padding_idx=PAD)
        self.giris_konum = nn.Embedding(azami_giris, d)
        self.cikis_konum = nn.Embedding(azami_cikis, d)
        self.kodlayici = nn.ModuleList(KodlayiciKatman(d, basliklar, ara, birakma) for _ in range(kodlayici_katman))
        self.cozucu = nn.ModuleList(CozucuKatman(d, basliklar, ara, birakma) for _ in range(cozucu_katman))
        self.kod_norm, self.coz_norm = nn.LayerNorm(d), nn.LayerNorm(d)
        self.cikis = nn.Linear(d, cikis_sozluk, bias=False)
        self.cikis.weight = self.cikis_gomme.weight   # ağırlık paylaşımı: parametre tasarrufu
        self.drop = nn.Dropout(birakma)

    def kodla(self, giris):
        B, T = giris.shape
        maske = (giris != PAD)[:, None, None, :]
        x = self.drop(self.giris_gomme(giris) + self.giris_konum(torch.arange(T, device=giris.device)))
        for k in self.kodlayici:
            x = k(x, maske)
        return self.kod_norm(x), maske

    def coz(self, cikis_girdi, bellek, capraz_maske):
        B, T = cikis_girdi.shape
        nedensel = torch.tril(torch.ones(T, T, dtype=torch.bool, device=cikis_girdi.device))[None, None]
        x = self.drop(self.cikis_gomme(cikis_girdi) + self.cikis_konum(torch.arange(T, device=cikis_girdi.device)))
        for k in self.cozucu:
            x = k(x, bellek, nedensel, capraz_maske)
        return self.cikis(self.coz_norm(x))

    def forward(self, giris, cikis_girdi):
        bellek, maske = self.kodla(giris)
        return self.coz(cikis_girdi, bellek, maske)


def parametre_sayisi(model):
    return sum(p.numel() for p in model.parameters())
