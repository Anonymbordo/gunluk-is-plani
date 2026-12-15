# Günlük İş Planı

## BİLGE rehberi ve teknik rapor

| Görsel rehber · 8 sayfa | Teknik rapor · 10 sayfa |
| :---: | :---: |
| [<img src="docs/figures/BILGE_Karusel.png" alt="Görsel rehberin kapağı" height="300">](docs/BILGE_Karusel.pdf) | [<img src="docs/figures/BILGE_Teknik_Rapor.png" alt="Teknik rapordan katman analizi ve ROC-AUC grafiği" height="300">](docs/BILGE_Teknik_Rapor.pdf) |
| **[PDF’yi aç](docs/BILGE_Karusel.pdf)** · [PDF’yi indir](https://github.com/Anonymbordo/gunluk-is-plani/raw/refs/heads/main/docs/BILGE_Karusel.pdf) | **[PDF’yi aç](docs/BILGE_Teknik_Rapor.pdf)** · [PDF’yi indir](https://github.com/Anonymbordo/gunluk-is-plani/raw/refs/heads/main/docs/BILGE_Teknik_Rapor.pdf) |

Gmail’e “Saat Güncelleme” başlıklı bir mesaj geldiğinde hangi teklif kartı değişmeli? Bu projede [TÜBİTAK BİLGEM’in Bilge-embedding-1B modeli](https://huggingface.co/BILGEM-AI/Bilge-embedding-1B) mesajların anlam yakınlığını ölçüyor. Uygulama referansları ayrıca kontrol ediyor ve güncellenen saati kaynak e-postayla birlikte gösteriyor.

Videoda son saat **11.30 → 02.30**, kurgusal değerlendirme senaryosunda **16.00 → 14.00** olarak değişiyor. Ölçümler 28 kurgusal e-postaya ait. Geliştirme setinde 13, test setinde 15 mesaj var.

**[Deneyler ve grafikler](docs/teknik_analiz.md)** · [BİLGE'yi kendi projende kullan](docs/bilge_kullanim_rehberi.md) · [Gmail aktarımı](docs/gmail_mcp.md) · [Test sonuçları](results/bilge_report.md)

Built with Bilge

**[Gmail panelini kur](docs/gmail_paneli.md)** · [Tarayıcı eklentisi](gmail_extension/) · [Yerel sunucu](gip/agent_server.py) · [Sesli asistan kodu](gip/assistant/)

Türkçe iş e-postalarından yöneticinin günlük iş planını çıkaran Streamlit prototipi. Sabah gelen kutusunu açan yöneticiye üç soruyla cevap verir:

- **Bugün** hangi işleri yapmam veya onaylamam gerekiyor?
- Hangi işler başkasından gelecek bir **yanıta bağlı**?
- Hangi işlerin **son tarihi** yeni bir e-postayla değişti?

Farklı kişilerden ve farklı konu başlıklarıyla gelen ama aynı işe ait e-postalar [BİLGE embedding modeli](https://huggingface.co/BILGEM-AI/Bilge-embedding-1B) (TÜBİTAK BİLGEM) ile anlamsal olarak eşleştirilir. İşin sahibi, son tarih, bağımlılık ve durum ayrı bir aşamada kaynak cümleden kural tabanlı çıkarılır; kartta her bilginin dayandığı e-posta ve cümle görünür.

Projenin ikinci yarısı BİLGE'nin içini açan bir **teknik analizdir**: tokenizer'ın Türkçe'yi nasıl böldüğü, havuzlama, katman katman anlam, istemler, embedding uzayının geometrisi ve kümeleme. Deneyler, *Hands-On Large Language Models* (Bölüm 1–5) kavramları üzerine kuruludur.

> Sonuçlar 28 e-postalık **küçük ve kurgusal** bir veri setine dayanır (dev 13 / test 15). Eğilim gösterir, genelleme iddiası taşımaz.

## Hızlı başlangıç

```powershell
python -m venv .venv; .venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

- **Ana sayfa:** gelen kutusu görünümünde kurgusal demo günü (15 Aralık 2026, Europe/Istanbul): solda klasörler (Bugün / Yanıt bekliyor / Tarihi değişenler / Bilgi amaçlı) ve BİLGE iş kartı etiketleri, ortada e-postalar, sağda seçilen e-postanın iş kartı ve kaynak cümlesi. Eski iki sütunlu ekran: `/?mode=klasik`. Repodaki `results/embeddings/` vektörleri GPU'da BİLGE ile üretildiği için demo **GPU'suz makinede de gerçek BİLGE skorlarıyla** açılır; her e-postanın metni SHA-1 ile kontrol edilir, metin değişmişse vektör kullanılmaz.
- **BİLGE Laboratuvarı** (`/BILGE_Laboratuvari`): iki metnin benzerliği, tokenizer karşılaştırması, analiz grafikleri. Canlı model gerekir.
- **Gmail İş Planı** (`/Gmail_Is_Plani`): kendi e-postaların, son Gmail MCP aktarımından. Ayrıntı: [docs/gmail_mcp.md](docs/gmail_mcp.md).

Yöntem sırası: GPU'da üretilmiş BİLGE vektörleri → canlı BİLGE modeli → BM25. Üst bantta aktif yöntem, istem, bağlantı türü ve eşik yazar. "BİLGE ile eşleştirildi" yalnızca BİLGE gerçekten kullanıldığında görünür. `GIP_MATCHER=bm25` karşılaştırma yöntemini zorlar.

## BİLGE ile tüm deneyleri yeniden üretme

Model kapılıdır: Hugging Face'te lisansı ve kullanım koşullarını kabul et, sonra:

```powershell
pip install -r requirements-analysis.txt   # torch>=2.5.0, transformers>=4.57.1, sentence-transformers>=5.0.0 + analiz
hf auth login                              # token'ı repoya yazma
powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1     # macOS/Linux: ./scripts/run_all.sh
```

| Adım | Betik | GPU | Çıktı |
|---|---|---|---|
| 1 | `scripts/extract_bilge.py` | evet | `results/embeddings/*.npz`, `results/extract/tokenizers.json`, `results/manifest.json` |
| 2 | `scripts/evaluate.py` | hayır | `results/{bilge,bm25}_report.{md,json}`, `results/thresholds.json` |
| 3 | `scripts/experiments/run_experiments.py` | hayır | `docs/teknik_analiz.md`, `docs/figures/*.png`, `results/experiments.json` |
| 4 | `scripts/experiments/linkedin.py` | hayır | `docs/linkedin/*.png` (1080×1350), `docs/linkedin/carousel.pdf` |
| 5 | `pytest -q` | hayır | testler |

GPU'suz makinede 2–5. adımlar: `scripts\run_all.ps1 -SkipGpu`. Ekran kontrolü de istenirse `-Screenshots`.

## Nasıl çalışır

```
e-posta ─► alan çıkarımı (gip/extract.py)     istek · son tarih · değişiklik · bağımlılık · kanıt cümlesi
       └─► eşleştirme (gip/matchers.py)       BİLGE kosinüs  |  BM25 (karşılaştırma)
              + kurallar (gip/engine.py, iki yönteme de aynı)
                 · aynı sipariş/talep no → birleştir · farklı no → ayrı tut
                 · farklı firma → ayrı tut; firma adı ve numaralar eşleştirme metninden maskelenir
                 · kartta son tarihli bir istek varken, değişiklik bildirmeden yeni son tarihli
                   istek getiren e-posta ayrı iştir
                 · bağlantı türü (single / average / complete) ve eşik dev setinde seçilir
       └─► iş kartı                           güncel/önceki son saat, durum, beklenen belge, önerilen takip
```

- **Son tarih değişikliği** yalnızca kaynak cümle destekliyorsa uygulanır ("çektik", "ertelendi", "artık" + son saat ifadesi). Desteklemeyen farklı tarih kanıtlarda "uygulanmadı" olarak görünür.
- **Belirsiz eşleşmeler** ve **bağlanamayan son saat değişiklikleri** arayüzde incelemeye açılır; kullanıcı birleştir/ayrı tut kararını verebilir.
- **Önerilen takip** e-postadan gelmez; açık bağımlılığı ve bugün saatli son tarihi olan işlerde son saatten 1 saat önce önerilir ve ayrı etiketle gösterilir.
- Girdi e-postalarında beklenen sonuç ya da grup kimliği yoktur. Etiketler yalnızca `data/labels/gold_groups.json` içindedir; uygulama bu dosyayı okumaz (tek istisna, kırmızı etiketli `GIP_UI_TEST=1` arayüz testi modu).

## Değerlendirme protokolü

- Etiketli gruplar **dev** (13 e-posta) ve **test** (15 e-posta) olarak ayrıldı; aynı işin e-postaları iki sete dağılmaz.
- Her aday ayar (BİLGE: istem × bağlantı türü; BM25: bağlantı türü) için eşik **yalnızca dev'de** seçilir: en yüksek çift F1'ini veren en geniş eşik platosunun ortası.
- Adaylar arasında da yalnızca dev'e bakılır: önce dev F1, eşitlikte daha geniş plato (eşiğe daha az duyarlı ayar), sonra sabit sıra.
- Test yalnızca kilitlenen ayarla raporlanır; diğer adayların test sonuçları ayrı bir **ablasyon** tablosundadır.
- **İstem:** görev tanımına göre sabit: model kartındaki `clustering` istemi ("Verilen metnin konusunu veya temasını belirleyin"). Dev seti istemler arasında ayrım yapamadı (sts, clustering, document, query dev F1 1.0); diğer istemler ablasyon olarak raporlanır.
- **Şeffaflık notu:** "ayrı son tarihli istek" kuralı ve eşitlikte plato genişliği kuralı, BİLGE'nin ilk koşusunda test ablasyonu ve demo hataları görüldükten sonra eklendi. Bu yüzden test sayıları tamamen bağımsız bir tahmin değildir; bağımsız doğrulama için yeni, kör yazılmış bir test seti gerekir.

## Ölçülen sonuçlar

Sayılar `results/bilge_report.md` ve `results/bm25_report.md` dosyalarındadır ve `run_all` her çalıştığında yeniden üretilir. Ayrıntılı deneyler: [docs/teknik_analiz.md](docs/teknik_analiz.md).

<!-- SONUCLAR -->
| Yöntem | Seçilen ayar (dev) | Test P | Test R | Test F1 | Senaryo kontrolleri |
|---|---|---|---|---|---|
| BİLGE (Bilge-embedding-1B) | istem `clustering` (görev tanımı), single bağlantı, eşik 0.736 | 0.58 | 1.00 | 0.74 | 11/11 |
| BM25 (konu + gövde, F5 kökleme) | single bağlantı, eşik 0.254 | 1.00 | 0.29 | 0.44 | 4/11 |

**İki yanlış kart kararı, beş hatalı çift.** Sipariş onayı ve proforma faturanın bulunduğu karta önce bakım sözleşmesi, sonra haftalık satın alma özeti eklendi. Tek bağlantı yönteminde kartın bir üyesiyle eşiği aşmak yeterliydi. İlk ekleme iki, ikincisi üç hatalı çift oluşturdu. Beş çiftin üçünün kendi skoru eşik altındaydı.

BİLGE ile 7 doğru çiftin tamamı bulundu. BM25 yanlış birleştirme yapmadı ancak 5 doğru çifti kaçırdı. İki yöntemin doğruluğu da 100/105. İlk test karşılaştırması görüldükten sonra eşitlik kuralı değiştiği için sonuçlar keşif amaçlıdır.

<!-- /SONUCLAR -->

## Gmail paneli ve sesli asistan

[Gmail eklentisi](gmail_extension/) gelen kutusundaki mesajları [yerel sunucuya](gip/agent_server.py) iletir. Eşleştirme için BİLGE kullanılır. Model yüklenemezse panel BM25’e geçtiğini belirtir. Asistan karttaki bilgileri Türkçe bir şablona yerleştirir. Varsayılan ayarda yalnızca altyazı gösterilir.

**[Gmail için kurulum, ses seçenekleri ve gizlilik](docs/gmail_paneli.md)**

Streamlit demosunda gerçek bir posta hesabı gerekmez. Kurulumdan sonra kurgusal mesajların konuşma metinlerini üretmek için şu komutu çalıştırın.

```bash
python scripts/assistant_demo.py --model none --no-voice
```

İsteğe bağlı yerel ses üretimi için kendi kaydınızı ve birebir dökümünü `.private/voice/reference.wav` ve `.private/voice/reference.txt` yollarına koyun. `python -m pip install -r requirements-voice.txt` ardından `python scripts/assistant_demo.py --model none` çalıştırın. Demo, üretilen sesleri `.private/voice_cache/` dizininden okur. Referans ses ve hesap bilgileri dağıtıma dahil değildir.


## Demo kaydı (30–45 sn)

`streamlit run app.py`, tarayıcıyı 1280×720 ya da 1920×1080 tam ekran aç; üst bantta **"Eşleştirme: BİLGE"** yazdığını kontrol et.

1. Açılış: kartta **16.00** ve **"Revize teklif bekleniyor"** (≈5 sn).
2. **Yeni e-postayı göster** → 08.51 e-postası solda vurgulanır; aynı kart **14.00** olur, "Son saat güncellendi · 16.00 → 14.00" (≈10 sn).
3. **Kaynağı göster** → değişikliğin dayandığı cümle işaretlenir; kartın altında her alanın kanıtı (≈10 sn).
4. **Yanıt bekliyor** ve **Tarihi değişenler** görünümleri (≈8 sn).
5. **Demoyu sıfırla** (≈3 sn).

`GIP_UI_TEST=1` arayüz testi modudur (etiketten eşleştirme, kırmızı "UI TESTİ" etiketi): bu modda paylaşım videosu kaydetme.

## Veri

`data/emails.json`: kurgusal **Atlas Endüstri A.Ş.** için 28 e-posta. Bilgi amaçlı mesajlar, açık tarih içermeyen işler, farklı ifadelerle anlatılan aynı iş, aynı tedarikçiye ait farklı işler (Tedarikçi B: teklif onayı / SAS-2026-0418 siparişi / bakım sözleşmesi) ve son tarihi değişen işler içerir. `data/scenario_extra.json`: yalnızca doğrulamada kullanılan iki "sonradan gelen alakasız" e-posta.

## Kapsam dışı

Otomatik e-posta gönderimi ve takvime yazma yoktur. Gmail sayfası salt okunur bir aktarım kullanır.

## Lisans ve atıf

- Bu reponun kodu: MIT (`LICENSE`).
- **BİLGE modeli** repoya dahil değildir; TÜBİTAK BİLGEM tarafından **Bilge Community License 1.0** ile yayımlanır (Apache 2.0 + ek koşullar, ayrı marka/adlandırma politikası): <https://bilge.gov.tr/license>. `results/embeddings/` altındaki vektörler modelin bu kurgusal e-postalar için ürettiği çıktılardır.
- **Built with Bilge.** Model kartı: <https://huggingface.co/BILGEM-AI/Bilge-embedding-1B>

```bibtex
@misc{bilge2026,
  title     = {Bilge: A Family of Turkish-First Large Language Models},
  author    = {{TÜBİTAK BİLGEM Bilge Team}},
  publisher = {TÜBİTAK BİLGEM},
  year      = {2026}
}
```
