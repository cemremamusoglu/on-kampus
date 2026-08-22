# On Kampüs — Yerel RAG Değerlendirmesi

## Ortam

- Tarih: 22 Ağustos 2026
- İşlemci: 13th Gen Intel Core i7-13620H
- Bellek: 15,6 GB
- Ekran kartı: NVIDIA GeForce RTX 4050 Laptop GPU
- Python: 3.11.9
- Foundry Local: 0.10.3
- Foundry Local SDK: 1.2.4
- Sohbet modeli: Phi-3.5 Mini, generic CPU, int4
- Embedding modeli: Qwen3 Embedding 0.6B, 1024 boyut
- SQLite indeksi: 17 kaynak, 213 parça

## Sonuç

`python evaluate.py` komutu **8/8 senaryoyu geçti**. Sekiz sorunun soğuk başlangıç dâhil ortalama süresi **4,154 saniye** oldu. İlk soru modelin belleğe alınmasını da içerdiği için 15,199 saniye; sonraki desteklenen sorular 2,269–3,529 saniye aralığında tamamlandı.

| Soru | Beklenen davranış | Sonuç | Süre |
|---|---|---:|---:|
| ÇAP için ortalama kaç olmalı? | 2,72 ve 70 | Geçti | 15,199 sn |
| Yandal için not ortalaması kaç olmalı? | 2,50 ve 65 | Geçti | 2,664 sn |
| Dönem kaydı ne zaman yapılır? | Güz kayıt tarihleri | Geçti | 3,529 sn |
| Ders ekleme ve bırakma tarihleri ne zaman? | 5–9 Ekim 2026 | Geçti | 3,084 sn |
| Kaybolan öğrenci kimlik kartımı nasıl yenilerim? | Belge ve başvuru birimi | Geçti | 2,269 sn |
| Erasmus başvurusu için ortalama kaç olmalı? | Lisans için 2,20 | Geçti | 2,827 sn |
| Bugün yemekhanede ne çıkıyor? | Bilgi uydurmadan geri dönüş | Geçti | 0,716 sn |
| Kütüphane bugün saat kaça kadar açık? | Bilgi uydurmadan geri dönüş | Geçti | 2,947 sn |

## Doğrulanan davranışlar

- Sorular ve belge parçaları dış bir yapay zekâ API'sine gönderilmedi.
- Önceden indirilen model dosyaları ve SQLite embedding indeksi kullanıldı; değerlendirme sırasında resmî kaynak eşitleyicisi çalıştırılmadı.
- Doğrudan tarih/puan sorularında vektör + sözcüksel hibrit getirme ve kaynak kontrollü çıkarım kullanıldı.
- Genel sorular için Phi-3.5 Mini üretim yolu hazır; cevap uzunluğu gecikmeyi sınırlamak için 96 token ile sınırlandı.
- Kaynak dışı iki soruda cevap ve sahte kaynak üretilmedi.

## Tekrar çalıştırma

```powershell
python -m unittest discover -s tests -v
python evaluate.py
```

İlk komutun son çalıştırmasında 16/16 test geçti. Sonuçlar cihaz yüküne ve soğuk/sıcak model durumuna göre birkaç saniye değişebilir.
