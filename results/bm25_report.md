# BM25 değerlendirmesi

Not: Bu sonuçlar 28 e-postalık küçük ve kurgusal bir veri setine dayanır (dev: 13, test: 15 e-posta). Genelleme iddiası taşımaz.

- Eşik (dev setinde seçildi): **0.2224** (dev F1 0.8)
- Test: precision **1.0**, recall **0.429**, F1 **0.6** (TP 3, FP 0, FN 4)

## Doğru birleştirilen çiftler

| A | B | skor | A konu | B konu |
|---|---|---|---|---|
| e08 | e12 | 0.265 | 2027 bütçe sunumu | Bütçe şablonu ve kur varsayımları |
| e13 | e24 | 0.252 | Hızlı Nakliyat sözleşmesi – imza | İmzalı sözleşme hk. |
| e19 | e21 | 0.195 | Tedarikçi B sipariş onayı | SAS-2026-0418 proforma fatura |

## Yanlış birleştirilen çiftler

_yok_

## Kaçırılan çiftler

| A | B | skor | A konu | B konu |
|---|---|---|---|---|
| e06 | e10 | 0.086 | Toplantı salonu klima arızası | B-204 soğutma sorunu |
| e09 | e17 | 0.072 | Teklif değerlendirmesi | Eksik revizyon |
| e09 | e28 | 0.121 | Teklif değerlendirmesi | Saat güncellemesi |
| e17 | e28 | 0.053 | Eksik revizyon | Saat güncellemesi |

## Senaryo doğrulamaları (tüm e-postalar, uygulama ayarı)

| Kontrol | Sonuç | Ayrıntı |
|---|---|---|
| İlk iki e-posta aynı kartta | KALDI | kart üyeleri: ['e09'] |
| Başlangıç son saati 16.00 | GEÇTİ | 16.00 |
| Durum 'Revize teklif bekleniyor' | KALDI | Onayınız bekleniyor |
| 08.51 e-postası aynı karta eklendi (kart kimliği değişmedi) | KALDI | e09 → e09 |
| Son saat 14.00'e güncellendi, 16.00 geçmişte | KALDI | güncel 16.00, geçmiş [] |
| Değişikliğin kanıtı 08.51 e-postasındaki cümle | KALDI | - |
| Önerilen takip 13.00 | KALDI | - |
| Farklı sipariş (SAS-2026-0418) ayrı kartta | GEÇTİ | sipariş kartı: e19 / teklif kartı: e09 |
| Son tarihi olmayan iş: 'Son tarih belirtilmemiş' | GEÇTİ | klima kartı son tarihi: yok |
| Sonradan gelen alakasız tarihli e-postalar teklif kartını değiştirmedi | KALDI | teklif kartı son saati 16.00, üyeler ['e09'] |
