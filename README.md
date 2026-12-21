# UçDil — Türkçe Sesli Komutla İHA Kontrolü

Formal Diller ve Otomata Teorisi ek puan projesi — **Sinem Kent (25290179)**, Ankara Üniversitesi Yapay Zekâ ve Veri Mühendisliği.

**Ayrıntılı rapor: [RAPOR.md](RAPOR.md)**

Türkçe konuş → sıfırdan eğitilmiş 0,6 MB'lık dil modeli, CFG ile tanımlanan **UçDil** koduna çevirsin → kod ayrıştırılıp güvenlik denetiminden geçsin → drone uçsun.

![Demo uçuşu](docs/demo_ucus.gif)

```
🎤 kenarı dört metre olan bir kare çiz
   UçDil  : tekrarla 4 { git ileri 4; dön sağ 90; };   (güven 0.97)
🎤 elli metre ileri git
   UçDil  : git ileri 50;
🔊 Uygulanmadı: 1. komut (git): tek seferde en fazla 20.0 m gidilebilir
```

```
 🎤 ses ─▶ Whisper tiny ─▶ "üç metreye kalk sonra kare çiz"
                              │
                              ▼  MiniÇevirmen (sıfırdan eğitilmiş transformer, 290 bin parametre, 0.6 MB)
                              │  + GRAMER KISITLI ÇÖZÜMLEME (LL(1) PDA + sayı DFA'sı)
                              ▼
            UçDil kodu:  kalk 3; tekrarla 4 { git ileri 3; dön sağ 90; };
                              │
              DFA lexer ─▶ LL(1) parser ─▶ AST ─▶ dönüştürücü ─▶ JSON
                              │
                     güvenlik doğrulayıcısı (anlamsal çözümleme)
                              │
                     MAVLink (pymavlink) ─▶ ArduPilot SITL   (ya da yerleşik mini simülatör)
```

## Hoca notlarının karşılığı

| Not | Projede nerede |
|---|---|
| Sesle LLM'e komut, LLM drone'a komut | `ana.py ses` → Whisper → MiniÇevirmen → UçDil → MAVLink |
| Sesi kodlara çeviren bir kod | Ses → metin → **UçDil kaynak kodu** üretimi |
| Dil mekanizması / yeni bir dil | **UçDil**: Türkçe anahtar sözcüklü İHA komut dili |
| CFG ile yaratıyorsun | `ucdil/gramer.py` — G=(V,Σ,P,S); FIRST/FOLLOW ve LL(1) tablosu koddan otomatik hesaplanır |
| Converter | `ucdil/donusturucu.py` — UçDil → JSON → MAVLink mesajları |
| Sıfırdan küçük LLM (~1 MB) | `model/model.py` — dikkat katmanı dahil elle yazılmış transformer: 289.600 parametre = 1,16 MB (float32), 0,61 MB (float16) |
| Fine-tuning | `model/egit.py` — 1) sıfırdan ön eğitim, 2) ince ayar (yeni söyleyişler + tanıma hataları + kendi verileriniz) |
| Kodlar Türkçe | Dilin anahtar sözcükleri, değişken/fonksiyon adları, hata mesajları Türkçe |

## UçDil dili

```
kalk 3;                      # 3 m'ye kalk (sayı yoksa 3 m)
git ileri 2;                 # ileri | geri | sol | sağ, metre
yüksel 1.5;   alçal 2;       # irtifa değişimi
dön sağ 90;                  # sol | sağ, derece
hız 2;                       # m/s
bekle 5;   bekle;            # saniye (sayı yoksa süresiz)
eve_dön;   in;
tekrarla 4 { git ileri 3; dön sağ 90; };   # iç içe döngü
onayla;  iptal;  reddet;     # sistem içi
```
Türkçe karakter yazamayanlar için `don sag 90;`, `yuksel 2;` gibi ASCII biçimler de kabul edilir.

### Gramer (BNF) — `python -m ucdil.gramer` tümünü, FIRST/FOLLOW kümeleriyle yazdırır

```
<program>       ::= komut_listesi SON
<komut_listesi> ::= komut ";" komut_listesi | ε
<komut>         ::= "kalk" secimli_sayi | "in" | "eve_dön" | "bekle" secimli_sayi
                  | "git" yon SAYI | "yüksel" SAYI | "alçal" SAYI | "dön" donus_yonu SAYI
                  | "hız" SAYI | "tekrarla" SAYI "{" komut_listesi "}"
                  | "onayla" | "iptal" | "reddet"
<secimli_sayi>  ::= SAYI | ε
<yon>           ::= "ileri" | "geri" | "sol" | "sağ"
<donus_yonu>    ::= "sol" | "sağ"
SAYI            ::= [0-9]+ ( '.' [0-9]+ )?
```

### Otomata teorisi bağlantıları (sunumda anlatılacaklar)

1. **Sözcük düzeyi = düzenli dil (Tip 3).** `ucdil/lexer.py` açık geçiş tablolu bir DFA'dır (q0, qK, qS, qN, qO, qY), en uzun eşleşme kuralıyla çalışır.
2. **Sözdizim düzeyi = bağlamdan bağımsız dil (Tip 2).** `tekrarla … { … }` blokları iç içe girebildiği için dil düzenli değildir. Kanıt: dilin `(tekrarla 1 {)ⁿ in; (};)ⁿ` alt kümesi, düzenli bir dille kesişimi alındığında aⁿbⁿ yapısındadır; pompalama önsavı bunun düzenli olmadığını gösterir. Bu yüzden bir DFA yetmez, **yığıtlı özdevinir (PDA)** gerekir.
3. **Gramer LL(1)'dir.** `ll1_tablosu()` her hücrede en fazla bir kural olduğunu denetler; çakışma varsa hata verir. `ucdil/parser.py` bu tabloyla çalışan yığıtlı ayrıştırıcıdır (PDA'nın kendisi).
4. **Gramer kısıtlı çözümleme (projenin özgün yanı).** Model her jetonu üretirken `model/cikarim.py`, PDA'nın o anki yığıtını kopyalayıp her aday jetonu "kuru" tüketmeyi dener; gramerin kabul etmeyeceği jetonların olasılığı −∞ yapılır. Sayılar için ayrıca küçük bir DFA çalışır. Sonuç: **model ne üretirse üretsin çıktı sözdizimsel olarak her zaman geçerlidir**, 1 MB'lık bir modelde bile.
5. **Anlamsal çözümleme.** Gramer "ne yazılabileceğini", `ucdil/guvenlik.py` "neyin anlamlı ve güvenli olduğunu" denetler: kalkmadan gitme, tek seferde 20 m sınırı, 1–30 m irtifa, 50 m coğrafi sınır, hız aralığı, düşük güven eşiği. Program sanal durumda baştan sona kuru çalıştırılır; bir kural bozulursa tamamı reddedilir.

## Kurulum ve çalıştırma

```bash
pip install torch numpy matplotlib pymavlink
python testler/test_ucdil.py                 # birim testleri
python ana.py demo                           # hazır senaryo + ucus_izi.png
python ana.py metin                          # Türkçe cümle yazarak dene
python ana.py kod "$(cat ornekler/kare_ucus.ucd)"
```

Ses ile:
```bash
pip install faster-whisper sounddevice
python ana.py ses                            # Enter'a bas, konuş
```

ArduPilot SITL ile (Linux / Windows'ta WSL):
```bash
sim_vehicle.py -v ArduCopter --console --map --out=udp:127.0.0.1:14551
# MAVProxy konsolunda pilot:  mode guided   ve   arm throttle
python ana.py ses --sitl udp:127.0.0.1:14551
```
Güvenlik kuralı gereği motorlar sesle çalıştırılmaz; `arm` pilotun işidir. (`--sitl-arm` yalnızca simülatörde deneme kolaylığı içindir.)

## Model eğitimi

```bash
python -m model.egit on_egitim                # sıfırdan, ~11 dk (2 çekirdek CPU)
python -m model.egit ince_ayar                # ~8 dk
python -m model.egit ince_ayar --veri ornekler/kendi_verimiz_ornek.csv   # kendi topladığınız cümlelerle
python -m model.degerlendir                   # ölçümler
```

- **Veri:** `model/veri_uret.py` şablonlardan on binlerce cümle–UçDil çifti üretir. Türkçenin eklemeli yapısı bilinçli olarak işlenir: "beş metre / beş metreye / beş metrelik", "hızı ikiye / dörde / 4'e çıkar" (ünsüz yumuşaması dahil), "kalkıp … gidip" zarf-fiil zincirleri, "iki buçuk metre", serbest sözcük sırası. Komut olmayan cümleler (sohbet, eksik parçalar, "motorları kapat" gibi kapsam dışı istekler) `reddet;` olarak etiketlenir.
- **Ön eğitim:** yalnızca temel, düzgün söyleyişler.
- **İnce ayar:** ek söyleyişler, dolgu sözcükleri ve Whisper benzeri hatalar (Türkçe karakter kaybı, harf düşmesi/çiftlenmesi, birleşen sözcükler). Kendi ses kayıtlarınızdan çıkan gerçek Whisper çıktılarını `cumle,ucdil` CSV'sine yazıp `--veri` ile eklemek, ince ayarın asıl kullanım biçimidir.

### Ölçülen sonuçlar (bu depodaki ağırlıklarla, 300'er örnek)

| Test kümesi | Ön eğitimli model | İnce ayarlı model |
|---|---|---|
| Temiz şablon cümleleri | %92,7 | %93,7 |
| Gerçekçi (yeni söyleyişler + tanıma hataları) | %42,0 | **%87,3** |
| Elle yazılmış 42 cümle (üreticiden bağımsız) | %85,7 | **%97,6** |
| Yanlış kabul (komut olmayanın komut sayılması) | %0 | %0 |
| Kısıtsız çözümlemede sözdizim geçerliliği | %99,7 | %100 |
| Çıkarım süresi (tek çekirdek) | ~6 ms | ~6 ms |

Hatalar çoğunlukla 3–4 komutlu uzun cümlelerde, sayıların karışması biçiminde. Sonraki adımlar: daha uzun eğitim, karakter yerine hece/alt-sözcük jetonları, gerçek ses verisiyle ince ayar. Sayı hatalarına karşı son savunma, kritik komutlarda "anlaşılan: … onaylıyor musunuz?" geri bildirimidir.

## Dosyalar

```
ucdil/gramer.py        CFG, FIRST/FOLLOW, LL(1) tablosu
ucdil/lexer.py         DFA sözcük çözümleyici
ucdil/parser.py        LL(1) yığıtlı ayrıştırıcı, ayrıştırma ağacı, AST
ucdil/donusturucu.py   UçDil → JSON → MAVLink (converter)
ucdil/guvenlik.py      kural tabanlı doğrulayıcı
ucdil/mavlink_kopru.py pymavlink ile ArduPilot SITL köprüsü
ucdil/simulator.py     SITL'siz deneme için kinematik simülatör + 3B iz çizimi
model/model.py         sıfırdan transformer + jetonlaştırıcılar
model/veri_uret.py     Türkçe veri üretici + tanıma hatası benzetimi
model/egit.py          ön eğitim ve ince ayar
model/cikarim.py       gramer kısıtlı çözümleme
model/degerlendir.py   ölçümler
ses/ses_tanima.py      Whisper tiny + mikrofon + basit VAD
ana.py                 uçtan uca boru hattı
```

## Henüz denenmemiş olanlar

- Bu ortamda ArduPilot SITL ve mikrofon yoktu: `mavlink_kopru.py` ve `ses_tanima.py` pymavlink / faster-whisper API'lerine göre yazıldı ama gerçek SITL'e bağlanarak ve gerçek sesle denenmedi. İlk iş bunları kendi bilgisayarınızda çalıştırmak olmalı.
- Whisper tiny'nin Türkçe komutlara ince ayarı (belgedeki Model A) ve sesten doğrudan komut (Model C) bu pakette yok; UçDil modeli metin tarafını (Model B) karşılıyor.
