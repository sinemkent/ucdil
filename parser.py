"""
Tablo güdümlü LL(1) ayrıştırıcı (yığıtlı özdevinir / pushdown automaton).

Yığıtın tepesi X, sıradaki jeton a olmak üzere:
  - X uçbirimse ve X == a        → eşle, ilerle
  - X uçbirim olmayansa          → M[X][a] kuralını uygula (sağ tarafı ters it)
  - aksi hâlde                   → sözdizim hatası

Ayrıştırma ağacı kurulur, ardından ağaç soyut sözdizim ağacına (AST) indirgenir.
"""
from dataclasses import dataclass, field
from .gramer import KURALLAR, TABLO, BASLANGIC, EPS, SON, ucbirim_mi, ANAHTAR_SOZCUKLER, SEMBOLLER
from .lexer import jetonlara_ayir


class SozdizimHatasi(Exception):
    pass


@dataclass
class Dugum:
    sembol: str
    cocuklar: list = field(default_factory=list)
    jeton: object = None


def _okunur(tur):
    return ANAHTAR_SOZCUKLER.get(tur) or SEMBOLLER.get(tur) or tur


def ayristirma_agaci(jetonlar):
    kok = Dugum(BASLANGIC)
    yigit = [kok]
    i = 0
    while yigit:
        X = yigit.pop()
        a = jetonlar[i]
        if X.sembol == EPS:
            continue
        if ucbirim_mi(X.sembol):
            if X.sembol != a.tur:
                raise SozdizimHatasi(
                    f"{a.satir}:{a.sutun}: '{_okunur(X.sembol)}' bekleniyordu, "
                    f"'{a.deger or 'dosya sonu'}' bulundu")
            X.jeton = a
            i += 1
            continue
        kural_no = TABLO[X.sembol].get(a.tur)
        if kural_no is None:
            beklenen = ", ".join(sorted(_okunur(t) for t in TABLO[X.sembol]))
            raise SozdizimHatasi(
                f"{a.satir}:{a.sutun}: '{a.deger or 'dosya sonu'}' beklenmiyordu "
                f"(<{X.sembol}> için beklenen: {beklenen})")
        X.cocuklar = [Dugum(s) for s in KURALLAR[kural_no][1]]
        yigit.extend(reversed(X.cocuklar))
    return kok


# ---------------------------------------------------------------------------
# AST
# ---------------------------------------------------------------------------
@dataclass
class Komut:
    eylem: str                 # kalk, in, eve_dön, bekle, git, irtifa, dön, hız, tekrarla, onay, iptal, reddet
    argumanlar: dict = field(default_factory=dict)
    govde: list = field(default_factory=list)   # yalnızca tekrarla için
    satir: int = 0

    def __repr__(self):
        g = f" {{{self.govde}}}" if self.govde else ""
        return f"{self.eylem}{self.argumanlar or ''}{g}"


def _sayi(d):
    s = d.jeton.deger
    return float(s) if "." in s else int(s)


def _liste(d):
    """komut_listesi düğümünü düz komut listesine çevirir."""
    sonuc = []
    while d.cocuklar and d.cocuklar[0].sembol != EPS:
        sonuc.append(_komut(d.cocuklar[0]))
        d = d.cocuklar[2]
    return sonuc


def _komut(d):
    c = d.cocuklar
    bas = c[0].sembol
    satir = c[0].jeton.satir
    if bas == "KALK":
        arg = c[1].cocuklar[0]
        return Komut("kalk", {"irtifa": _sayi(arg) if arg.sembol == "SAYI" else 3}, satir=satir)
    if bas == "BEKLE":
        arg = c[1].cocuklar[0]
        return Komut("bekle", {"süre": _sayi(arg)} if arg.sembol == "SAYI" else {}, satir=satir)
    if bas == "IN":
        return Komut("in", satir=satir)
    if bas == "EVEDON":
        return Komut("eve_dön", satir=satir)
    if bas == "GIT":
        return Komut("git", {"yön": c[1].cocuklar[0].jeton.deger, "mesafe": _sayi(c[2])}, satir=satir)
    if bas in ("YUKSEL", "ALCAL"):
        isaret = 1 if bas == "YUKSEL" else -1
        return Komut("irtifa", {"değişim": isaret * _sayi(c[1])}, satir=satir)
    if bas == "DON":
        return Komut("dön", {"yön": c[1].cocuklar[0].jeton.deger, "açı": _sayi(c[2])}, satir=satir)
    if bas == "HIZ":
        return Komut("hız", {"değer": _sayi(c[1])}, satir=satir)
    if bas == "TEKRARLA":
        return Komut("tekrarla", {"kez": _sayi(c[1])}, govde=_liste(c[3]), satir=satir)
    return Komut({"ONAYLA": "onay", "IPTAL": "iptal", "REDDET": "reddet"}[bas], satir=satir)


def ayristir(kaynak: str):
    """UçDil kaynak kodu → komut listesi (AST)."""
    agac = ayristirma_agaci(jetonlara_ayir(kaynak))
    return _liste(agac.cocuklar[0])


def agaci_yazdir(d, girinti=0):
    """Ayrıştırma ağacını metin olarak döndürür (rapor/sunum için)."""
    etiket = d.sembol if not d.jeton else f"{d.sembol} '{d.jeton.deger}'"
    satirlar = ["  " * girinti + etiket]
    for c in d.cocuklar:
        satirlar.append(agaci_yazdir(c, girinti + 1))
    return "\n".join(satirlar)
