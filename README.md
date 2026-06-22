# Yerel Yapay Zeka Asistanı (Local AI Chatbot)

Bu proje, tamamen yerel donanımda çalışan modüler bir yapay zeka sohbet asistanıdır. Streamlit, Ollama ve MSSQL kullanılarak geliştirilmiştir.

## Öne Çıkan Özellikler:

*   **Tamamen Yerel Çalışma:** İnternet gerektirmez (Ollama tabanlı).
*   **Çoklu Modalite:** Fotoğraf yüklendiğinde otomatik LLaVA modeline geçer.
*   **Sesli Etkileşim:** Edge-TTS ile dinamik ses sentezi.
*   **Veritabanı Kalıcılığı:** Sohbet geçmişi MSSQL üzerinde saklanır.
*   **Modüler Mimari:** Arayüz, veritabanı ve ses motorları ayrı modüllere bölünmüştür.

## Kurulum:
```bash
pip install -r requirements.txt
```

## Çalıştırma:
```bash
streamlit run app.py
```
