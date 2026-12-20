"""
Gramer kısıtlı çözümleme (grammar-constrained decoding).

Model her adımda tüm çıkış sözlüğü üzerinde olasılık üretir; ancak yalnızca
UçDil gramerinin o anda kabul ettiği jetonlara izin verilir. İzinli jetonlar,
LL(1) yığıtlı özdevinirin (PDA) o anki yığıtı üzerinden kuru çalıştırmayla,
sayılar ise küçük bir DFA ile ([0-9]{1,3}(.[0-9])?) belirlenir.

Sonuç: model ne üretirse üretsin çıktı HER ZAMAN sözdizimsel olarak geçerli bir
UçDil programıdır — otomata teorisinin doğrudan bir uygulaması.
"""
import math
import torch
torch.set_num_threads(1)  # küçük model: tek çekirdek daha hızlı, gömülü hedefi de temsil eder

from ucdil.gramer import TABLO, KURALLAR, BASLANGIC, EPS, SON, ucbirim_mi, ANAHTAR_SOZCUKLER, SEMBOLLER
from .model import MiniCevirmen, GirisJetonlastirici, CikisJetonlastirici, BOS, EOS

UCBIRIM_JETON = {**ANAHTAR_SOZCUKLER, **SEMBOLLER}
JETON_UCBIRIM = {v: k for k, v in UCBIRIM_JETON.items()}


def _tuket(yigit, a):
    """yığıt kopyası üzerinde a uçbirimini tüketmeyi dener; başarıda yeni yığıt."""
    yigit = list(yigit)
    while yigit:
        X = yigit.pop()
        if X == EPS:
            continue
        if ucbirim_mi(X):
            return yigit if X == a else None
        k = TABLO[X].get(a)
        if k is None:
            return None
        yigit.extend(reversed(KURALLAR[k][1]))
    return None


class GramerDurumu:
    AZAMI_RAKAM = 3

    def __init__(self):
        self.yigit = [BASLANGIC]
        self.rakam = 0          # sayı içindeysek tam kısımdaki rakam sayısı
        self.ondalik = None     # None: nokta yok, 0: nokta okundu, 1: ondalık rakam okundu
        self.bitti = False

    def _sayi_kapat(self):
        if self.rakam:
            self.yigit = _tuket(self.yigit, "SAYI")
            self.rakam, self.ondalik = 0, None

    def izinli(self):
        """İzinli çıkış jetonları (metin) kümesi; '<eos>' giriş sonunu temsil eder."""
        if self.ondalik == 0:
            return set("0123456789")
        izin = set()
        yigit = self.yigit
        if self.rakam:
            if self.ondalik is None:
                if self.rakam < self.AZAMI_RAKAM:
                    izin |= set("0123456789")
                izin.add(".")
            yigit = _tuket(yigit, "SAYI")
        for t in UCBIRIM_JETON:
            if _tuket(yigit, t) is not None:
                izin.add(UCBIRIM_JETON[t])
        if not self.rakam and _tuket(yigit, "SAYI") is not None:
            izin |= set("0123456789")
        if _tuket(yigit, SON) is not None:
            izin.add("<eos>")
        return izin

    def ilerle(self, jeton):
        if jeton.isdigit():
            if self.ondalik == 0:
                self.ondalik = 1
            else:
                self.rakam += 1
            return
        if jeton == ".":
            self.ondalik = 0
            return
        self._sayi_kapat()
        if jeton == "<eos>":
            self.yigit = _tuket(self.yigit, SON)
            self.bitti = True
            return
        self.yigit = _tuket(self.yigit, JETON_UCBIRIM[jeton])
        assert self.yigit is not None, f"gramer dışı jeton: {jeton}"


class Cevirmen:
    """Eğitilmiş modeli yükler; Türkçe cümleyi UçDil koduna çevirir."""

    def __init__(self, yol="model/agirliklar/ucdil_model.pt"):
        veri = torch.load(yol, map_location="cpu", weights_only=False)
        self.model = MiniCevirmen(**veri["ayar"])
        self.model.load_state_dict({k: v.float() for k, v in veri["agirliklar"].items()}, strict=False)
        self.model.cikis.weight = self.model.cikis_gomme.weight
        self.model.eval()
        self.gj, self.cj = GirisJetonlastirici(), CikisJetonlastirici()

    @torch.no_grad()
    def cevir(self, cumle: str, kisitli=True):
        """→ (ucdil_kodu, güven ∈ [0,1])"""
        giris = torch.tensor([self.gj.kodla(cumle) or [3]])
        bellek, maske = self.model.kodla(giris)
        cikti, log_olas = [BOS], []
        durum = GramerDurumu()
        for _ in range(self.model.ayar["azami_cikis"] - 1):
            logit = self.model.coz(torch.tensor([cikti]), bellek, maske)[0, -1]
            olas = torch.softmax(logit, -1)
            if kisitli:
                izin = durum.izinli()
                maske_v = torch.full_like(logit, float("-inf"))
                for j in izin:
                    maske_v[self.cj.sozluk[j]] = 0
                secim = int(torch.argmax(logit + maske_v))
            else:
                secim = int(torch.argmax(logit))
            log_olas.append(math.log(max(float(olas[secim]), 1e-9)))
            if secim == EOS:
                break
            if kisitli:
                durum.ilerle(self.cj.jetonlar[secim])
            cikti.append(secim)
        else:
            if kisitli:   # uzunluk sınırı: güvenli taraf
                return "reddet;", 0.0
        guven = math.exp(sum(log_olas) / max(1, len(log_olas)))
        guven = min(guven, math.exp(min(log_olas)) ** 0.25)   # en zayıf jeton da hesaba katılır
        return self.cj.coz(cikti[1:]), guven
