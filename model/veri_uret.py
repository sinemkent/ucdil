"""
Türkçe doğal dil cümlesi → UçDil programı veri kümesi üreticisi.

İki düzey söyleyiş vardır:
  temel : ön eğitim (pre-training) verisi — düzgün, kalıplı cümleler
  geniş : fine-tuning verisi — ek söyleyişler, eklemeli biçimler ("ikiye", "metrelik",
          "kalkıp"), dolgu sözcükleri ve Whisper benzeri tanıma hataları

Türkçenin sondan eklemeli yapısı ve serbest sözcük sırası bilinçli olarak üretilir:
  "beş metre", "beş metreye", "beş metrelik", "hızı beşe çıkar", "5'e"
"""
import random
import json
import sys

BIRLER = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
ONLAR = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]
YONELME_EKI = {"sıfır": "a", "bir": "e", "iki": "ye", "üç": "e", "dört": "e", "beş": "e",
               "altı": "ya", "yedi": "ye", "sekiz": "e", "dokuz": "a", "on": "a",
               "yirmi": "ye", "otuz": "a", "kırk": "a", "elli": "ye", "altmış": "a",
               "yetmiş": "e", "seksen": "e", "doksan": "a", "yüz": "e"}
GOVDE_DEGISIMI = {"dört": "dörd"}   # ünsüz yumuşaması: dört → dörde


def yaziyla(n: int) -> str:
    if n == 0:
        return "sıfır"
    parcalar = []
    if n >= 100:
        y = n // 100
        parcalar.append("yüz" if y == 1 else f"{BIRLER[y]} yüz")
        n %= 100
    if n >= 10:
        parcalar.append(ONLAR[n // 10])
        n %= 10
    if n:
        parcalar.append(BIRLER[n])
    return " ".join(parcalar)


def yonelme(n: int, rakamla: bool) -> str:
    """n'nin yönelme hâli: 'ikiye', 'dörde', '2'ye', '4'e'."""
    son = yaziyla(n).split()[-1]
    ek = YONELME_EKI[son]
    if rakamla:
        return f"{n}'{ek}"
    s = yaziyla(n)
    return s[: -len(son)] + GOVDE_DEGISIMI.get(son, son) + ek


class Sayi:
    """Bir sayının cümlede kullanılacak tüm biçimleri."""

    def __init__(self, deger, rakamla: bool, bucuk=False):
        self.deger = deger + (0.5 if bucuk else 0)
        self.dsl = (f"{deger}.5" if bucuk else str(deger))
        if bucuk:
            self.n = f"{deger},5" if rakamla else f"{yaziyla(deger)} buçuk"
            self.nd = self.n + ("'e" if rakamla else "a")
        else:
            self.n = str(deger) if rakamla else yaziyla(deger)
            self.nd = yonelme(deger, rakamla)

    def bicimler(self, birim=None):
        b = {"n": self.n, "nd": self.nd}
        if birim:
            b.update({"m": f"{self.n} {birim}", "my": f"{self.n} {birim}{'ye' if birim == 'metre' else 'ye'}",
                      "mlik": f"{self.n} {birim}lik"})
        return b


def sayi(lo, hi, bucuk_olasilik=0.0):
    return Sayi(random.randint(lo, hi), random.random() < 0.35,
                bucuk=random.random() < bucuk_olasilik)


def sec(liste, genis):
    """(şablon, düzey) listesinden düzeye uygun seçim."""
    uygun = [s for s, d in liste if genis or d == "t"]
    return random.choice(uygun)


# ---------------------------------------------------------------------------
# Komut birimleri: her biri (son_hal, zarf_fiil_hal | None, dsl) döndürür
# ---------------------------------------------------------------------------
def b_kalk(g):
    if random.random() < 0.4:
        s = sec([("kalk", "t"), ("havalan", "t"), ("kalkış yap", "t"), ("uçuşa başla", "g"),
                 ("havaya kalk", "g"), ("kalkışa geç", "g")], g)
        zf = {"kalk": "kalkıp", "havalan": "havalanıp", "kalkış yap": "kalkış yapıp"}.get(s)
        return s, zf, "kalk;"
    n = sayi(1, 35, 0.05)
    b = n.bicimler("metre")
    s = sec([("{my} kalk", "t"), ("{my} yüksel ve kalk", "g"), ("kalk {my}", "t"),
             ("{m} yüksekliğe kalk", "t"), ("{m} irtifaya kalk", "g"), ("{my} havalan", "t"),
             ("{m} yükseğe kalk", "g"), ("kalkış yap {m}", "g"), ("{my} kadar kalk", "g")], g).format(**b)
    zf = s[:-4] + "kalkıp" if s.endswith(" kalk") else None
    return s, zf, f"kalk {n.dsl};"


def b_in(g):
    s = sec([("in", "t"), ("iniş yap", "t"), ("yere in", "t"), ("aşağı in", "g"), ("inişe geç", "g"),
             ("yere kon", "g"), ("güvenli iniş yap", "g"), ("yere indir", "g")], g)
    return s, None, "in;"


def b_eve(g):
    s = sec([("eve dön", "t"), ("başlangıca dön", "t"), ("kalkış noktasına dön", "t"),
             ("üsse dön", "g"), ("geldiğin yere dön", "g"), ("eve geri dön", "g"),
             ("başlangıç noktasına geri dön", "g"), ("eve git", "g")], g)
    return s, None, "eve_dön;"


def b_bekle(g):
    if random.random() < 0.5:
        s = sec([("dur", "t"), ("bekle", "t"), ("olduğun yerde bekle", "t"), ("havada asılı kal", "g"),
                 ("sabit kal", "g"), ("olduğun yerde dur", "g"), ("konumunu koru", "g")], g)
        zf = {"bekle": "bekleyip", "dur": "durup", "olduğun yerde bekle": "olduğun yerde bekleyip"}.get(s)
        return s, zf, "bekle;"
    n = sayi(1, 70)
    b = n.bicimler("saniye")
    s = sec([("{m} bekle", "t"), ("{m} dur", "t"), ("{m} boyunca bekle", "g"),
             ("{mlik} bekle", "g"), ("bekle {m}", "g"), ("{m} olduğun yerde kal", "g")], g).format(**b)
    zf = s[:-5] + "bekleyip" if s.endswith(" bekle") else None
    return s, zf, f"bekle {n.dsl};"


YONLER = {
    "ileri": {"t": ["ileri", "ileriye", "öne"], "g": ["öne doğru", "ileri doğru", "önüne"],
              "fiil_t": ["git", "ilerle", "uç"], "fiil_g": ["hareket et", "gel", "kay", "süzül"]},
    "geri": {"t": ["geri", "geriye"], "g": ["arkaya", "geriye doğru", "arkaya doğru"],
             "fiil_t": ["git", "gel", "çekil"], "fiil_g": ["kay", "hareket et", "uç"]},
    "sol": {"t": ["sola", "sol tarafa"], "g": ["soluna", "sola doğru", "sol yana"],
            "fiil_t": ["git", "kay"], "fiil_g": ["hareket et", "uç", "ilerle", "süzül"]},
    "sağ": {"t": ["sağa", "sağ tarafa"], "g": ["sağına", "sağa doğru", "sağ yana"],
            "fiil_t": ["git", "kay"], "fiil_g": ["hareket et", "uç", "ilerle", "süzül"]},
}
ZARF_FIIL = {"git": "gidip", "ilerle": "ilerleyip", "uç": "uçup", "gel": "gelip", "çekil": "çekilip",
             "kay": "kayıp", "hareket et": "hareket edip", "süzül": "süzülüp"}


def b_git(g):
    yon = random.choice(list(YONLER))
    Y = YONLER[yon]
    yon_s = random.choice(Y["t"] + (Y["g"] if g else []))
    fiil = random.choice(Y["fiil_t"] + (Y["fiil_g"] if g else []))
    n = sayi(1, 60, 0.06)
    b = n.bicimler("metre")
    sablon = sec([("{m} {y} {f}", "t"), ("{y} {m} {f}", "t"), ("{m} kadar {y} {f}", "g"),
                  ("{y} doğru {m} {f}", "g"), ("{f} {y} {m}", "g"), ("{y} {m} daha {f}", "g")], g)
    s = sablon.format(y=yon_s, f=fiil, **b).replace("doğru doğru", "doğru")
    zf = s[: -len(fiil)] + ZARF_FIIL[fiil] if s.endswith(fiil) else None
    return s, zf, f"git {yon} {n.dsl};"


def b_irtifa(g):
    yukari = random.random() < 0.5
    n = sayi(1, 25, 0.08)
    b = n.bicimler("metre")
    if yukari:
        s = sec([("{m} yüksel", "t"), ("{m} yukarı çık", "t"), ("{m} daha yüksel", "t"),
                 ("irtifayı {m} artır", "g"), ("yukarı {m} çık", "g"), ("{m} yukarı", "g"),
                 ("{m} irtifa kazan", "g"), ("{m} tırman", "g")], g).format(**b)
        zf = s[:-6] + "yükselip" if s.endswith("yüksel") else None
        return s, zf, f"yüksel {n.dsl};"
    s = sec([("{m} alçal", "t"), ("{m} aşağı in", "t"), ("{m} daha alçal", "t"),
             ("irtifayı {m} azalt", "g"), ("aşağı {m} in", "g"), ("{m} aşağı", "g"),
             ("{m} irtifa kaybet", "g"), ("{m} aşağı süzül", "g")], g).format(**b)
    zf = s[:-5] + "alçalıp" if s.endswith("alçal") else None
    return s, zf, f"alçal {n.dsl};"


def b_don(g):
    r = random.random()
    if r < 0.12:
        s = sec([("arkanı dön", "t"), ("geriye doğru dön", "g"), ("yüzünü arkaya çevir", "g")], g)
        return s, ("arkanı dönüp" if s == "arkanı dön" else None), "dön sağ 180;"
    if r < 0.17 and g:
        return random.choice(["kendi etrafında bir tur dön", "tam tur dön", "olduğun yerde bir tur at"]), None, "dön sağ 360;"
    yon = random.choice(["sağ", "sol"])
    yon_s = random.choice([yon + "a", yon + " tarafa"] + ([yon + "ına", yon + "a doğru"] if g else []))
    fiil = random.choice(["dön"] + (["çevril", "dönüş yap"] if g else []))
    if r < 0.4:
        s = f"{yon_s} {fiil}"
        return s, (s[:-3] + "dönüp" if fiil == "dön" else None), f"dön {yon} 90;"
    aci = random.choice(list(range(10, 361, 5)) + [90, 90, 90, 45, 45, 180, 180, 30, 60, 270])
    n = Sayi(aci, random.random() < 0.35)
    b = n.bicimler("derece")
    s = sec([("{m} {y} {f}", "t"), ("{y} {m} {f}", "t"), ("{y} doğru {m} {f}", "g"),
             ("{m} kadar {y} {f}", "g"), ("{f} {y} {m}", "g")], g).format(y=yon_s, f=fiil, **b)
    s = s.replace("doğru doğru", "doğru")
    zf = s[:-3] + "dönüp" if s.endswith(" dön") else None
    return s, zf, f"dön {yon} {aci};"


def b_hiz(g):
    r = random.random()
    if r < 0.2:
        return sec([("yavaşla", "t"), ("yavaş git", "g"), ("hızını düşür", "g"), ("biraz yavaşla", "g")], g), None, "hız 1;"
    if r < 0.3:
        return sec([("hızlan", "t"), ("hızını artır", "g"), ("daha hızlı git", "g"), ("biraz hızlan", "g")], g), None, "hız 5;"
    n = sayi(1, 12, 0.08)
    b = n.bicimler("metre")
    s = sec([("hızı saniyede {m} yap", "t"), ("hızını {n} yap", "t"), ("hızı {n} metre bölü saniye yap", "t"),
             ("hızı {nd} çıkar", "g"), ("hızı {nd} düşür", "g"), ("hızı {nd} ayarla", "g"),
             ("saniyede {m} hızla uç", "g"), ("hız {n} olsun", "g"), ("hızını saniyede {m} olarak ayarla", "g")],
            g).format(**b)
    return s, None, f"hız {n.dsl};"


def b_onay(g):
    return sec([("onayla", "t"), ("onaylıyorum", "t"), ("evet onayla", "g"), ("tamam onaylıyorum", "g"),
                ("evet", "g"), ("onay veriyorum", "g")], g), None, "onayla;"


def b_iptal(g):
    return sec([("iptal", "t"), ("iptal et", "t"), ("vazgeç", "g"), ("hayır", "g"), ("boş ver", "g"),
                ("komutu iptal et", "g")], g), None, "iptal;"


def b_tekrar(g):
    r = random.random()
    kez = random.randint(2, 6)
    k = Sayi(kez, random.random() < 0.3)
    kez_s = f"{k.n} {random.choice(['kez', 'kere', 'defa'])}"
    if r < 0.35:
        n = sayi(1, 15)
        b = n.bicimler("metre")
        sekil = random.choice(["kare", "üçgen"])
        aci, kenar = (90, 4) if sekil == "kare" else (120, 3)
        yon = random.choice(["sağ", "sol"])
        s = sec([("kenarı {m} olan bir %s çiz" % sekil, "t"), ("{mlik} bir %s çiz" % sekil, "t"),
                 ("{m} kenarlı %s çiz" % sekil, "g"), ("%s şeklinde uç kenar {m}" % sekil, "g")], g).format(**b)
        if yon == "sol":
            s += random.choice([" sola dönerek", " soldan"])
        return s, None, f"tekrarla {kenar} {{ git ileri {n.dsl}; dön {yon} {aci}; }};"
    # genel tekrar: "üç kez <komut>" / "<komut> üç kez"
    ic = [random.choice([b_git, b_irtifa, b_don])(g)]
    if random.random() < 0.4:
        ic.append(random.choice([b_git, b_don])(g))
    if len(ic) == 1:
        s = sec([(f"{kez_s} {ic[0][0]}", "t"), (f"{ic[0][0]} {kez_s}", "g"),
                 (f"{kez_s} tekrarla {ic[0][0]}", "g")], g)
    else:
        bag = ic[0][1] + " " if ic[0][1] else ic[0][0] + " ve "
        s = sec([(f"{kez_s} {bag}{ic[1][0]}", "t"), (f"{kez_s} şunu yap {ic[0][0]} sonra {ic[1][0]}", "g"),
                 (f"{bag}{ic[1][0]} bunu {kez_s} tekrarla", "g")], g)
    govde = " ".join(d for _, _, d in ic)
    return s, None, f"tekrarla {kez} {{ {govde} }};"


BIRIMLER = [(b_kalk, 10), (b_in, 7), (b_eve, 5), (b_bekle, 7), (b_git, 22), (b_irtifa, 12),
            (b_don, 12), (b_hiz, 7), (b_onay, 3), (b_iptal, 3), (b_tekrar, 7)]
TEK_BASINA = {b_onay, b_iptal}

# ---------------------------------------------------------------------------
# Komut olmayan cümleler → "reddet;"
# ---------------------------------------------------------------------------
SOHBET = [
    "bugün hava çok güzel", "yemek ne zaman gelecek", "nasılsın", "merhaba", "bu drone kaç para",
    "dün akşam maç izledim", "saat kaç", "teşekkür ederim", "ben biraz yoruldum", "kahve içelim mi",
    "sınav ne zaman", "bunu nereden aldın", "çok güzel uçuyor", "rüzgar biraz sert", "pil ne durumda",
    "kaç metredeyiz", "kamerayı aç", "fotoğraf çek", "video kaydına başla", "motorları kapat",
    "motoru çalıştır", "motorları durdur", "takla at", "diğer drone'a bağlan", "müzik aç",
    "bugün iki metre yürüdüm", "üç kere aradım açmadın", "sağ olun", "sola bakma", "eve gidince ararım",
    "ileride bir kafe var", "yarın saat beşte buluşalım", "hocam bu proje ne zaman teslim",
    "beş dakika sonra geliyorum", "şarjım bitti", "kimse yok mu", "bir şey sormak istiyorum",
    "drone mu bu", "çok yükseğe çıkmasın", "bence sola gitmeli miydi", "hangi tarafa gidiyor",
    "ne kadar yüksekte", "yüz metre ötede", "on derece hava var", "kalkmam lazım", "inmek istiyorum otobüsten",
    "güzel bir gün", "tamam mı", "anlamadım", "bir dakika", "şey", "eee",
]
FIRLATMA_SOZCUKLERI = "araba masa kitap kalem okul ev yol deniz kedi köpek elma su çay telefon bilgisayar".split()


def reddet_cumlesi(g):
    r = random.random()
    if r < 0.55:
        return random.choice(SOHBET)
    if r < 0.8:  # eksik komut parçaları: yalnız sayı+birim ya da yalnız yön
        n = sayi(1, 30)
        return random.choice([f"{n.n} metre", f"{n.n} derece", f"{n.n} metre ileri", "sola", "sağa doğru",
                              "ileri", f"{n.n}", "yukarı", "biraz", f"{n.n} saniye", "hız", "metre"])
    return " ".join(random.choices(FIRLATMA_SOZCUKLERI, k=random.randint(1, 5)))


# ---------------------------------------------------------------------------
# Cümle birleştirme
# ---------------------------------------------------------------------------
BAGLACLAR_T = [" sonra ", " ardından ", " ve ", " daha sonra ", ", "]
BAGLACLAR_G = [" ve sonra ", " sonrasında ", " ondan sonra ", " akabinde ", ". "]
DOLGU_BAS = ["lütfen ", "hadi ", "şimdi ", "drone ", "tamam ", "şimdi lütfen ", "evet "]
DOLGU_SON = [" lütfen", " hemen", " hadi", " şimdi"]


def birim_sec():
    f, w = zip(*BIRIMLER)
    return random.choices(f, weights=w)[0]


def ornek(genis=False, reddet_olasilik=0.12):
    if random.random() < reddet_olasilik:
        s = reddet_cumlesi(genis)
        return s, "reddet;"
    adet = random.choices([1, 2, 3, 4], weights=[55, 28, 12, 5])[0]
    birimler = []
    while len(birimler) < adet:
        f = birim_sec()
        if f in TEK_BASINA and (adet > 1):
            continue
        birimler.append(f(genis))
    parcalar, dsl = [], []
    for i, (son, zf, d) in enumerate(birimler):
        if i < len(birimler) - 1 and genis and zf and random.random() < 0.4:
            parcalar.append(zf + " ")       # "kalkıp iki metre ileri git"
        else:
            parcalar.append(son)
            if i < len(birimler) - 1:
                parcalar.append(random.choice(BAGLACLAR_T + (BAGLACLAR_G if genis else [])))
        dsl.append(d)
    s = "".join(parcalar)
    if genis and random.random() < 0.25:
        s = random.choice(DOLGU_BAS) + s
    if genis and random.random() < 0.12:
        s = s + random.choice(DOLGU_SON)
    return s, " ".join(dsl)


# ---------------------------------------------------------------------------
# Whisper benzeri tanıma hataları (fine-tuning için)
# ---------------------------------------------------------------------------
TR_ASCII = str.maketrans("çğıöşü", "cgiosu")
BENZER = {"e": "a", "a": "e", "ı": "i", "i": "ı", "k": "g", "g": "k", "t": "d", "d": "t",
          "p": "b", "b": "p", "s": "z", "z": "s", "ü": "u", "ö": "o", "ç": "c", "ş": "s"}


def gurultu_ekle(s: str) -> str:
    if random.random() < 0.25:
        s = s.translate(TR_ASCII)
    if random.random() < 0.35:
        k = list(s)
        for i in range(len(k)):
            if k[i] == " " or random.random() > 0.03:
                continue
            r = random.random()
            if r < 0.35:
                k[i] = ""
            elif r < 0.55:
                k[i] = k[i] * 2
            else:
                k[i] = BENZER.get(k[i], k[i])
        s = "".join(k)
    if random.random() < 0.12:
        sozler = s.split(" ")
        if len(sozler) > 2:
            i = random.randrange(len(sozler) - 1)
            sozler[i:i + 2] = [sozler[i] + sozler[i + 1]]
            s = " ".join(sozler)
    if random.random() < 0.1:
        sozler = s.split(" ")
        i = random.randrange(len(sozler))
        sozler.insert(i, random.choice(["ııı", "şey", "eee", "hmm"]))
        s = " ".join(sozler)
    if random.random() < 0.3:
        s = s[:1].upper() + s[1:] + random.choice([".", "!", "", "..."])
    return s


def kume_uret(adet, genis, gurultu_olasilik=0.0, tohum=0):
    random.seed(tohum)
    veri = []
    for _ in range(adet):
        s, d = ornek(genis)
        if random.random() < gurultu_olasilik:
            s = gurultu_ekle(s)
        veri.append((s, d))
    return veri


if __name__ == "__main__":
    genis = "--genis" in sys.argv
    random.seed(1)
    for _ in range(25):
        s, d = ornek(genis)
        if genis and random.random() < 0.5:
            s = gurultu_ekle(s)
        print(f"{s:70} → {d}")
