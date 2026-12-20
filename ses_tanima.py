"""
Konuşma tanıma: Whisper tiny (çok dilli, Türkçe destekli), 8 bit nicemli.

Öncelik faster-whisper'dadır (CTranslate2, int8 — belgedeki whisper.cpp 8 bit
seçeneğine denk). Yoksa openai-whisper denenir.

  pip install faster-whisper sounddevice numpy

Mikrofon: Enter'a basınca kayıt başlar; sessizlik algılanınca ya da en fazla
4 saniye sonra biter (basit enerji tabanlı ses etkinliği algılama, VAD).

Not: Komut sözcüklerini içeren bir "initial_prompt", Whisper'ı alan sözcüklerine
yönlendirir. Fine-tuning için ekibin kendi kayıtlarıyla Whisper tiny'yi ayrıca
uyarlaması gerekir (belgedeki Model A; bkz. README).
"""
import numpy as np

ORNEKLEME = 16_000
ALAN_ISTEMI = ("kalk, in, eve dön, bekle, ileri, geri, sola, sağa, yüksel, alçal, dön, derece, "
               "metre, hız, yavaşla, onayla, iptal, tekrarla, kare çiz")


class SesTanima:
    def __init__(self, model_adi="tiny", cihaz="cpu"):
        try:
            from faster_whisper import WhisperModel
            self.motor = "faster-whisper"
            self.model = WhisperModel(model_adi, device=cihaz, compute_type="int8")
        except ImportError:
            import whisper
            self.motor = "openai-whisper"
            self.model = whisper.load_model(model_adi, device=cihaz)

    def metne_cevir(self, ses: np.ndarray) -> str:
        ses = ses.astype(np.float32)
        if self.motor == "faster-whisper":
            parcalar, _ = self.model.transcribe(ses, language="tr", beam_size=1,
                                                initial_prompt=ALAN_ISTEMI, vad_filter=False)
            return " ".join(p.text.strip() for p in parcalar).strip()
        sonuc = self.model.transcribe(ses, language="tr", fp16=False, initial_prompt=ALAN_ISTEMI)
        return sonuc["text"].strip()

    def dosyadan(self, yol: str) -> str:
        import wave
        with wave.open(yol) as w:
            assert w.getframerate() == ORNEKLEME and w.getnchannels() == 1, "16 kHz mono WAV gerekli"
            ham = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        return self.metne_cevir(ham / 32768.0)


def mikrofondan_kaydet(azami_sure=4.0, sessizlik_esigi=0.012, sessizlik_suresi=0.7):
    """Konuşma bitince (ya da azami sürede) durur; 16 kHz float32 dizi döndürür."""
    import sounddevice as sd
    blok = int(ORNEKLEME * 0.05)
    parcalar, sessiz, konustu = [], 0.0, False
    with sd.InputStream(samplerate=ORNEKLEME, channels=1, dtype="float32", blocksize=blok) as akis:
        for _ in range(int(azami_sure / 0.05)):
            veri, _ = akis.read(blok)
            parcalar.append(veri[:, 0].copy())
            enerji = float(np.sqrt(np.mean(veri ** 2)))
            if enerji > sessizlik_esigi:
                konustu, sessiz = True, 0.0
            elif konustu:
                sessiz += 0.05
                if sessiz >= sessizlik_suresi:
                    break
    return np.concatenate(parcalar)
