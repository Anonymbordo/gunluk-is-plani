# BİLGE teknik analizi

[Kullanım rehberi](bilge_kullanim_rehberi.md) · Üretim: `scripts/run_all.ps1` (ya da `.sh`) · Ham sayılar: `results/experiments.json`, `results/*_report.json`, `results/manifest.json`

> Küçük ve kurgusal veri seti (28 e-posta; dev 13 / test 15). Sonuçlar eğilim gösterir, genelleme iddiası taşımaz.

## Bulgular

1. **Gruplama (test):** BİLGE F1 0.737 (P 0.583, R 1.0) · BM25 F1 0.444 (P 1.0, R 0.286). Ana senaryo kontrolleri: BİLGE 11/11, BM25 4/11.
2. **Kelime örtüşmesi az, anlam aynı:** Teklif değerlendirmesi ↔ Eksik revizyon çiftinde BİLGE 0.742, BM25 0.089 (BİLGE eşiği 0.736).
3. **Tokenizer:** BİLGE kelime başına 1.535 belirteç kullanıyor; GPT-2 3.892 ([E7](#e7)).
4. **Katmanlar:** ayrım gücü (dev AUC) katman 0'da 0.852; en yüksek değer 0.988, katman 7, 15, 16 eşit; son katman 0.988. Ara katmanlarda (10–12) bir düşüş var ([E8](#e8)).
5. **Geometri:** iki rastgele e-postanın ortalama benzerliği 0.63; aynı iş çiftlerinin en düşüğü 0.73, farklı iş çiftlerinin en yükseği 0.88. Tek eşik yetmiyor; numara/firma/istek kuralları bu yüzden gerekli ([E9](#e9)).

<a id="e1"></a>
## E1 — Temsil modeli vs temel model

**Ders bağlantısı:** Bölüm 1 (temsil ve üretken modeller) ve Bölüm 3 (dikkat maskesi).

**Hipotez:** Nedensel maskesi kaldırılıp kontrastif eğitilen embedding modeli, aynı tabandan gelen temel modelin ortalama havuzlamasından daha iyi ayırır.

**Yöntem:** Temel model kimliği model kartının base_model alanından alındı (—). Her iki model için maskeli metinlerin son katman ortalaması; aynı dev-eşik protokolü.

**Sonuç:** çalıştırılamadı: Model kartında base_model alanı yok. Kart BİLGE-1B-Base'den türetildiğini yazıyor; bu temel model henüz yayımlanmadı, bu yüzden E1 çalıştırılamadı.

---

<a id="e2"></a>
## E2 — Havuzlama

**Ders bağlantısı:** Bölüm 3 (Transformer çıktısından tek vektöre).

**Hipotez:** Ortalama havuzlama, tek belirteç (ilk/son) vektöründen daha iyi ayırır; model kartı da ortalamayı önerir.

**Yöntem:** transformers ile son gizli durumlar alındı; dört havuzlama varyantı L2-normalize edildi. Ortalamanın sentence-transformers çıktısıyla aynı olduğu kosinüsle doğrulandı.

![](figures/e2_havuzlama.png)

Doğrulama (sentence-transformers ile kosinüs): `{'cos_mean_all_vs_sentence_transformers': 1.000412, 'cos_mean_noprompt_vs_sentence_transformers': 0.992389}`

| Havuzlama | Dev AUC | Test AUC | Dev F1 | Test F1 |
|---|---|---|---|---|
| Ortalama (tüm belirteçler) | 0.9884 | 0.965 | 1.0 | 0.737 |
| Ortalama (istem hariç) | 0.9884 | 0.9563 | 1.0 | 0.714 |
| İlk belirteç | 0.9977 | 0.9592 | 1.0 | 0.714 |
| Son belirteç | 0.9861 | 0.9563 | 1.0 | 0.737 |

**Yorum:** Çift yönlü dikkatte her belirteç tüm metni görür; ortalama, bu bağlamsal bilgiyi tek bir belirtecin konumuna bağlı kalmadan toplar.

**Sınırlama:** Tek istem ('clustering') ve tek veri seti.

> Küçük ve kurgusal veri seti (28 e-posta; dev 13 / test 15). Sonuçlar eğilim gösterir, genelleme iddiası taşımaz.

---

<a id="e3"></a>
## E3 — Türkçe tokenizasyon (BİLGE)

**Ders bağlantısı:** Bölüm 2 (belirteçler ve gömmeler).

**Hipotez:** Türkçe odaklı bir tokenizer, eklemeli kelimeleri az parçaya böler.

**Yöntem:** BİLGE tokenizer'ı ile konu+gövde metinleri özel belirteçsiz kodlandı. BM25'in F5 köklemesiyle karşılaştırıldı.

![](figures/e3_bilge_token_sayilari.png)

Sözlük 144,000 · toplam 1079 belirteç / 703 kelime · kelime başına **1.535** · e-posta başına ort. 36.6, en çok 53.

| İfade | BİLGE belirteçleri | BM25 (F5) |
|---|---|---|
| onaylayabilir misin | on · ay · layabilir ·  misin | onayl · misin |
| 14.00'e çektik | 14 · . · 00 · 'e ·  çektik | 14 · 00 · çekti |
| Tedarikçi B'nin | Ted · arik · çi ·  B · 'nin | tedar |
| revize fiyat teklifi | rev · ize ·  fiyat ·  teklifi | reviz · fiyat · tekli |
| TLP-2026-0931 | TL · P · - · 202 · 6 · - · 093 · 1 | tlp · 2026 · 0931 |
| imzalamanız gerekiyor | im · zal · amanız ·  gerekiyor | imzal · gerek |

**Yorum:** BM25 kökleme ile kelimeyi kırpar ve anlamı kaybeder; tokenizer ise kelimeyi alt parçalara böler, anlamı bağlamsal gömmeler kurar.

**Sınırlama:** Belirteç sayısı tek başına kaliteyi göstermez.

> Küçük ve kurgusal veri seti (28 e-posta; dev 13 / test 15). Sonuçlar eğilim gösterir, genelleme iddiası taşımaz.

---

<a id="e4"></a>
## E4 — Talimatlı embedding (istemler)

**Ders bağlantısı:** Bölüm 2 (gömmeler) · model kartındaki istemler.

**Hipotez:** Aynı model, farklı talimatla farklı bir benzerlik geometrisi üretir.

**Yöntem:** Her istem için maskeli metinler kodlandı; seçim evaluate.py'de yalnızca dev F1 ile yapıldı.

![](figures/e4_istemler.png)

| İstem | Dev AUC | Test AUC | Dev F1 (en iyi bağlantı) |
|---|---|---|---|
| sts | 0.9838 | 0.9009 | 1.0 |
| clustering ✓ | 0.9884 | 0.9665 | 1.0 |
| document | 0.9977 | 0.9577 | 1.0 |
| query | 0.9977 | 0.9636 | 1.0 |

**Yorum:** Uygulamada 'clustering' kullanılıyor (dev seçimi). 'query' simetrik bir görevde ablasyondur; gerçek aramada query/document asimetrisi kullanılır.

**Sınırlama:** Dev seti 13 e-posta; birkaç istem dev'de eşit kalabiliyor.

> Küçük ve kurgusal veri seti (28 e-posta; dev 13 / test 15). Sonuçlar eğilim gösterir, genelleme iddiası taşımaz.

---

<a id="e5"></a>
## E5 — Embedding + sınıflandırıcı ve metrikler

**Ders bağlantısı:** Bölüm 4 (sınıflandırma, karışıklık matrisi, accuracy'nin yetersizliği).

**Hipotez:** Kosinüse ek öznitelikler (departman, zaman farkı) ayrımı artırır; accuracy bu dengesiz görevde yanıltıcıdır.

**Yöntem:** Çift öznitelikleri: kosinüs, aynı departman, log(1+saat farkı). Lojistik regresyon (class_weight=balanced), dev'de katmanlı çapraz doğrulama, test'te rapor.

![](figures/e5_metrikler.png)

Dev çiftleri 78 (pozitif 6) · test 105 (pozitif 7).

- Dev AUC: kosinüs 0.9884 · lojistik regresyon (ÇD) 0.9282
- Test AUC: kosinüs 0.9665 · lojistik regresyon 0.898
- Test (0.5 eşiği): P 0.111, R 0.143, F1 0.125, accuracy 0.867
- Her çifte 'ayrı' diyen model: accuracy **0.933**, F1 0
- Katsayılar: {'kosinüs': 2.784, 'aynı departman': 2.134, 'log(1+saat farkı)': -0.292}

**Yorum:** Pozitif çift oranı çok düşük; bu yüzden F1, precision ve recall raporlanıyor. Sınıflandırıcı küçük veride ezberlemeye açık, bu yüzden uygulamada eşik + kurallar korunuyor.

**Sınırlama:** Dev'de yalnızca 6 pozitif çift var; katsayılar kararsızdır.

> Küçük ve kurgusal veri seti (28 e-posta; dev 13 / test 15). Sonuçlar eğilim gösterir, genelleme iddiası taşımaz.

---

<a id="e6"></a>
## E6 — Kümeleme ve konu modelleme

**Ders bağlantısı:** Bölüm 5 (kümeleme, c-TF-IDF / BERTopic mantığı).

**Hipotez:** Saf kümeleme (kural yok), aynı firmanın farklı işlerini ayırmakta zorlanır; metadata kuralları bunu tamamlar.

**Yöntem:** Aynı vektörlerle aglomeratif (ortalama bağlantı, mesafe eşiği dev'de) ve HDBSCAN; uygulamanın artımlı yöntemiyle aynı çift metrikleri. Kartlar için c-TF-IDF anahtar kelimeleri.

![](figures/e6_izdusum.png)

| Yöntem | Dev F1 | Test P | Test R | Test F1 | Not |
|---|---|---|---|---|---|
| Artımlı eşik (uygulama) | 1.0 | 0.583 | 1.0 | 0.737 | single bağlantı, eşik 0.736319 |
| Aglomeratif (ortalama, kural yok) | 0.923 | 0.571 | 0.571 | 0.571 | mesafe eşiği 0.220 (dev) |
| HDBSCAN (min_cluster_size=2) | 0.923 | 0.455 | 0.714 | 0.556 | parametre ayarı yok |

**c-TF-IDF anahtar kelimeleri (uygulamanın kartları):**

| Kart başlığı (kural tabanlı) | E-postalar | c-TF-IDF ilk 5 |
|---|---|---|
| Denetim belgelerini paylaş | e01, e20 | denetim, süreci, denetimi, kayıtları, formları |
| Rulman partisinin kabul kararını ver | e03, e14, e26 | raporu, rulman, uygunsuzluk, kabul, kararını |
| İki dizüstü bilgisayar talebini onayla | e05, e18 | bilgisayar, iki, dizüstü, ocakta, tedariki |
| Servis bedeli için onay ver | e06, e10 | toplantı, servis, soğutma, salonu, klima |
| Tedarikçi A fiyat listesine yorumlarınızı ilet | e07, e27 | ocak, fiyat, artış, yorumlarınızı, kalem |
| Bütçe sunumunun tedarik zinciri slaytlarını gönder | e08, e12 | bütçe, sunumu, zinciri, kur, tedarik |
| Tedarikçi B teklifini onayla | e09, e17, e28 | teklifini, revize, teklifi, tedarikçi, değerlendirmesi |
| Hızlı Nakliyat sözleşmesini imzala | e13, e24 | hızlı, nakliyat, taşıma, imzalı, sözleşmesinin |
| Tedarikçi B güncel sipariş formunu onayla | e19, e21, e23, e25 | sipariş, sas, bakım, numaralı, proforma |

**Yorum:** İzdüşüm, aynı tedarikçinin işlerinin uzayda yakın düştüğünü gösteriyor: anlamsal benzerlik iş kimliğiyle aynı şey değil.

**Sınırlama:** İzdüşüm 2B'ye indirgeme olduğundan mesafeleri bozar; nicel karşılaştırma tablodaki metriklerle yapılmalı.

> Küçük ve kurgusal veri seti (28 e-posta; dev 13 / test 15). Sonuçlar eğilim gösterir, genelleme iddiası taşımaz.

---

<a id="e7"></a>
## E7 — Tokenizer karşılaştırması

**Ders bağlantısı:** Bölüm 2 (farklı modellerin tokenizer'larının aynı metni bölüşü).

**Hipotez:** Türkçe odaklı BİLGE ve BERTurk, İngilizce ağırlıklı GPT-2'den daha az parçayla böler.

**Yöntem:** Aynı 28 e-posta (konu+gövde), özel belirteçsiz; her parça ayrı ayrı decode edildi.

![](figures/e7_tokenizer_fertility.png)

![](figures/e7_tokenizer_parcalari.png)

| Tokenizer | Model | Sözlük | Toplam belirteç | Kelime başına |
|---|---|---|---|---|
| BİLGE | `BILGEM-AI/Bilge-embedding-1B` | 144,000 | 1079 | 1.535 |
| BERTurk | `dbmdz/bert-base-turkish-cased` | 32,000 | 1147 | 1.632 |
| GPT-2 | `openai-community/gpt2` | 50,257 | 2736 | 3.892 |
| Qwen2.5 | `Qwen/Qwen2.5-0.5B` | 151,665 | 1974 | 2.808 |
| XLM-R | `FacebookAI/xlm-roberta-base` | 250,002 | 1342 | 1.909 |

**Yorum:** Daha az parça; daha kısa diziler, daha düşük maliyet ve kelime anlamının daha az bölünmesi demektir.

**Sınırlama:** Sözlük boyutları farklı; parça sayısı tek başına model kalitesini belirlemez.

> Küçük ve kurgusal veri seti (28 e-posta; dev 13 / test 15). Sonuçlar eğilim gösterir, genelleme iddiası taşımaz.

---

<a id="e8"></a>
## E8 — Katman katman analiz

**Ders bağlantısı:** Bölüm 3 (Transformer bloklarının üst üste temsili zenginleştirmesi).

**Hipotez:** Aynı işi ayırma gücü katmanlar boyunca artar; son katman en iyi olmayabilir.

**Yöntem:** output_hidden_states ile her katmanın ortalama havuzlanmış vektörü; dev ROC-AUC. Uygulama son katmanı kullanmaya devam eder.

![](figures/e8_katmanlar.png)

Katman sayısı 16 · dev'de en iyi katman 7 (dev AUC 0.988, test AUC 0.856) · son katman dev 0.988, test 0.965.

**Yorum:** Alt katmanlar daha çok yüzeysel/sözcüksel bilgi taşır; anlamsal benzerlik orta ve üst katmanlarda belirginleşir.

**Sınırlama:** Katman vektörleri istem dahil tüm belirteçlerin ortalaması; tek veri seti.

> Küçük ve kurgusal veri seti (28 e-posta; dev 13 / test 15). Sonuçlar eğilim gösterir, genelleme iddiası taşımaz.

---

<a id="e9"></a>
## E9 — Embedding uzayının geometrisi

**Ders bağlantısı:** Bölüm 2 ve 5 (gömme uzayı, benzerlik ölçüleri).

**Hipotez:** Benzerlikler dar bir aralığa sıkışır (anizotropi); ortalama vektörü çıkarmak ayrımı değiştirebilir.

**Yöntem:** Tüm 378 çiftin kosinüs dağılımı; gelen kutusu ortalaması çıkarılıp (mean-centering) yeniden normalize edildi.

![](figures/e9_geometri.png)

- Ortalama kosinüs 0.6299 · aralık 0.4256–0.9 · %5–%95: [0.502, 0.7804]
- Aynı iş en düşük 0.735 · farklı iş en yüksek 0.8788
- AUC (ham → merkezlenmiş): dev 0.9884 → 0.9884 · test 0.9665 → 0.9723
- Aynı firma, farklı iş çiftleri: e03–e07 0.6652 (%69.3 dilim), e03–e27 0.5977 (%34.4 dilim), e07–e14 0.6464 (%60.3 dilim), e07–e26 0.688 (%81.0 dilim), e09–e19 0.7905 (%96.3 dilim), e09–e23 0.7178 (%87.6 dilim), e14–e27 0.5763 (%23.8 dilim), e17–e19 0.7348 (%90.7 dilim), e17–e23 0.6406 (%57.7 dilim), e19–e23 0.743 (%92.6 dilim), e19–e28 0.7847 (%95.2 dilim), e23–e28 0.719 (%87.8 dilim), e26–e27 0.6201 (%46.3 dilim)

**Yorum:** Mutlak skor değil sıralama anlamlı; eşik modele ve isteme özgüdür. Örtüşen dağılımlar, numara, firma ve 'ayrı son tarihli istek' kurallarının neden gerektiğini açıklar.

**Sınırlama:** Merkezleme gelen kutusuna bağlıdır; uygulamada kullanılmadı.

> Küçük ve kurgusal veri seti (28 e-posta; dev 13 / test 15). Sonuçlar eğilim gösterir, genelleme iddiası taşımaz.

---

## Zor vakalar

| Vaka | Çift | Aynı iş? | BİLGE | BİLGE (maskesiz) | BM25 |
|---|---|---|---|---|---|
| Aynı iş, az ortak kelime (Teklif değerlendirmesi ↔ Eksik revizyon) | e09–e17 | evet | 0.742 | 0.755 | 0.089 |
| Aynı iş, farklı konu (Teklif değerlendirmesi ↔ Saat güncellemesi) | e09–e28 | evet | 0.822 | 0.857 | 0.142 |
| Aynı iş, eş anlamlı anlatım (klima arızası ↔ B-204 soğutma) | e06–e10 | evet | 0.849 | 0.849 | 0.089 |
| Aynı firma, farklı iş (Tedarikçi B teklif ↔ bakım sözleşmesi) | e09–e23 | hayır | 0.718 | 0.772 | 0.155 |
| Benzer konu, farklı talep no (TLP-0931 ↔ TLP-0944) | e02–e16 | hayır | 0.879 | 0.908 | 0.290 |

Eşikler (dev): BİLGE 0.736, BM25 0.254. Skor ölçekleri yöntemler arasında karşılaştırılamaz.

## Maliyet

NVIDIA GeForce RTX 4050 Laptop GPU · bfloat16 · model yükleme 4.12 s · e-posta başına 27.49 ms (medyan 27.07) · GPU tepe 2431 MiB · boyut 2048 · katman 16 · model revizyonu `fe80faa4a8fbf0844916e9e6933da7984f9ec229`

## Sınırlamalar

- Küçük ve kurgusal veri: 28 e-posta, tek kurum, tek alan (tedarik zinciri), tek dil.
- Etiketleri ve e-postaları aynı kişi yazdı; gerçek posta kutusundaki dağılımı temsil etmez.
- Alan çıkarımı (son tarih, bağımlılık) kural tabanlıdır; başka ifade kalıplarında kaçırabilir.
- Eşitlik kuralları (plato genişliği) test ablasyonu görüldükten sonra yazıldı; bağımsız bir doğrulama için yeni, kör yazılmış bir test seti gerekir.
- Tek model ailesi; başka Türkçe embedding modelleriyle karşılaştırma yapılmadı.
