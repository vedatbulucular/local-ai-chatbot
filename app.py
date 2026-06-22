import streamlit as st
import requests
import json
import datetime
import base64
import os
import time

from config import SYSTEM_ROLES, OLLAMA_URL
from db_utils import (
    get_db_connection, create_new_session, get_active_sessions,
    load_session_messages, delete_session, insert_message, update_session_title,
)
from tts_utils import generate_tts, cleanup_old_audio

# --- Sayfa yapılandırması ---
st.set_page_config(page_title="Yerel Yapay Zeka", layout="wide", initial_sidebar_state="expanded")

st.markdown("""
<style>
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {background-color: transparent !important;}
    .stButton > button {border-radius: 10px !important; transition: all 0.3s ease;}
    .stButton > button:hover {transform: scale(1.02);}
    .stChatMessage {
        border-radius: 15px; padding: 10px; margin-bottom: 10px;
        background-color: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1);
    }
</style>
""", unsafe_allow_html=True)

# --- Session State ---
if "session_id"       not in st.session_state: st.session_state.session_id       = None
if "messages"         not in st.session_state: st.session_state.messages         = []
if "secili_rol"       not in st.session_state: st.session_state.secili_rol       = "🤖 Standart Asistan"
if "doc_context"      not in st.session_state: st.session_state.doc_context      = ""
if "current_image_b64" not in st.session_state: st.session_state.current_image_b64 = None
if "tts_aktif"        not in st.session_state: st.session_state.tts_aktif        = False

# --- Sidebar ---
with st.sidebar:
    if st.button("➕ Yeni Sohbet Başlat", type="primary", use_container_width=True):
        st.session_state.update({"session_id": None, "messages": [], "doc_context": "", "current_image_b64": None})
        st.rerun()

    st.divider()
    st.header("🎭 Karakter Seçimi")
    secilen = st.selectbox("Rol:", list(SYSTEM_ROLES.keys()),
                           index=list(SYSTEM_ROLES.keys()).index(st.session_state.secili_rol),
                           label_visibility="collapsed")
    if secilen != st.session_state.secili_rol:
        st.session_state.secili_rol = secilen

    st.divider()
    st.header("🔊 Sesli Yanıt (Yerel)")
    tts_secim = st.checkbox("Sesli Yanıtı Etkinleştir", value=st.session_state.tts_aktif,
                            help="edge-tts (Microsoft Neural) ile seslendirir.")
    if tts_secim != st.session_state.tts_aktif:
        st.session_state.tts_aktif = tts_secim

    st.divider()
    st.header("📂 Geçmiş Sohbetler")
    conn = get_db_connection()
    for session in get_active_sessions(conn):
        s_id = session.SessionID
        s_title = session.Title or f"Yeni Sohbet #{s_id}"
        col1, col2 = st.columns([4, 1])
        with col1:
            if st.button(f"💬 {s_title}", key=f"load_{s_id}", use_container_width=True):
                st.session_state.session_id = s_id
                st.session_state.messages = load_session_messages(conn, s_id)
                conn.close(); st.rerun()
        with col2:
            if st.button("🗑️", key=f"del_{s_id}"):
                delete_session(conn, s_id)
                if st.session_state.session_id == s_id:
                    st.session_state.session_id = None
                    st.session_state.messages = []
                conn.close(); st.rerun()
    conn.close()

# --- Ana Ekran ---
st.title("✨ Yerel Yapay Zeka (Gemma & LLaVA)")

if st.session_state.session_id is None:
    conn = get_db_connection()
    st.session_state.session_id = create_new_session(conn)
    conn.close()

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg.get("image_b64"):
            st.image(f"data:image/png;base64,{msg['image_b64']}", width=300)
        if msg.get("file_name"):
            st.markdown(f"📄 **Eklenen Belge:** `{msg['file_name']}`")
        st.markdown(msg["content"])

st.markdown("<br>", unsafe_allow_html=True)

# --- Giriş Kutusu ---
prompt_obj = st.chat_input(
    "Mesaj yaz, belge yükle, fotoğraf at veya mikrofona bas...",
    accept_file=True,
    file_type=["pdf", "txt", "md", "docx", "png", "jpg", "jpeg"],
    accept_audio=True,
)

if prompt_obj:
    current_prompt, uploaded_file, b64_img, file_name_display = "", None, None, None

    # Giriş tipini çözümleme
    if isinstance(prompt_obj, dict):
        current_prompt = prompt_obj.get("text", "")
        uploaded_file  = (prompt_obj.get("files") or [None])[0]
    elif hasattr(prompt_obj, "files"):
        current_prompt = getattr(prompt_obj, "text", "")
        uploaded_file  = prompt_obj.files[0] if prompt_obj.files else None
    else:
        current_prompt = prompt_obj

    # Mikrofon → Google STT
    if getattr(prompt_obj, "audio", None) is not None:
        try:
            import speech_recognition as sr, io
            rec = sr.Recognizer()
            with sr.AudioFile(io.BytesIO(prompt_obj.audio.read())) as src:
                audio_data = rec.record(src)
            ses = rec.recognize_google(audio_data, language="tr-TR")
            if ses: current_prompt = ses
        except Exception as e:
            st.warning(f"🎤 Ses metne çevrilemedi: {e}")

    # Dosya / Görüntü işleme
    if uploaded_file:
        with st.spinner("Dosya analiz ediliyor..."):
            ext = uploaded_file.name.split(".")[-1].lower()
            if ext in ["png", "jpg", "jpeg"]:
                b64_img = base64.b64encode(uploaded_file.read()).decode("utf-8")
                st.session_state.current_image_b64 = b64_img
                if not current_prompt: current_prompt = "Bu fotoğrafta ne görüyorsun?"
            else:
                file_name_display = uploaded_file.name
                if ext == "pdf":
                    try:
                        import pypdf
                        pages = pypdf.PdfReader(uploaded_file).pages
                        txt = "".join(p.extract_text() for p in pages if p.extract_text())
                        st.session_state.doc_context = txt if len(txt.strip()) >= 10 else ""
                    except Exception: pass
                elif ext == "docx":
                    try:
                        import docx
                        st.session_state.doc_context = "\n".join(
                            p.text for p in docx.Document(uploaded_file).paragraphs)
                    except Exception: pass
                else:
                    st.session_state.doc_context = uploaded_file.read().decode("utf-8")
                if not current_prompt: current_prompt = "Yüklediğim belgeyi analiz et ve özetle."

    # Boş mesaj koruması
    if not current_prompt:
        st.stop()

    # Kullanıcı mesajını ekle
    new_msg = {"role": "user", "content": current_prompt}
    if b64_img:          new_msg["image_b64"] = b64_img
    if file_name_display: new_msg["file_name"] = file_name_display
    st.session_state.messages.append(new_msg)

    with st.chat_message("user"):
        if b64_img:          st.image(f"data:image/png;base64,{b64_img}", width=300)
        if file_name_display: st.markdown(f"📄 **Eklenen Belge:** `{file_name_display}`")
        st.markdown(current_prompt)

    conn   = get_db_connection()
    insert_message(conn, st.session_state.session_id, "User", current_prompt)

    # Başlık üretimi (ilk mesaj)
    if len(st.session_state.messages) == 1:
        # Fallback: model başarısız olursa ilk 30 karakter + "..."
        fallback_title = current_prompt[:30].strip() + ("..." if len(current_prompt) > 30 else "")
        new_title = fallback_title
        try:
            r = requests.post(OLLAMA_URL, json={
                "model": "gemma2:9b", "stream": False,
                "options": {"temperature": 0.1},
                "messages": [{
                    "role": "user",
                    "content": (
                        "Sen sadece başlık üreten bir makinesin. "
                        "Aşağıdaki kullanıcı mesajını okuyup SADECE maksimum 3 kelimelik "
                        "kısa ve net bir başlık yazacaksın. Asla nokta kullanma. "
                        "Asla 'Tabii', 'İşte başlık' gibi cümleler kurma. "
                        f"Sadece başlık metnini ver. Mesaj: {current_prompt[:200]}"
                    ),
                }],
            }, timeout=15)
            if r.status_code == 200:
                raw = r.json()["message"]["content"]
                # Tırnak temizleme
                t = raw.strip().strip("\"'")
                # 40 karakteri aşıyorsa model kurala uymadı → fallback
                new_title = t if (t and len(t) <= 40) else fallback_title
        except Exception:
            pass  # Timeout / hata → fallback
        update_session_title(conn, st.session_state.session_id, new_title)

    # Sistem talimatı
    bugun = datetime.datetime.now().strftime("%d.%m.%Y")
    rol_talimati = (
        f"Sistem Bilgisi: Bugünün tarihi {bugun}. Asla 'Ben yapay zekayım' gibi bahaneler üretme. "
        f"Cevaplarında köşeli parantezli şablonlar kullanma.\n\n{SYSTEM_ROLES[st.session_state.secili_rol]}"
    )
    if st.session_state.doc_context:
        rol_talimati += f"\n\n[SİSTEM UYARISI]: Kullanıcı belge yükledi:\n\n{st.session_state.doc_context}"

    # --- MODEL SEÇİMİ: LLaVA izolasyonu (KRİTİK — bozma) ---
    # LLaVA'ya geçmiş veya sistem talimatı GÖNDERİLMEZ; sadece görüntü + gizli OCR emri.
    if st.session_state.current_image_b64:
        secili_model = "llava"
        gizli_talimat = (
            current_prompt +
            "\n\n(IMPORTANT: Extract the exact text, error codes, and Traceback logs "
            "from this image accurately. Do not make up names. Explain the core error in Turkish.)"
        )
        api_messages   = [{"role": "user", "content": gizli_talimat,
                           "images": [st.session_state.current_image_b64]}]
        payload_options = {"temperature": 0.1}
        st.session_state.current_image_b64 = None
    else:
        secili_model    = "gemma2:9b"
        api_messages    = [{"role": "system", "content": rol_talimati}]
        api_messages   += [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages]
        payload_options = {"temperature": 0.3, "num_ctx": 4096}

    payload = {"model": secili_model, "messages": api_messages, "stream": True, "options": payload_options}

    # --- Asistan Yanıtı ---
    with st.chat_message("assistant"):
        if secili_model == "llava":
            st.markdown("*👁️ LLaVA Görüş Modeli Aktifleştirildi (Net Analiz Modu)...*")
        try:
            resp = requests.post(OLLAMA_URL, json=payload, stream=True)
            def stream_parser():
                for line in resp.iter_lines():
                    if line: yield json.loads(line)["message"]["content"]

            bot_cevabi = st.write_stream(stream_parser())
            st.session_state.messages.append({"role": "assistant", "content": bot_cevabi})
            insert_message(conn, st.session_state.session_id, "Assistant", bot_cevabi)

            # TTS (sadece aktifse)
            if st.session_state.tts_aktif and bot_cevabi:
                cleanup_old_audio()
                tts_dosyasi = f"response_{int(time.time())}.mp3"
                tts_lang    = "en" if st.session_state.secili_rol == "🗣️ İngilizce Dil Koçu" else "tr"
                with st.spinner("🔊 Ses oluşturuluyor..."):
                    ok = generate_tts(bot_cevabi, tts_dosyasi, lang=tts_lang)
                if ok and os.path.exists(tts_dosyasi):
                    st.audio(tts_dosyasi)
                else:
                    st.warning("🔇 TTS sesi oluşturulamadı. (pip install edge-tts)")
        except Exception:
            st.error("Model yanıt veremedi. Lütfen Ollama servisinin açık olduğundan emin olun.")

    conn.close()
    # st.rerun() kasıtlı olarak yok — TTS oynatıcısını ve yanıtı ekranda tutar.
    # Yenileme yalnızca sidebar aksiyonlarında tetiklenir.