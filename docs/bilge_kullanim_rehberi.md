# BİLGE'yi kendi projende kullan

[Teknik analiz](teknik_analiz.md) · [Çalışan kısa örnek](../examples/bilge_hizli_baslangic.py)

## Erişim

Model kapılıdır. [Hugging Face model sayfasında](https://huggingface.co/BILGEM-AI/Bilge-embedding-1B) hesabınla giriş yap, lisans ve erişim koşullarını kabul et. Aynı hesaba ait, bu modele okuma izni olan token ile terminalde `hf auth login` çalıştır. Token'ı kodda, repoda veya ekran görüntüsünde paylaşma. Dosya indirmede 401/403 alırsan hesabı, kabul durumunu ve token yetkisini kontrol et.

## Kurulum ve sürüm gereksinimleri

[Model kartı](https://huggingface.co/BILGEM-AI/Bilge-embedding-1B#requirements), `torch>=2.5.0`, `transformers>=4.57.1`, `sentence-transformers>=5.0.0` ister. Bu alt sınırlar model kartından alınmıştır; yeni sürümlerde kendi ortamını da doğrula. Bu repodaki gerçek koşunun sürümleri, cihazı ve model revizyonu `results/manifest.json` dosyasında ve [teknik analizin maliyet bölümünde](teknik_analiz.md#maliyet) kayıtlıdır.

```powershell
python -m pip install -r requirements-bilge.txt
hf auth login
python examples/bilge_hizli_baslangic.py
```

Uygulama ve analiz için:

```powershell
python -m pip install -r requirements-analysis.txt
.\scripts\run_all.ps1          # GPU'da vektörler + değerlendirme + 9 deney + grafikler + carousel
python -m streamlit run app.py
```

Ana sayfa demo günüdür; laboratuvar `http://localhost:8501/BILGE_Laboratuvari`, kendi Gmail aktarımın `http://localhost:8501/Gmail_Is_Plani` adresindedir.

## Hangi istem ne zaman?

Modelin yerleşik istem adlarını `prompt_name` ile seç. Aşağıdaki eşleme [model kartının Task prompts bölümüne](https://huggingface.co/BILGEM-AI/Bilge-embedding-1B#task-prompts) dayanır.

| Görev | Kullanım |
|---|---|
| Arama | Sorguya `encode_query`, belgelere `encode_document`; eşdeğer istemler `query` / `document` |
| İki metni karşılaştırma | İki tarafa da `sts` |
| Konu/tema kümeleri | `clustering` |
| Sınıflandırma | `classification`; embedding üretir, doğrudan sınıf adı üretmez |

`document` yapılandırmada tek boşluk içerir; metin istemsiz kodlanır. Düz `encode` için varsayılan istem yoktur. İndeks oluştururken ve sorgularken aynı model/istem düzenini koru. Simetrik karşılaştırmada iki tarafa aynı istem uygulanır. Özel istem yazmak zorunda değilsin.

## Sık hatalar

- **`trust_remote_code`:** Bu modelin Sentence Transformers yükleyicisi özel model kodu kullanır; `trust_remote_code=True` gerekir. Üretimde incelenen model revision'ını sabitlemek tekrarlanabilirliği artırır.
- **CPU'da bfloat16:** Kartın örneği bfloat16 kullanır; CPU desteği ve hızı donanıma bağlıdır. Uyum sorunu varsa `model_kwargs={"dtype": torch.float32}` kullan. Bu projede PowerShell için `$env:GIP_BILGE_DTYPE='float32'`. Hızlı örnek desteklenen CUDA üzerinde bfloat16, diğer durumda float32 seçer.
- **8192 token sınırı:** Karakter sayısı token sayısı değildir. İstem ve özel tokenlar dahil tokenizer ile say. Uzun metni paragraf/cümle sınırlarında, sınırın altında kalan ve gerektiğinde örtüşen parçalara ayır; her parçanın kaynak kimliğini sakla. Her parçayı kodla, aramada parçaları getir. Sessiz kırpma son bölümlerdeki bilgiyi kaybettirir. Kart, eğitimin daha kısa dizilerle yapıldığını da belirtir.
- **Normalizasyon ve kosinüs:** `normalize_embeddings=True` ile birim vektörlerin iç çarpımı kosinüse eşittir. Ham iç çarpımı normalize edilmemiş vektörlerde kosinüs diye sunma. Embedding'leri tam boyutta kullan; ilk boyutları keserek küçültme.
- **Eşik seçimi:** Skor olasılık veya kesin iş kimliği değildir. Kendi etiketli dev verinde istem/eşik seç, test verisini yalnız son değerlendirmede kullan. İş bazında ayır; aynı işin e-postalarını dev ve teste dağıtma. Model, istem, dtype veya metin işleme değiştiğinde yeniden doğrula. Bu demonun eşiğini başka alana doğrudan taşıma.
- **Önbellek:** Model dosyaları HF önbelleğinde, uygulama embedding'leri `.cache/` içinde tutulur. Model/dtype değiştirirken eski embedding önbelleğini yeniden üret; uygulamanın mevcut anahtarı yalnız metin ve isteme bağlıdır.

## Bu projede nasıl kullanıldı?

Konu ve gövde birleştirilir. `gip/text.py` firma adlarını değiştirir ve sipariş/talep referanslarını çıkarır. `gip/matchers.py` aynı maskeli metni BİLGE ile kodlar veya karşılaştırma için BM25 ile puanlar. `gip/engine.py` kronolojik gruplama yapar: aynı referans birleştirebilir, farklı referans/firma ayırabilir. Alanlar ve kanıt cümleleri ayrı kural tabanlı aşamada çıkarılır; embedding modeli son saat veya yanıt metni üretmez.

`scripts/extract_bilge.py` modeli GPU'da bir kez çalıştırır ve tüm vektörleri `results/embeddings/` altına yazar. `scripts/evaluate.py` istem × bağlantı türü × eşik seçimini yalnızca dev setinde yapar ve sonucu `results/thresholds.json` dosyasına yazar; demo, Gmail sayfası ve laboratuvar bu ayarı kullanır. Gruplamada üç kural iki yönteme de aynı uygulanır: aynı/farklı sipariş-talep numarası, farklı firma ve "kartta zaten son tarihli bir istek varken değişiklik bildirmeden yeni son tarihli istek getiren e-posta ayrı iştir". Laboratuvarın iki metin kararı bu kurallar uygulanmadan verilen bir benzerlik yorumudur.

## Lisans

Model **Bilge Community License 1.0** kapsamındadır; repo kodunun MIT lisansından ayrıdır. Kamuya açık ürün/hizmet veya model dağıtımında **[Built with Bilge](https://bilge.gov.tr/license)** bildirimi gösterilmelidir. Türetilen modelin adı kendi ayırt edici adınla başlamalı; Bilge ikincil konumda kullanılmalı ve resmî sürüm izlenimi verilmemelidir. Ayrıntılar ve adlandırma politikası için [resmî lisans metnini](https://bilge.gov.tr/license) incele.

Model kartı ve lisans bağlantıları 14 Aralık 2026 tarihinde kontrol edildi. Bu rehberdeki API/istem bilgileri model kartından; CPU seçimi, dev/test ayrımı ve parçalama önerileri bu projenin uygulama rehberliğinden gelir.
