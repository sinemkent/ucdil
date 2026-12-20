"""
UçDil sözcük çözümleyicisi (lexer) — açık geçiş tablolu bir DFA.

Durumlar:
  q0  başlangıç
  qK  sözcük (harf / '_' dizisi)         → kabul: ANAHTAR veya hata
  qS  tam sayı kısmı                       → kabul: SAYI
  qN  '.' okundu, ondalık bekleniyor       → kabul değil
  qO  ondalık kısım                        → kabul: SAYI
  qY  tek karakterli sembol (; { })        → kabul
  qC  yorum ('#' satır sonuna kadar)

En uzun eşleşme (maximal munch) kuralı uygulanır.
"""
from dataclasses import dataclass
from .gramer import ANAHTAR_SOZCUKLER, SEMBOLLER, SON

HARFLER = set("abcçdefgğhıijklmnoöprsştuüvyzqwx_")
RAKAMLAR = set("0123456789")

# Türkçe karakter yazamayanlar için ASCII eşdeğerleri de kabul edilir.
ASCII_ESDEGER = {"eve_don": "eve_dön", "yuksel": "yüksel", "alcal": "alçal",
                 "don": "dön", "hiz": "hız", "sag": "sağ"}
SOZCUKTEN_TUR = {v: k for k, v in ANAHTAR_SOZCUKLER.items()}
SEMBOLDEN_TUR = {v: k for k, v in SEMBOLLER.items()}


def karakter_sinifi(c):
    if c in HARFLER:
        return "harf"
    if c in RAKAMLAR:
        return "rakam"
    if c == ".":
        return "nokta"
    if c in SEMBOLDEN_TUR:
        return "sembol"
    if c in " \t\r\n":
        return "bosluk"
    if c == "#":
        return "yorum"
    return "diger"


# δ(durum, sınıf) → yeni durum
GECIS = {
    ("q0", "harf"): "qK", ("q0", "rakam"): "qS", ("q0", "sembol"): "qY",
    ("qK", "harf"): "qK", ("qK", "rakam"): "qK",
    ("qS", "rakam"): "qS", ("qS", "nokta"): "qN",
    ("qN", "rakam"): "qO",
    ("qO", "rakam"): "qO",
}
KABUL = {"qK", "qS", "qO", "qY"}


@dataclass
class Jeton:
    tur: str
    deger: str
    satir: int
    sutun: int

    def __repr__(self):
        return f"{self.tur}({self.deger!r})"


class SozcukHatasi(Exception):
    pass


def jetonlara_ayir(kaynak: str):
    kaynak = kaynak.replace("İ", "i").replace("I", "ı").lower()
    jetonlar, i, satir, sutun = [], 0, 1, 1
    n = len(kaynak)
    while i < n:
        c = kaynak[i]
        sinif = karakter_sinifi(c)
        if sinif == "bosluk":
            if c == "\n":
                satir, sutun = satir + 1, 1
            else:
                sutun += 1
            i += 1
            continue
        if sinif == "yorum":
            while i < n and kaynak[i] != "\n":
                i += 1
            continue
        # DFA'yı en uzun eşleşmeye kadar çalıştır
        durum, j, son_kabul = "q0", i, None
        while j < n:
            yeni = GECIS.get((durum, karakter_sinifi(kaynak[j])))
            if yeni is None:
                break
            durum, j = yeni, j + 1
            if durum in KABUL:
                son_kabul = (durum, j)
            if durum == "qY":
                break
        if son_kabul is None:
            raise SozcukHatasi(f"{satir}:{sutun}: beklenmeyen karakter {c!r}")
        durum, j = son_kabul
        lexem = kaynak[i:j]
        if durum == "qK":
            lexem = ASCII_ESDEGER.get(lexem, lexem)
            if lexem not in SOZCUKTEN_TUR:
                raise SozcukHatasi(f"{satir}:{sutun}: bilinmeyen sözcük {lexem!r}")
            jetonlar.append(Jeton(SOZCUKTEN_TUR[lexem], lexem, satir, sutun))
        elif durum in ("qS", "qO"):
            jetonlar.append(Jeton("SAYI", lexem, satir, sutun))
        else:
            jetonlar.append(Jeton(SEMBOLDEN_TUR[lexem], lexem, satir, sutun))
        sutun += j - i
        i = j
    jetonlar.append(Jeton(SON, "", satir, sutun))
    return jetonlar
