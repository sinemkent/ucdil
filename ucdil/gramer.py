"""
UçDil — Türkçe İHA komut dilinin bağlamdan bağımsız grameri (CFG).

Gramer G = (V, Σ, P, S) burada tanımlanır; FIRST ve FOLLOW kümeleri ile
LL(1) ayrıştırma tablosu bu tanımdan OTOMATİK hesaplanır. Böylece gramer
değiştiğinde parser ve modelin kısıtlı çözümleyicisi de kendiliğinden güncellenir.

Gösterim:
  - Büyük harfli adlar  : uçbirim (terminal) — lexer'ın ürettiği jeton türleri
  - küçük harfli adlar  : uçbirim olmayan (nonterminal)
  - EPS                 : boş dizge (ε)
"""

EPS = "ε"
SON = "SON"  # giriş sonu ($)

# ---------------------------------------------------------------------------
# Uçbirimler (Σ). Sağdaki değer, kaynak koddaki biçimidir.
# ---------------------------------------------------------------------------
ANAHTAR_SOZCUKLER = {
    "KALK": "kalk",
    "IN": "in",
    "EVEDON": "eve_dön",
    "BEKLE": "bekle",
    "GIT": "git",
    "YUKSEL": "yüksel",
    "ALCAL": "alçal",
    "DON": "dön",
    "HIZ": "hız",
    "TEKRARLA": "tekrarla",
    "ONAYLA": "onayla",
    "IPTAL": "iptal",
    "REDDET": "reddet",
    "ILERI": "ileri",
    "GERI": "geri",
    "SOL": "sol",
    "SAG": "sağ",
}
SEMBOLLER = {"NV": ";", "SOLPARANTEZ": "{", "SAGPARANTEZ": "}"}
UCBIRIMLER = list(ANAHTAR_SOZCUKLER) + list(SEMBOLLER) + ["SAYI", SON]

# ---------------------------------------------------------------------------
# Üretim kuralları (P). Başlangıç sembolü: program
# ---------------------------------------------------------------------------
KURALLAR = [
    ("program",       ["komut_listesi", SON]),

    ("komut_listesi", ["komut", "NV", "komut_listesi"]),
    ("komut_listesi", [EPS]),

    ("komut", ["KALK", "secimli_sayi"]),
    ("komut", ["IN"]),
    ("komut", ["EVEDON"]),
    ("komut", ["BEKLE", "secimli_sayi"]),
    ("komut", ["GIT", "yon", "SAYI"]),
    ("komut", ["YUKSEL", "SAYI"]),
    ("komut", ["ALCAL", "SAYI"]),
    ("komut", ["DON", "donus_yonu", "SAYI"]),
    ("komut", ["HIZ", "SAYI"]),
    ("komut", ["TEKRARLA", "SAYI", "SOLPARANTEZ", "komut_listesi", "SAGPARANTEZ"]),
    ("komut", ["ONAYLA"]),
    ("komut", ["IPTAL"]),
    ("komut", ["REDDET"]),

    ("secimli_sayi", ["SAYI"]),
    ("secimli_sayi", [EPS]),

    ("yon", ["ILERI"]),
    ("yon", ["GERI"]),
    ("yon", ["SOL"]),
    ("yon", ["SAG"]),

    ("donus_yonu", ["SOL"]),
    ("donus_yonu", ["SAG"]),
]
BASLANGIC = "program"

UCBIRIM_OLMAYANLAR = sorted({sol for sol, _ in KURALLAR})


def ucbirim_mi(sembol: str) -> bool:
    return sembol in UCBIRIMLER


# ---------------------------------------------------------------------------
# FIRST ve FOLLOW kümeleri — sabit nokta (fixed-point) yinelemesiyle
# ---------------------------------------------------------------------------
def first_kumeleri():
    first = {A: set() for A in UCBIRIM_OLMAYANLAR}
    degisti = True
    while degisti:
        degisti = False
        for sol, sag in KURALLAR:
            onceki = len(first[sol])
            first[sol] |= dizi_first(sag, first)
            if len(first[sol]) != onceki:
                degisti = True
    return first


def dizi_first(dizi, first):
    """Bir sembol dizisinin FIRST kümesi (ε içerebilir)."""
    sonuc = set()
    for X in dizi:
        if X == EPS:
            continue
        if ucbirim_mi(X):
            sonuc.add(X)
            return sonuc
        sonuc |= first[X] - {EPS}
        if EPS not in first[X]:
            return sonuc
    sonuc.add(EPS)
    return sonuc


def follow_kumeleri(first):
    follow = {A: set() for A in UCBIRIM_OLMAYANLAR}
    degisti = True
    while degisti:
        degisti = False
        for sol, sag in KURALLAR:
            for i, B in enumerate(sag):
                if B == EPS or ucbirim_mi(B):
                    continue
                onceki = len(follow[B])
                kalan = dizi_first(sag[i + 1:], first)
                follow[B] |= kalan - {EPS}
                if EPS in kalan:
                    follow[B] |= follow[sol]
                if len(follow[B]) != onceki:
                    degisti = True
    return follow


class LL1CakismaHatasi(Exception):
    pass


def ll1_tablosu():
    """M[A][a] = kural indeksi. Çakışma varsa gramer LL(1) değildir → hata."""
    first = first_kumeleri()
    follow = follow_kumeleri(first)
    tablo = {A: {} for A in UCBIRIM_OLMAYANLAR}
    for i, (sol, sag) in enumerate(KURALLAR):
        f = dizi_first(sag, first)
        hedefler = (f - {EPS}) | (follow[sol] if EPS in f else set())
        for a in hedefler:
            if a in tablo[sol]:
                raise LL1CakismaHatasi(
                    f"Çakışma: M[{sol}][{a}] = {tablo[sol][a]} ve {i}")
            tablo[sol][a] = i
    return tablo, first, follow


TABLO, FIRST, FOLLOW = ll1_tablosu()


def gramer_metni() -> str:
    """Grameri BNF biçiminde yazdırır (rapor için)."""
    satirlar, son_sol = [], None
    for sol, sag in KURALLAR:
        sag_metin = " ".join(
            f'"{ANAHTAR_SOZCUKLER.get(s) or SEMBOLLER.get(s)}"'
            if (s in ANAHTAR_SOZCUKLER or s in SEMBOLLER) else s for s in sag)
        if sol == son_sol:
            satirlar.append(f"{'':16}| {sag_metin}")
        else:
            satirlar.append(f"<{sol}>".ljust(16) + f"::= {sag_metin}")
        son_sol = sol
    satirlar.append('SAYI'.ljust(16) + "::= [0-9]+ ( '.' [0-9]+ )?      (lexer DFA'sı)")
    return "\n".join(satirlar)


if __name__ == "__main__":
    print(gramer_metni())
    print("\nFIRST:")
    for A in UCBIRIM_OLMAYANLAR:
        print(f"  {A:15} {sorted(FIRST[A])}")
    print("\nFOLLOW:")
    for A in UCBIRIM_OLMAYANLAR:
        print(f"  {A:15} {sorted(FOLLOW[A])}")
    print("\nGramer LL(1): çakışma yok, tablo", sum(len(v) for v in TABLO.values()), "hücre")
