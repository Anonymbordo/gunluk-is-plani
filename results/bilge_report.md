# BİLGE (Bilge-embedding-1B) değerlendirmesi

> Küçük ve kurgusal veri seti (28 e-posta; dev 13 / test 15). Sonuçlar eğilim gösterir, genelleme iddiası taşımaz.

- Seçilen ayar (yalnızca dev): istem **clustering**, bağlantı **single**, eşik **0.736319** (plato 0.686287–0.786351, dev F1 1.0)
- Test: precision **0.583**, recall **1.0**, F1 **0.737** (TP 7, FP 5, FN 0, TN 93)
- Accuracy 0.952 · her çifte 'ayrı' diyen model de accuracy 0.933 alır (sınıf dengesizliği: accuracy bu görevde yanıltıcıdır).

## Doğru birleştirilen çiftler

| A | B | skor | A konu | B konu |
|---|---|---|---|---|
| e06 | e10 | 0.8505 | Toplantı salonu klima arızası | B-204 soğutma sorunu |
| e08 | e12 | 0.8084 | 2027 bütçe sunumu | Bütçe şablonu ve kur varsayımları |
| e09 | e17 | 0.7429 | Teklif değerlendirmesi | Eksik revizyon |
| e09 | e28 | 0.8238 | Teklif değerlendirmesi | Saat güncellemesi |
| e13 | e24 | 0.8959 | Hızlı Nakliyat sözleşmesi – imza | İmzalı sözleşme hk. |
| e17 | e28 | 0.7384 | Eksik revizyon | Saat güncellemesi |
| e19 | e21 | 0.8118 | Tedarikçi B sipariş onayı | SAS-2026-0418 proforma fatura |

## Yanlış birleştirilen çiftler

| A | B | skor | A konu | B konu |
|---|---|---|---|---|
| e19 | e23 | 0.7448 | Tedarikçi B sipariş onayı | Tedarikçi B bakım sözleşmesi |
| e19 | e25 | 0.8168 | Tedarikçi B sipariş onayı | Haftalık satın alma özeti |
| e21 | e23 | 0.6526 | SAS-2026-0418 proforma fatura | Tedarikçi B bakım sözleşmesi |
| e21 | e25 | 0.736 | SAS-2026-0418 proforma fatura | Haftalık satın alma özeti |
| e23 | e25 | 0.647 | Tedarikçi B bakım sözleşmesi | Haftalık satın alma özeti |

## Kaçırılan çiftler

_yok_

## Aday ayarlar

İstem görev tanımına göre sabittir ('clustering'); bağlantı türü ve eşik yalnızca dev F1'ine göre seçilir. Diğer istemler ve test sütunu **ablasyondur**. Eşitlikte daha geniş eşik platosu seçilir; bu kural test ablasyonu görüldükten sonra yazıldı.

| İstem | Bağlantı | Eşik | Plato genişliği | Dev F1 | Test P | Test R | Test F1 |
|---|---|---|---|---|---|---|---|
| sts | single | 0.594227 | 0.014 | 1.0 | 0.667 | 0.571 | 0.615 |
| sts | average | 0.545482 | 0.037 | 0.923 | 0.571 | 0.571 | 0.571 |
| sts | complete | 0.531206 | 0.009 | 0.923 | 0.75 | 0.857 | 0.8 |
| clustering ✓ | single | 0.736319 | 0.100 | 1.0 | 0.583 | 1.0 | 0.737 |
| clustering | average | 0.734504 | 0.096 | 1.0 | 0.778 | 1.0 | 0.875 |
| clustering | complete | 0.732688 | 0.093 | 1.0 | 0.778 | 1.0 | 0.875 |
| document | single | 0.571064 | 0.109 | 1.0 | 0.714 | 0.714 | 0.714 |
| document | average | 0.571064 | 0.109 | 1.0 | 1.0 | 0.714 | 0.833 |
| document | complete | 0.571064 | 0.109 | 1.0 | 1.0 | 0.714 | 0.833 |
| query | single | 0.496376 | 0.098 | 1.0 | 1.0 | 0.571 | 0.727 |
| query | average | 0.496376 | 0.098 | 1.0 | 1.0 | 0.571 | 0.727 |
| query | complete | 0.496376 | 0.098 | 1.0 | 1.0 | 0.571 | 0.727 |

## Senaryo doğrulamaları (28 e-posta birlikte, uygulama ayarı)

| Kontrol | Sonuç | Ayrıntı |
|---|---|---|
| İlk iki e-posta aynı kartta | GEÇTİ | ['e09', 'e17'] |
| Kart başlığı 'Tedarikçi B teklifini onayla' | GEÇTİ | Tedarikçi B teklifini onayla |
| Başlangıç son saati 16.00 | GEÇTİ | 16.00 |
| Durum 'Revize teklif bekleniyor' | GEÇTİ | Revize teklif bekleniyor |
| 08.51 e-postası aynı karta eklendi (kart kimliği değişmedi) | GEÇTİ | e09 → e09 |
| Son saat 14.00, önceki 16.00 | GEÇTİ | 14.00 / ['16.00'] |
| Değişikliğin kanıtı 08.51 e-postası | GEÇTİ | Tedarikçi B teklifinin son onay saatini bugün 14.00'e çektik. |
| Önerilen takip 13.00 | GEÇTİ | 13.00'te takip et |
| Farklı sipariş (SAS-2026-0418) ayrı kartta | GEÇTİ | e19 / e09 |
| Son tarihsiz iş: 'Son tarih belirtilmemiş' | GEÇTİ | yok |
| Sonradan gelen alakasız tarihli e-postalar teklif kartını değiştirmedi | GEÇTİ | 14.00, ['e09', 'e17', 'e28'] |
