"""Birim testleri:  python -m pytest testler  (ya da: python testler/test_ucdil.py)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ucdil.gramer import TABLO, FIRST, FOLLOW
from ucdil.lexer import jetonlara_ayir, SozcukHatasi
from ucdil.parser import ayristir, SozdizimHatasi
from ucdil.donusturucu import donustur, DonusturmeHatasi
from ucdil.guvenlik import dogrula, AracDurumu


def hata_verir(f, tur):
    try:
        f()
    except tur:
        return True
    return False


def test_gramer_ll1():
    assert FOLLOW["komut_listesi"] == {"SON", "SAGPARANTEZ"}
    assert "ε" in FIRST["secimli_sayi"]
    assert TABLO["komut_listesi"]["SAGPARANTEZ"] == 2  # ε kuralı


def test_lexer():
    j = jetonlara_ayir("kalk 2.5; # yorum\ndon sag 90;")
    assert [t.tur for t in j] == ["KALK", "SAYI", "NV", "DON", "SAG", "SAYI", "NV", "SON"]
    assert hata_verir(lambda: jetonlara_ayir("uç 3;"), SozcukHatasi)
    assert hata_verir(lambda: jetonlara_ayir("kalk 3.;"), SozcukHatasi)


def test_parser():
    ast = ayristir("kalk; tekrarla 2 { git ileri 3; dön sol 45; }; in;")
    assert ast[0].argumanlar == {"irtifa": 3}
    assert ast[1].eylem == "tekrarla" and len(ast[1].govde) == 2
    for kotu in ["git 3;", "kalk 3", "dön ileri 90;", "tekrarla 2 { in; ", "; ;"]:
        assert hata_verir(lambda: ayristir(kotu), SozdizimHatasi), kotu


def test_donusturucu():
    j, m = donustur("kalk 4; tekrarla 3 { git sağ 2; }; yüksel 1;")
    assert len(j) == 5 and j[1] == {"eylem": "git", "yön": "sağ", "mesafe": 2}
    assert m[0]["komut"] == "MAV_CMD_NAV_TAKEOFF" and m[0]["param7"] == 4
    assert m[1]["y"] == 2 and m[-1]["z"] == -1        # NED: yukarı = -z
    assert hata_verir(lambda: donustur("tekrarla 10 { tekrarla 10 { in; }; };"), DonusturmeHatasi)


def test_guvenlik():
    yerde = AracDurumu()
    assert dogrula(donustur("kalk 3; git ileri 5; in;")[0], yerde).onay
    assert not dogrula(donustur("git ileri 5;")[0], yerde).onay              # kalkış yok
    assert not dogrula(donustur("kalk 3; git ileri 25;")[0], yerde).onay      # mesafe sınırı
    assert not dogrula(donustur("kalk 40;")[0], yerde).onay                   # irtifa sınırı
    assert not dogrula(donustur("kalk 3; tekrarla 3 { git ileri 20; };")[0], yerde).onay  # coğrafi sınır
    assert not dogrula(donustur("kalk 3;")[0], yerde, guven=0.3).onay         # düşük güven
    assert dogrula(donustur("kalk 3;")[0], yerde).onay_gerekli                # kritik komut


def test_kisitli_cozumleyici():
    from model.model import CikisJetonlastirici
    from model.cikarim import GramerDurumu
    cj = CikisJetonlastirici()
    g = GramerDurumu()
    assert "kalk" in g.izinli() and "ileri" not in g.izinli() and "<eos>" in g.izinli()
    for t in ["git", "ileri", "1", "2"]:
        g.ilerle(t)
    assert set("0123456789") <= g.izinli() and ";" in g.izinli() and "kalk" not in g.izinli()
    assert cj.coz(cj.kodla("git ileri 12.5;")) == "git ileri 12.5;"


if __name__ == "__main__":
    for ad, f in list(globals().items()):
        if ad.startswith("test_"):
            f()
            print("✓", ad)
