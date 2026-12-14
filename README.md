# Günlük İş Planı

Türkçe iş e-postalarından yöneticinin günlük iş planını çıkaran Streamlit prototipi. Sabah gelen kutusunu açan yöneticiye üç soru üzerinden cevap verir:

- **Bugün** hangi işleri yapmam veya onaylamam gerekiyor?
- Hangi işler başkasından gelecek bir **yanıta bağlı**?
- Hangi işlerin **son tarihi** yeni bir e-postayla değişti?

Farklı göndericilerden ve farklı konu başlıklarıyla gelen ama aynı işe ait e-postalar, [BİLGE embedding modeli](https://huggingface.co/BILGEM-AI/Bilge-embedding-1B) ile anlamsal olarak eşleştirilir. İşin sahibi, son tarih, bağımlılık ve durum gibi alanlar ise ayrı bir aşamada, kaynak cümleden kural tabanlı olarak çıkarılır. Her alan, dayandığı e-postayı ve cümleyi gösterir.

> **Durum (bu sürüm):** Uygulama, değerlendirme ve testler BM25 moduyla çalıştırıldı ve doğrulandı. BİLGE modu kodda hazır, ancak geliştirme ortamından Hugging Face'e erişim yoktu. Bu yüzden **BİLGE için hiçbir skor üretilmedi**. BİLGE'yi çalıştırmak için aşağıdaki "BİLGE ile çalıştırma" bölümüne bakın.

![Başlangıç](docs/screenshots/uitest_1280x720_1_baslangic.png)

*Ekran görüntüleri arayüz testi modunda alınmıştır (kırmızı "UI TESTİ" etiketi): bu modda eşleştirme etiketlerden yapılır ve yalnızca kart akışını ve yerleşimi doğrulamak içindir. Gerçek BM25 modunun ekran görüntüleri `docs/screenshots/bm25_*` dosyalarındadır.*

## Kurulum

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Tarayıcıda `http://localhost:8501` açılır. BİLGE kurulu ya da erişilebilir değilse uygulama, ekranda açıkça **"BM25 · kelime tabanlı mod"** yazarak çalışır.

### BİLGE ile çalıştırma

Model kapılıdır (gated): Hugging Face'te giriş yapıp lisansı ve kabul edilebilir kullanım koşullarını onaylamanız gerekir.

```bash
pip install -r requirements-bilge.txt     # torch>=2.5.0, transformers>=4.57.1, sentence-transformers>=5.0.0
hf auth login                             # token'ı repoya YAZMAYIN; HF önbelleğinde kalır
python scripts/evaluate.py --method all   # eşiği dev setinde ayarlar, test sonuçlarını yazar
streamlit run app.py                      # GIP_MATCHER=auto (varsayılan) BİLGE'yi dener
```

- `GIP_MATCHER=bilge|bm25|auto` yöntem seçer. `auto`, BİLGE yüklenemezse BM25'e düşer ve nedenini üst banttaki "?" simgesinde gösterir.
- CPU'da bfloat16 yavaşsa: `GIP_BILGE_DTYPE=float32`.
- Embedding'ler `.cache/` altında önbelleğe alınır. Model ağırlıkları repoya eklenmez.

**Model kartına göre kullanım:** `SentenceTransformer("BILGEM-AI/Bilge-embedding-1B", trust_remote_code=True, model_kwargs={"dtype": torch.bfloat16})`, ortalama havuzlama ve L2 normalizasyonu. Kart, sorgular için `query`, belgeler için istemsiz `document` ile birlikte `sts`, `classification` ve `clustering` istemlerini de listeler. E-posta–e-posta eşleştirmesi simetrik bir benzerlik görevi olduğu için iki tarafta da `prompt_name="sts"` kullanılır. Skor kosinüs benzerliğidir. `GIP_BILGE_PROMPT=clustering` ile değiştirilebilir. Bu seçim BİLGE erişimi olmadan doğrulanamadı.

## Nasıl çalışır

```
e-posta ─► alan çıkarımı (gip/extract.py)      istek · son tarih · değişiklik · bağımlılık · kanıt cümlesi
       └─► eşleştirme (gip/matchers.py)        BİLGE kosinüs  |  BM25 (karşılaştırma)
              + metadata kuralları (gip/engine.py, iki yönteme de aynı)
                 · aynı sipariş/talep no → birleştir · farklı no → ayrı tut
                 · farklı firma → ayrı tut
                 · firma adı ve numaralar eşleştirme metninden maskelenir:
                   aynı firmanın geçmesi tek başına birleştirmeye yetmez
       └─► iş kartı (gip/engine.py)            güncel/önceki son saat, durum, beklenen belge, önerilen takip
```

- **Son tarih değişikliği** yalnızca kaynak cümle bunu destekliyorsa uygulanır ("çektik", "ertelendi", "artık" + son saat ifadesi). Değişiklik ifadesi olmayan farklı bir tarih karta uygulanmaz, "uygulanmadı" olarak kanıtlarda listelenir.
- **Belirsiz eşleşmeler** ("İncelenecek eşleşmeler") ve **hiçbir işe bağlanamayan son saat değişiklikleri** arayüzde incelemeye açılır. Kullanıcı birleştirme ya da ayrı tutma kararını verebilir.
- **Önerilen takip** e-postadan gelmez: açık bağımlılığı olan ve bugün saatli son tarihi olan işlerde, son saatten 1 saat önce önerilir ve ayrı etiketle gösterilir.
- Girdi e-postalarında beklenen sonuç ya da grup kimliği yoktur. Etiketler yalnızca `data/labels/gold_groups.json` içindedir ve uygulama bu dosyayı okumaz (tek istisna, aşağıdaki arayüz testi modudur).

## Veri

`data/emails.json` içinde kurgusal **Atlas Endüstri A.Ş.** için 28 e-posta vardır. Demo günü 15 Aralık 2026, saat dilimi Europe/Istanbul'dur. Veri setinde bilgi amaçlı mesajlar, açık tarih içermeyen işler, farklı ifadelerle anlatılan aynı iş, aynı tedarikçiye ait farklı işler (Tedarikçi B: teklif onayı / SAS-2026-0418 siparişi / bakım sözleşmesi) ve son tarihi değişen işler bulunur.

Ana senaryo:

| Saat | Gönderen | Konu | Rolü |
|---|---|---|---|
| 08.12 | Satın Alma | Teklif değerlendirmesi | İstek + son saat 16.00 |
| 08.34 | Finans | Eksik revizyon | Bağımlılık: revize teklif |
| 08.40 | Depo ve Lojistik | Tedarikçi B sipariş onayı | Aynı tedarikçi, **farklı sipariş** (SAS-2026-0418) |
| 08.51 | Satın Alma | Saat güncellemesi | Son saat 16.00 → 14.00 ("Yeni e-postayı göster") |

## Değerlendirme

```bash
python scripts/evaluate.py --method all     # ya da --method bm25 / --method bilge
pytest -q                                   # kart mantığı testleri
```

- Etiketli gruplar **dev** (13 e-posta) ve **test** (15 e-posta) olarak ayrılmıştır. Aynı işe ait e-postalar iki sete dağılmaz.
- Eşik yalnızca dev setinde seçilir (çift bazında en yüksek F1), sonuç test setinde raporlanır.
- İki yönteme de aynı numara/firma kuralları ve aynı maskelenmiş metin uygulanır. Fark yalnızca eşleştirme yönteminden gelir.
- Çıktılar: `results/<yöntem>_report.md|json` (doğru, yanlış ve kaçırılan çiftler, P/R/F1, senaryo doğrulamaları) ve `results/thresholds.json`.

### Ölçülen sonuçlar

> Küçük ve kurgusal bir veri seti (28 e-posta, test setinde 7 doğru çift). Sonuçlar genelleme iddiası taşımaz.

| Yöntem | Eşik (dev) | Test precision | Test recall | Test F1 | Ana senaryo doğrulamaları |
|---|---|---|---|---|---|
| BM25 (konu + gövde, F5 kökleme) | 0.2224 | 1.00 | 0.43 | 0.60 | 3/10 geçti |
| BİLGE (Bilge-embedding-1B) | — | — | — | — | **ölçülmedi:** ortamdan Hugging Face erişimi yok |

BM25 hata örnekleri (`results/bm25_report.md`):
- **Kaçırılan:** "Teklif değerlendirmesi" (08.12) ↔ "Eksik revizyon" (08.34), skor 0.07. Ana senaryonun iki e-postası ortak kelime içermediği için birleşmedi. Bu nedenle BM25 modunda 08.51 e-postası ayrı bir karta düşer ve "Hangi işe ait? İnceleyin" olarak işaretlenir.
- **Kaçırılan:** "Toplantı salonu klima arızası" ↔ "B-204 soğutma sorunu", skor 0.09 (eş anlamlı anlatım).
- Test setinde yanlış birleştirme olmadı. Doğru birleştirilen 3 çiftten biri (SAS-2026-0418) sipariş numarası kuralıyla birleşti. Bu kural iki yöntemde de ortaktır.
- Farklı sipariş (SAS-2026-0418) ve sonradan gelen alakasız, tarihli e-postalar teklif kartını değiştirmedi (geçti).

BİLGE erişimi sağlandığında aynı komut, BİLGE satırını ve hata örneklerini `results/bilge_report.md` içinde üretir.

## Arayüz ve demo kaydı

```bash
streamlit run app.py
python scripts/screenshots.py --url http://localhost:8501 --tag bilge   # 1280×720 ve 1920×1080 kontrolü
```

30–45 saniyelik kayıt (tarayıcıyı 1280×720 ya da 1920×1080 tam ekran açın, BİLGE modunda):

1. Açılış: kartta **16.00** ve **"Revize teklif bekleniyor"** görünür (≈5 sn).
2. **Yeni e-postayı göster** → solda 08.51 "Saat güncellemesi" vurgulanır, kart yerinde kalır, **14.00** ve "Son saat güncellendi · 16.00 → 14.00" satırı çıkar (≈10 sn).
3. **Kaynağı göster** → soldaki kaynak e-postada değişikliğe dayanak olan cümle işaretlenir. Kartın altında her alanın kanıtı listelenir (≈10 sn).
4. **Yanıt bekliyor** ve **Tarihi değişenler** sekmelerine kısaca geçin (≈8 sn).
5. **Demoyu sıfırla** (≈3 sn).

`GIP_UI_TEST=1 streamlit run app.py` arayüz testi modunu açar. Bu modda eşleştirme etiket dosyasından yapılır ve ekranda kırmızı "UI TESTİ" etiketi görünür. **Bu modda paylaşım videosu kaydetmeyin**: gösterilen eşleşme gerçek bir yöntemin sonucu değildir.

## Kapsam dışı (MVP)

Gmail/Outlook bağlantısı, otomatik e-posta gönderimi ve takvime yazma bu sürümde yoktur. Uygulama yalnızca yerel örnek veriyle çalışır.

## Lisans ve atıf

- Bu reponun kodu: MIT (bkz. `LICENSE`).
- **BİLGE modeli** bu repoya dahil değildir. Model, TÜBİTAK BİLGEM tarafından **Bilge Community License 1.0** (`bilge-community-1.0`) ile yayımlanır. Lisans Apache 2.0'ı ek koşullarla birlikte içerir ve ayrı bir marka/adlandırma politikası vardır: <https://bilge.gov.tr/license>. Modeli kullanmadan önce lisansı ve kabul edilebilir kullanım koşullarını Hugging Face sayfasında kabul edin. Ürün ya da paylaşımda "BİLGE" adını kullanmadan önce adlandırma politikasını kontrol edin.
- BİLGE modunda: **Built with Bilge.**
- Model kartı: <https://huggingface.co/BILGEM-AI/Bilge-embedding-1B>

```bibtex
@misc{bilge2026,
  title     = {Bilge: A Family of Turkish-First Large Language Models},
  author    = {{TÜBİTAK BİLGEM Bilge Team}},
  publisher = {TÜBİTAK BİLGEM},
  year      = {2026}
}
```
