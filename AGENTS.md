# On Kampüs — Codex Proje Talimatları

## Amaç

On Kampüs, İstanbul Kültür Üniversitesi öğrencilerinin sorularını yalnızca yönetici tarafından yüklenen resmî kaynaklara dayanarak yanıtlayan Türkçe bir RAG uygulamasıdır.

## Çalıştırma

- Windows: `BASLAT_WINDOWS.bat`
- Diğer sistemler: `pip install -r requirements.txt` ardından `python start.py`
- Test: `python -m unittest discover -s tests -v`

## Değişiklik Kuralları

- Öğrenci ve yönetici ekranlarını ayrı tut.
- Kaynakta bulunmayan tarih, koşul veya akademik kural üretme.
- Yanıtlarda kullanılan resmî kaynakları göster.
- Kişisel öğrenci verisi ekleme veya kaydetme.
- İKÜ başlangıç verilerini değiştirirken resmî bağlantı ve geçerlilik dönemini de güncelle.
- Foundry Local kapalıyken demo/yedek arama akışını çalışır durumda tut.

## Temel Dosyalar

- `app.py`: FastAPI uçları ve dosya yükleme
- `rag.py`: arama, yeniden sıralama ve Foundry Local bağlantısı
- `db.py`: SQLite kaynak ve soru kayıtları
- `static/`: öğrenci ve yönetici arayüzü
- `data/sample_sources.json`: başlangıç İKÜ kaynakları

