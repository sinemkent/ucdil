# UçDil: Türkçe Sesli Komutla İHA Kontrolü için Bağlamdan Bağımsız Bir Komut Dili ve Gramer Kısıtlı Küçük Dil Modeli

**Ders:** Formal Diller ve Otomata Teorisi — ek puan projesi  
**Hazırlayan:** Sinem Kent (25290179)  
**Kurum:** Ankara Üniversitesi, Yapay Zekâ ve Veri Mühendisliği  
**Tarih:** Aralık 2026

---

## 1. Özet

Bu projede bir insansız hava aracının (İHA) Türkçe sesli komutlarla yönetilmesi için uçtan uca bir sistem geliştirildi. Operatörün sözü Whisper tiny ile metne çevrilir. Metni, sıfırdan eğitilmiş yaklaşık 1 MB'lık bir transformer, bu proje için tasarlanan **UçDil** adlı komut dilinin kaynak koduna çevirir. UçDil kodu bir DFA sözcük çözümleyicisi ve LL(1) yığıtlı ayrıştırıcıyla çözümlenir, güvenlik denetiminden geçer ve MAVLink mesajlarına dönüştürülerek ArduPilot'a gönderilir.

Projenin otomata teorisi açısından özgün yanı **gramer kısıtlı çözümlemedir**: dil modeli her jetonu üretirken LL(1) ayrıştırıcının yığıtı izlenir ve gramerin kabul etmeyeceği jetonlar elenir. Böylece 290 bin parametrelik küçük bir model bile **her zaman sözdizimsel olarak geçerli** program üretir.

## 2. Sistem mimarisi

```mermaid
flowchart LR
    A[🎤 Ses] --> B[Whisper tiny<br/>8 bit]
    B -->|Türkçe metin| C[MiniÇevirmen<br/>290K parametre, 0.6 MB]
    G[(UçDil grameri<br/>CFG)] -.LL1 tablosu.-> C
    C -->|UçDil kodu| D[DFA lexer]
    D -->|jetonlar| E[LL1 parser<br/>PDA]
    G -.-> E
    E -->|AST| F[Dönüştürücü]
    F -->|JSON| H[Güvenlik<br/>doğrulayıcı]
    H -->|onaylı| I[MAVLink köprüsü]
    I --> J[ArduPilot SITL /<br/>mini simülatör]
    H -->|ret| K[🔊 Geri bildirim]
```

| Aşama | Dosya | Girdi → Çıktı |
|---|---|---|
| Konuşma tanıma | `ses/ses_tanima.py` | 16 kHz ses → Türkçe metin |
| Dil modeli | `model/model.py`, `model/cikarim.py` | Türkçe metin → UçDil kodu |
| Sözcük çözümleme | `ucdil/lexer.py` | kod → jeton dizisi |
| Sözdizim çözümleme | `ucdil/parser.py` | jetonlar → ayrıştırma ağacı → AST |
| Dönüştürücü | `ucdil/donusturucu.py` | AST → JSON → MAVLink |
| Anlamsal denetim | `ucdil/guvenlik.py` | JSON → onay / ret |
| Uçuş köprüsü | `ucdil/mavlink_kopru.py` | MAVLink → ArduPilot |

## 3. UçDil dili

### 3.1 Tasarım ilkeleri
- Anahtar sözcükler Türkçedir (`kalk`, `git`, `dön`, `yüksel`, `tekrarla` …).
- Doğal dildeki belirsizlik (eklemeli yapı, serbest sözcük sırası) dilde yoktur: her komut tek bir kanonik biçimdedir. Doğal dil ile UçDil arasındaki köprüyü dil modeli kurar.
- Döngü (`tekrarla n { … }`) sayesinde "kare çiz" gibi bileşik görevler kısa ifade edilir.

### 3.2 Gramer G = (V, Σ, P, S)

```
<program>       ::= komut_listesi SON
<komut_listesi> ::= komut ";" komut_listesi | ε
<komut>         ::= "kalk" secimli_sayi | "in" | "eve_dön" | "bekle" secimli_sayi
                  | "git" yon SAYI | "yüksel" SAYI | "alçal" SAYI
                  | "dön" donus_yonu SAYI | "hız" SAYI
                  | "tekrarla" SAYI "{" komut_listesi "}"
                  | "onayla" | "iptal" | "reddet"
<secimli_sayi>  ::= SAYI | ε
<yon>           ::= "ileri" | "geri" | "sol" | "sağ"
<donus_yonu>    ::= "sol" | "sağ"
```
S = `program`. Σ: 17 anahtar sözcük, `;` `{` `}`, `SAYI` ve giriş sonu. 24 üretim kuralı vardır.

### 3.3 FIRST ve FOLLOW kümeleri
Kodda sabit nokta yinelemesiyle otomatik hesaplanır (`python -m ucdil.gramer`):

| Uçbirim olmayan | FIRST | FOLLOW |
|---|---|---|
| program | 13 komut sözcüğü, SON | — |
| komut_listesi | 13 komut sözcüğü, ε | SON, `}` |
| komut | 13 komut sözcüğü | `;` |
| secimli_sayi | SAYI, ε | `;` |
| yon | ileri, geri, sol, sağ | SAYI |
| donus_yonu | sol, sağ | SAYI |

### 3.4 Gramer LL(1)'dir
Tablo oluşturulurken her M[A][a] hücresine en fazla bir kural düşmesi denetlenir; çakışma olursa program hata verir. Tablo 50 dolu hücreyle çakışmasız oluşur. Kritik noktalar:
- `komut_listesi → ε` kuralı yalnızca FOLLOW = {SON, `}`} üzerinde seçilir; bu sayede iç içe bloklar tek jeton ileriye bakarak ayrıştırılır.
- `yon` ile `donus_yonu` ayrı tutuldu: `dön ileri 90` sözdizim düzeyinde reddedilir.

## 4. Otomata teorisi bağlantıları

### 4.1 Sözcük düzeyi: DFA (Tip 3)
`SAYI ::= [0-9]+ ('.' [0-9]+)?` ve anahtar sözcükler düzenli dillerdir. Lexer, açık geçiş tablolu bir DFA'dır ve en uzun eşleşme kuralıyla çalışır.

```mermaid
stateDiagram-v2
    [*] --> q0
    q0 --> qK: harf
    qK --> qK: harf / rakam
    q0 --> qS: rakam
    qS --> qS: rakam
    qS --> qN: '.'
    qN --> qO: rakam
    qO --> qO: rakam
    q0 --> qY: ; { }
    qK --> [*]: anahtar sözcük
    qS --> [*]: SAYI
    qO --> [*]: SAYI
    qY --> [*]: sembol
```
qN kabul durumu değildir: `kalk 3.;` sözcük hatası verir.

### 4.2 Sözdizim düzeyi: UçDil düzenli değildir (Tip 2)
**Önerme.** UçDil düzenli bir dil değildir.

**Kanıt.** UçDil'in düzenli olduğunu varsayalım. Düzenli diller kesişim altında kapalı olduğundan
R = (`tekrarla 1 {`)* `in;` (`};`)* düzenli diliyle kesişimi
L' = { (`tekrarla 1 {`)ⁿ `in;` (`};`)ⁿ : n ≥ 0 } de düzenli olmalıdır. `tekrarla 1 {` öbeğini a, `};` öbeğini b ile gösteren homomorfizm altında L', aⁿ·c·bⁿ diline eşlenir. Pompalama önsavının pompalama uzunluğu p için s = aᵖcbᵖ alınırsa her s = xyz ayrışımında (|xy| ≤ p, |y| ≥ 1) y yalnızca a'lardan oluşur ve xy²z'de a sayısı b sayısından fazla olur; xy²z ∉ L'. Çelişki. Dolayısıyla UçDil düzenli değildir. ∎

Sonuç olarak dili tanımak için sonlu özdevinir yetmez; **yığıtlı özdevinir (PDA)** gerekir. Ayrıştırıcımız tam olarak budur.

### 4.3 LL(1) ayrıştırıcı = PDA
Yığıtın tepesi X, sıradaki jeton a olmak üzere: X uçbirimse eşleşme denetlenir; değilse M[X][a] kuralının sağ tarafı yığıta ters sırayla itilir. Örnek: `kalk 3; git sol 2;` için ayrıştırma ağacı:

```
program
  komut_listesi
    komut
      KALK 'kalk'
      secimli_sayi
        SAYI '3'
    NV ';'
    komut_listesi
      komut
        GIT 'git'
        yon
          SOL 'sol'
        SAYI '2'
      NV ';'
      komut_listesi
        ε
  SON ''
```

### 4.4 Gramer kısıtlı çözümleme
Dil modeli çıktıyı jeton jeton üretir. Her adımda:
1. PDA'nın o anki yığıtı kopyalanır.
2. Her aday uçbirim için kopya yığıtta "kuru" ayrıştırma yapılır; jeton tüketilebiliyorsa izinlidir.
3. SAYI için ayrıca bir alt-DFA çalışır (`[0-9]{1,3}(.[0-9])?`).
4. İzinsiz jetonların olasılığı −∞ yapılır, kalanlar arasından en olası seçilir.

Bu yöntemle model, eğitimde hiç görmediği ya da bozuk bir girdide bile gramer dışı bir program üretemez; olası hatalar yalnızca anlam düzeyinde kalır ve onları güvenlik katmanı yakalar.

### 4.5 Anlamsal çözümleme
Bağlamdan bağımsız gramer "kalkmadan önce ileri gitme" gibi bağlama bağlı kuralları ifade edemez. Bu kurallar, programı sanal bir araç durumu üzerinde baştan sona kuru çalıştıran doğrulayıcıda denetlenir:

| Kural | Sınır |
|---|---|
| Hareket için önce kalkış | durum: havada |
| Tek komutta öteleme / irtifa değişimi | ≤ 20 m |
| İrtifa | 1–30 m |
| Coğrafi sınır | eve 50 m |
| Hız | 0,5–10 m/s |
| Model güveni | ≥ 0,6 |
| Kritik komutlar (kalk, in, eve_dön) | operatör onayı |

Bir kural bozulursa programın **tamamı** reddedilir.

## 5. Dil modeli

### 5.1 Mimari
Hazır model kullanılmadı; dikkat katmanı dahil tüm katmanlar `model/model.py` içinde yazıldı.

| Özellik | Değer |
|---|---|
| Yapı | Kodlayıcı–çözücü transformer, Pre-LN |
| Katman | 2 kodlayıcı + 2 çözücü |
| Boyut / başlık / ara katman | d = 80, 4 başlık, 160 |
| Giriş | Karakter düzeyi (Türkçe harfler, rakamlar) |
| Çıkış | 31 UçDil jetonu + 4 özel jeton |
| Parametre | 289.600 |
| Dosya boyutu | 1,16 MB (float32), **0,61 MB (float16)** |

### 5.2 Veri
`model/veri_uret.py` şablonlardan cümle–program çiftleri üretir. Türkçenin özellikleri bilinçli olarak işlenmiştir:
- **Eklemeli yapı:** "beş metre / beş metreye / beş metrelik", "hızı ikiye / dörde / 4'e çıkar" (ünsüz yumuşaması dahil)
- **Zarf-fiil zincirleri:** "kalkıp iki metre sağa gidip sola dön"
- **Serbest sözcük sırası:** "iki metre ileri git" / "ileri iki metre git" / "git ileri iki metre"
- **Kesirler:** "iki buçuk metre" → `2.5`
- **Komut olmayan cümleler:** sohbet, eksik parçalar ("iki metre"), kapsam dışı istekler ("motorları kapat") → `reddet;`

Örnek: `kenarı dört metre olan bir kare çiz` → `tekrarla 4 { git ileri 4; dön sağ 90; };`

### 5.3 Eğitim: ön eğitim + ince ayar
1. **Ön eğitim (sıfırdan):** 80.000 temel cümle, 6.000 adım, ~11 dk (2 çekirdekli CPU).
2. **İnce ayar:** 60.000 geniş söyleyiş + Whisper benzeri tanıma hataları (Türkçe karakter kaybı, harf düşmesi/çiftlenmesi, birleşen sözcükler, "ııı/şey" dolguları) + unutmayı önlemek için 15.000 temel örnek; 4.000 adım, ~8 dk.

## 6. Sonuçlar

300'er örneklik test kümeleri; ölçüt **tam eşleşme** (üretilen program beklenenle aynı AST'yi vermeli).

| Test kümesi | Ön eğitimli | İnce ayarlı |
|---|---|---|
| Temiz şablon cümleleri | %92,7 | %93,7 |
| Gerçekçi (yeni söyleyişler + tanıma hataları) | %42,0 | **%87,3** |
| Elle yazılmış 42 cümle (üreticiden bağımsız) | %85,7 | **%97,6** |
| Yanlış kabul (komut olmayan → komut) | %0 | %0 |
| Kısıtsız çözümlemede sözdizim geçerliliği | %99,7 | %100 |
| Ortalama çıkarım süresi (tek çekirdek) | ~6 ms | ~6 ms |

Gözlemler:
- İnce ayar, gerçekçi koşullardaki doğruluğu iki katına çıkardı (%42 → %87). Örneğin ön eğitimli model `uc metre yuksel` cümlesini `yüksel 5;` diye çevirirken ince ayarlı model doğru `yüksel 3;` çıktısını verir.
- Kalan hatalar çoğunlukla 3–4 komutlu uzun cümlelerde sayıların karışmasıdır. Bu hatalar sözdizimsel değil anlamsaldır; kritik komutlarda operatör onayı ve güvenlik sınırları son savunmadır.

## 7. Demo

`python ana.py demo` çıktısından bölümler:

```
🎤 üç metreye kalk
   UçDil  : kalk 3;   (güven 0.96)
🔊 Anlaşılan: kalk 3; — kritik komut, 'onayla' ya da 'iptal' deyin.
🎤 onayla
🔊 Uygulanıyor: kalk

🎤 kenarı dört metre olan bir kare çiz
   UçDil  : tekrarla 4 { git ileri 4; dön sağ 90; };   (güven 0.97)
🔊 Uygulanıyor: git, dön, git, dön, git, dön, git, dön

🎤 elli metre ileri git
   UçDil  : git ileri 50;   (güven 0.96)
🔊 Uygulanmadı: 1. komut (git): tek seferde en fazla 20.0 m gidilebilir

🎤 bugün hava çok güzel
   UçDil  : reddet;   (güven 0.96)
🔊 Uygulanmadı: komut olarak anlaşılmadı (reddet)
```

![Demo uçuşu](docs/demo_ucus.gif)

## 8. Sınırlamalar ve gelecek çalışmalar
- MAVLink köprüsü ve mikrofon modülü yazıldı ancak bu sürümde gerçek ArduPilot SITL'e bağlanarak sınanmadı; demo yerleşik kinematik simülatörle yapıldı.
- Whisper tiny Türkçe komutlara ince ayarlanmadı; alan sözcüklerini içeren bir istem (initial prompt) ile yönlendirildi.
- Eğitim verisi şablonlardan üretildi; gerçek konuşmacılardan toplanan verilerle ince ayar (`--veri` seçeneği hazır) doğruluğu artıracaktır.
- Karakter yerine hece ya da alt-sözcük jetonları, uzun cümlelerdeki sayı hatalarını azaltabilir.
- `tekrarla` iç içeliği gramerde sınırsızdır; güvenlik için dönüştürücüde 3 düzeyle ve 50 komutla sınırlandırılmıştır.

## 9. Kaynaklar
1. Radford ve ark., *Robust Speech Recognition via Large-Scale Weak Supervision* (Whisper), 2022.
2. Eldan ve Li, *TinyStories: How Small Can Language Models Be and Still Speak Coherent English?*, 2023.
3. Vaswani ve ark., *Attention Is All You Need*, 2017.
4. Aho, Lam, Sethi, Ullman, *Compilers: Principles, Techniques, and Tools* — LL(1) ayrıştırma, FIRST/FOLLOW.
5. Sipser, *Introduction to the Theory of Computation* — düzenli diller, pompalama önsavı, PDA.
6. ArduPilot belgeleri — Copter Guided kipi ve MAVLink komutları.
