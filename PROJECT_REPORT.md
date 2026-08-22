# On Kampüs — Proje Özeti ve 5 Dakikalık Sunum Metni

## Problem

Öğrenciler ÇAP, yandal, akademik takvim ve kayıt süreçleriyle ilgili bilgileri farklı yönetmelik ve duyurular arasında aramak zorunda kalıyor. Öğrenci işleri ise tekrarlanan sorulara zaman ayırıyor.

## Çözüm

On Kampüs, yalnızca İstanbul Kültür Üniversitesi tarafından yayımlanan veya yönetici tarafından yüklenen belgelere dayanarak Türkçe cevap veren bir öğrenci asistanıdır. Öğrenci doğal dille soru sorar; sistem ilgili kaynak parçalarını bulur, yanıtı üretir ve kullandığı kaynağı gösterir.

## Kullanıcılar

- Öğrenci: Soru sorar, cevap ve kaynak görür.
- Yönetici: Belge yükler, kaynağı aktif/pasif yapar veya siler.

## Teknik yaklaşım

- Arayüz: HTML, CSS ve JavaScript
- API: Python ve FastAPI
- Veri: SQLite
- Belge okuma: PDF, DOCX, TXT ve MD
- Yapay zekâ: Microsoft Foundry Local
- Arama: SQLite FTS ile ilk getirme + kalıcı Foundry embedding vektörlerinde kosinüs benzerliği
- Modeller: Qwen3 Embedding 0.6B ve Phi-3.5 Mini (tamamı cihaz üzerinde)

## 5 dakikalık sunum akışı

### 0:00–0:40 — Problem

“Üniversitede öğrencilerin en sık yaşadığı sorunlardan biri doğru bilgiye ulaşmak. ÇAP koşulları bir yönetmelikte, tarihler akademik takvimde, belge işlemleri başka bir sayfada. On Kampüs bu bilgi dağınıklığını tek bir sohbet ekranında çözüyor.”

### 0:40–1:20 — Ürün

“Öğrenci sorusunu doğal dille yazıyor. Sistem, yöneticinin yüklediği kaynakları arıyor ve yalnızca bulduğu bilgiyle cevap veriyor. Cevabın altında kullanılan belgeyi ve dönemi gösteriyor. Kaynakta bilgi yoksa tahmin yürütmek yerine öğrenci işlerine yönlendiriyor.”

### 1:20–2:20 — Canlı demo

1. “2026 güz ÇAP başvurusu ne zaman?” sorusunu gönder.
2. Cevaptaki kaynak kartını göster.
3. “Yemekhane bugün ne çıkarıyor?” gibi kaynakta olmayan bir soru sor; sistemin uydurmadığını göster.
4. Yönetici paneline gir ve örnek bir TXT/PDF yükle.

### 2:20–3:20 — RAG açıklaması

“RAG iki işi birleştiriyor: önce arama, sonra cevap üretme. Soruyu modelin genel bilgisine bırakmıyoruz. Belgeleri parçalıyoruz, soruyla en alakalı parçaları embedding benzerliğiyle buluyoruz ve bu parçaları modele bağlam olarak veriyoruz. Böylece cevap özel ve güncel kurumsal veriye dayanıyor.”

### 3:20–4:15 — Neden Foundry Local?

“Foundry Local, Phi-3.5 Mini ve Qwen embedding modellerini cihaz üzerinde çalıştırıyor. Belge parçaları ile vektörleri SQLite'ta kalıyor; soru ve kaynak metinleri dış bir yapay zekâ servisine gönderilmiyor. İnternet veya model hazır değilse arayüz demo etiketiyle çalışmaya devam ediyor.”

### 4:15–5:00 — Sonuç ve gelecek çalışma

“MVP, kaynak yönetimi, sohbet, kaynak gösterimi ve yerel model entegrasyonunu tamamlıyor. Bir sonraki aşamada Entra ID ile güvenli giriş, gerçek üniversite belgeleri, geri bildirim ölçümü ve öğrenci bilgi sistemi entegrasyonu eklenebilir. Hedef, öğrenci işlerinin tekrar eden soru yükünü azaltırken öğrencinin doğru bilgiye daha hızlı ulaşmasını sağlamak.”

## Başarı ölçütleri

- Kaynağı bulunan örnek soruların en az %80'inde doğru belgeyi ilk üç sırada getirme
- Kaynakta olmayan sorularda uydurma cevap oranını düşük tutma
- Ortalama ilk yanıt süresini ölçme
- Öğrenci geri bildiriminde “cevap faydalıydı” oranını takip etme

## Teknik doğrulama

- Foundry Local çalışma zamanı: 0.10.3
- Foundry Local Python SDK: 1.2.4
- Kalıcı embedding tablosu: `source_chunks`
- Otomatik değerlendirme: `python evaluate.py`
- Birim testleri: `python -m unittest discover -s tests -v`
- Ölçülen sonuçlar ve cihaz bilgisi: `EVALUATION.md`

## Sınırlılıklar

- Paketle gelen başlangıç içerikleri 20 Ağustos 2026 tarihinde İKÜ'nün resmî sayfalarından derlenmiştir; güncellikleri düzenli kontrol edilmelidir.
- Basit yönetici anahtarı üretim güvenliği sağlamaz.
- Büyük ve eşzamanlı öğrenci kitlesinde merkezi model altyapısı gerekebilir.
- Taranmış PDF dosyaları için gelecekte OCR eklenmelidir.
