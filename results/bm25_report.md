# BM25 değerlendirmesi

> Küçük ve kurgusal veri seti (28 e-posta; dev 13 / test 15). Sonuçlar eğilim gösterir, genelleme iddiası taşımaz.

- Seçilen ayar (yalnızca dev): istem **—**, bağlantı **single**, eşik **0.253975** (plato 0.182381–0.32557, dev F1 0.8)
- Test: precision **1.0**, recall **0.286**, F1 **0.444** (TP 2, FP 0, FN 5, TN 98)
- Accuracy 0.952 · her çifte 'ayrı' diyen model de accuracy 0.933 alır (sınıf dengesizliği: accuracy bu görevde yanıltıcıdır).

## Doğru birleştirilen çiftler

| A | B | skor | A konu | B konu |
|---|---|---|---|---|
| e08 | e12 | 0.2646 | 2027 bütçe sunumu | Bütçe şablonu ve kur varsayımları |
| e19 | e21 | 0.1952 | Tedarikçi B sipariş onayı | SAS-2026-0418 proforma fatura |

## Yanlış birleştirilen çiftler

_yok_

## Kaçırılan çiftler

| A | B | skor | A konu | B konu |
|---|---|---|---|---|
| e06 | e10 | 0.0859 | Toplantı salonu klima arızası | B-204 soğutma sorunu |
| e09 | e17 | 0.0717 | Teklif değerlendirmesi | Eksik revizyon |
| e09 | e28 | 0.1213 | Teklif değerlendirmesi | Saat güncellemesi |
| e13 | e24 | 0.2515 | Hızlı Nakliyat sözleşmesi – imza | İmzalı sözleşme hk. |
| e17 | e28 | 0.0533 | Eksik revizyon | Saat güncellemesi |

## Aday ayarlar

İstem görev tanımına göre sabittir ('clustering'); bağlantı türü ve eşik yalnızca dev F1'ine göre seçilir. Diğer istemler ve test sütunu **ablasyondur**. Eşitlikte daha geniş eşik platosu seçilir; bu kural test ablasyonu görüldükten sonra yazıldı.

| İstem | Bağlantı | Eşik | Plato genişliği | Dev F1 | Test P | Test R | Test F1 |
|---|---|---|---|---|---|---|---|
| — ✓ | single | 0.253975 | 0.143 | 0.8 | 1.0 | 0.286 | 0.444 |
| — | average | 0.253975 | 0.143 | 0.8 | 1.0 | 0.286 | 0.444 |
| — | complete | 0.253975 | 0.143 | 0.8 | 1.0 | 0.286 | 0.444 |

## Senaryo doğrulamaları (28 e-posta birlikte, uygulama ayarı)

| Kontrol | Sonuç | Ayrıntı |
|---|---|---|
| İlk iki e-posta aynı kartta | KALDI | ['e09'] |
| Kart başlığı 'Tedarikçi B teklifini onayla' | GEÇTİ | Tedarikçi B teklifini onayla |
| Başlangıç son saati 16.00 | GEÇTİ | 16.00 |
| Durum 'Revize teklif bekleniyor' | KALDI | Onayınız bekleniyor |
| 08.51 e-postası aynı karta eklendi (kart kimliği değişmedi) | KALDI | e09 → e09 |
| Son saat 14.00, önceki 16.00 | KALDI | 16.00 / [] |
| Değişikliğin kanıtı 08.51 e-postası | KALDI | - |
| Önerilen takip 13.00 | KALDI | - |
| Farklı sipariş (SAS-2026-0418) ayrı kartta | GEÇTİ | e19 / e09 |
| Son tarihsiz iş: 'Son tarih belirtilmemiş' | GEÇTİ | yok |
| Sonradan gelen alakasız tarihli e-postalar teklif kartını değiştirmedi | KALDI | 16.00, ['e09'] |
