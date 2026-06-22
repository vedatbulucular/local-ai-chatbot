# =============================================================
# tts_utils.py — Text-to-Speech Yardımcı Fonksiyonları
#
# Motor: Microsoft edge-tts (Neural sesler)
#   Türkçe : tr-TR-EmelNeural
#   İngilizce: en-US-AriaNeural
#
# edge-tts asyncio tabanlıdır; Streamlit'in event loop'uyla çakışmaması
# için CLI aracı ayrı bir OS sürecinde (subprocess) çalıştırılır.
# =============================================================

import os
import glob
import subprocess


def generate_tts(text: str, filename: str, lang: str = "tr") -> bool:
    """Verilen metni edge-tts CLI üzerinden seslendirip dosyaya kaydeder.
    Başarılıysa True, herhangi bir hata durumunda False döner.

    Args:
        text:     Seslendirilecek metin.
        filename: Kaydedilecek .mp3 dosyasının yolu.
        lang:     'tr' → tr-TR-EmelNeural | 'en' → en-US-AriaNeural
    """
    voice = "en-US-AriaNeural" if lang == "en" else "tr-TR-EmelNeural"
    try:
        subprocess.run(
            ["edge-tts", "--voice", voice, "--text", text, "--write-media", filename],
            check=True,
            timeout=30,  # Aşırı uzun metinlerde süreç asılı kalmasın
        )
        return True
    except Exception:
        return False


def cleanup_old_audio() -> None:
    """Proje dizinindeki eski response_*.mp3 dosyalarını siler.

    Tarayıcı tarafından hâlâ kilitlenen dosyalar için PermissionError
    sessizce geçilir; dosya bir sonraki çağrıda tekrar silinmeye çalışılır.
    Bu mekanizma sayesinde diskte her zaman en fazla 1-2 güncel ses dosyası kalır.
    """
    for eski_dosya in glob.glob("response_*.mp3"):
        try:
            os.remove(eski_dosya)
        except Exception:
            pass  # Kilitli dosya — bir sonraki çağrıda denenecek
