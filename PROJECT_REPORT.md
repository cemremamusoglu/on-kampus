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
- Arama: anahtar kelime tabanlı ilk getirme + Foundry embedding ile semantik yeniden sıralama
- Model: Qwen embedding ve yerel chat modeli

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

“Foundry Local modeli ve embedding işlemini cihaz üzerinde çalıştırabiliyor. Bu, üniversite belgelerinin dış servislere gönderilmeden işlenebilmesi açısından önemli. İnternet veya model hazır değilse demo modu çalışmaya devam ediyor.”

### 4:15–5:00 — Sonuç ve gelecek çalışma

“MVP, kaynak yönetimi, sohbet, kaynak gösterimi ve yerel model entegrasyonunu tamamlıyor. Bir sonraki aşamada Entra ID ile güvenli giriş, gerçek üniversite belgeleri, geri bildirim ölçümü ve öğrenci bilgi sistemi entegrasyonu eklenebilir. Hedef, öğrenci işlerinin tekrar eden soru yükünü azaltırken öğrencinin doğru bilgiye daha hızlı ulaşmasını sağlamak.”

## Başarı ölçütleri

- Kaynağı bulunan örnek soruların en az %80'inde doğru belgeyi ilk üç sırada getirme
- Kaynakta olmayan sorularda uydurma cevap oranını düşük tutma
- Ortalama ilk yanıt süresini ölçme
- Öğrenci geri bildiriminde “cevap faydalıydı” oranını takip etme

## Sınırlılıklar

- Paketle gelen başlangıç içerikleri 20 Ağustos 2026 tarihinde İKÜ'nün resmî sayfalarından derlenmiştir; güncellikleri düzenli kontrol edilmelidir.
- Basit yönetici anahtarı üretim güvenliği sağlamaz.
- Büyük ve eşzamanlı öğrenci kitlesinde merkezi model altyapısı gerekebilir.
- Taranmış PDF dosyaları için gelecekte OCR eklenmelidir.
