# On Kampüs

On Kampüs, İstanbul Kültür Üniversitesi öğrencilerinin akademik takvim, ÇAP, yandal, kayıt ve belge işlemleri hakkındaki sorularını yalnızca yönetici tarafından yüklenen kaynaklara dayanarak yanıtlayan yerel bir RAG uygulamasıdır.

## Neden RAG?

RAG, “Retrieval-Augmented Generation” ifadesinin kısaltmasıdır. Türkçesi “getirmeyle/zenginleştirilmiş üretim” olarak düşünülebilir:

1. Öğrenci bir soru sorar.
2. Sistem belgeleri küçük parçalara ayırır.
3. Soruyla en ilgili parçaları bulur.
4. Bu parçaları yapay zekâ modeline bağlam olarak verir.
5. Model yalnızca bağlama dayanarak yanıt ve kaynak üretir.

Bu projede Microsoft Foundry Local etkinse semantik embedding ve yerel chat modeli kullanılır. Etkin değilse sunumun kesilmemesi için anahtar kelime tabanlı yerel arama ve kaynak alıntılı demo yanıtı çalışır.

## Özellikler

- Türkçe öğrenci sohbet ekranı
- PDF, DOCX, TXT ve MD kaynak yükleme
- Yönetici anahtarıyla korunan kaynak paneli
- Kaynak aktifleştirme, pasifleştirme ve silme
- Cevap altında kullanılan belge ve dönem gösterimi
- Cevap bulunamadığında uydurmama ve öğrenci işlerine yönlendirme
- SQLite ile yerel veri saklama
- Microsoft Foundry Local için isteğe bağlı gerçek LLM ve embedding entegrasyonu
- Mobil uyumlu arayüz

## Hızlı çalıştırma — demo modu

Python 3.11 veya üstü gerekir.

### Windows'ta en kolay yol

Proje klasöründeki `BASLAT_WINDOWS.bat` dosyasına çift tıklayın. İlk çalıştırmada gerekli paketler kurulur ve uygulama `http://127.0.0.1:8000` adresinde açılır. Yönetici anahtarını kullanmadan önce `.env` dosyasındaki örnek değeri değiştirin.

### Komut satırıyla çalıştırma

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

`.env.example` dosyasını `.env` adıyla kopyalayın veya ortam değişkenini tanımlayın:

```bash
# Windows PowerShell
$env:ON_KAMPUS_ADMIN_KEY="guclu-bir-anahtar"

# macOS/Linux
export ON_KAMPUS_ADMIN_KEY="guclu-bir-anahtar"
```

Uygulamayı başlatın:

```bash
uvicorn app:app --reload
```

Tarayıcıdan `http://127.0.0.1:8000` adresini açın. Ortam değişkeni verilmezse yalnızca yerel sunum için yönetici anahtarı `on-kampus-demo` olur. Gerçek kullanımda mutlaka değiştirin.

## Foundry Local modu

Microsoft Foundry Local, modelleri cihaz üzerinde çalıştırır. İlk çalıştırmada modeller indirileceği için internet ve en az 8 GB RAM gerekir.

```bash
pip install -r requirements-foundry.txt
```

Sonra aşağıdaki değişkenleri etkinleştirin:

```bash
FOUNDRY_LOCAL_ENABLED=1
FOUNDRY_CHAT_MODEL=qwen2.5-0.5b
FOUNDRY_EMBEDDING_MODEL=qwen3-embedding-0.6b
```

Uygulama ilk soruda modelleri indirip yükler. Demo modu ile Foundry modu aynı arayüzü kullanır.

## Gerçek kaynak ekleme

1. Sağ üstteki **Yönetici girişi** düğmesine basın.
2. Yönetici anahtarını girin.
3. PDF, DOCX, TXT veya MD belgenizi seçin.
4. Kategori, geçerlilik dönemi ve resmî bağlantıyı girin.
5. Örnek demo kaynaklarını pasife alın veya silin.

Başlangıç bilgi tabanı 20 Ağustos 2026 tarihinde erişilen şu resmî İKÜ sayfalarından hazırlanmıştır:

- [İKÜ 2026-2027 Akademik Takvimi](https://www.iku.edu.tr/tr/akademik-takvim)
- [İKÜ Çift Ana Dal ve Yan Dal Programı](https://aday.iku.edu.tr/cift-anadal-cap-ve-yandal-programi)
- [2026-2027 Güz ÇAP ve Yandal Başvuruları](https://oidb.iku.edu.tr/tr/haberler/2026-2027-egitim-ve-ogretim-yili-cift-anadal-ve-yandal-basvurulari)
- [İKÜ Belge İşlemleri](https://oidb.iku.edu.tr/tr/belge-islemleri)

Tarih ve koşullar değişebileceğinden işlem öncesinde bağlantılı resmî sayfanın güncel sürümü kontrol edilmelidir.

## Test

```bash
python -m unittest discover -s tests -v
```

## Mimari

```mermaid
flowchart TD
    A[Öğrenci sorusu] --> B[Metin normalizasyonu]
    B --> C[Kaynak parçalarını getir]
    C --> D{Foundry Local aktif mi?}
    D -- Evet --> E[Embedding ile yeniden sırala]
    E --> F[Yerel LLM ile yanıt]
    D -- Hayır --> G[Kaynak alıntılı demo yanıtı]
    F --> H[Yanıt ve kaynaklar]
    G --> H
```

## Güvenlik ve üretim notları

- Yönetici anahtarı yalnızca demo/MVP için uygundur. Üniversite ortamında Microsoft Entra ID ile rol tabanlı kimlik doğrulama kullanılmalıdır.
- Dosya boyutu 8 MB ile sınırlıdır; uzantılar doğrulanır.
- Kaynak bağlantıları yalnızca yönetici tarafından eklenmelidir.
- Kişisel öğrenci verisi bu MVP kapsamında toplanmaz.
- Çok kullanıcılı büyük dağıtım için Foundry Local yerine sunucu odaklı bir model servisi değerlendirilmelidir.

## Lisans

Bu proje eğitim ve portföy kullanımı için hazırlanmıştır.
