# LinkedIn paylaşım taslağı

> Yalnızca ölçülmüş sonuçlar kullanıldı. Carousel sayfaları: `docs/linkedin/carousel.pdf` (scripts/run_all.ps1 üretir). BİLGE sonucu henüz ölçülmediği için o bölüm boş bırakıldı. BİLGE değerlendirmesini çalıştırdıktan sonra `results/bilge_report.md` dosyasındaki sayılarla doldurun.

---

Bir teklifin onay saati 16.00'dan 14.00'e çekildi. Onayı bekleten belge başka bir e-postadaydı. BİLGE bu mesajları birleştirip yöneticinin önüne doğru işi, doğru saatle koyabilir mi?

Bunu denemek için küçük bir prototip yaptım: **Günlük İş Planı**. Türkçe iş e-postalarını okuyup sabah üç soruya cevap veriyor:
→ Bugün neyi yapmam ya da onaylamam gerekiyor?
→ Hangi iş başkasından gelecek bir yanıta bağlı?
→ Hangi işin son saati yeni bir e-postayla değişti?

Nasıl çalışıyor:
• Aynı işe ait ama farklı kişilerden, farklı konu başlıklarıyla gelen e-postaları TÜBİTAK BİLGEM'in Bilge-embedding-1B modeliyle anlamsal olarak eşleştiriyorum.
• Son tarih, bağımlılık ve durum gibi alanlar ayrı bir adımda kaynak cümleden çıkarılıyor. Kartta her bilginin hangi e-postadaki hangi cümleye dayandığı görünüyor.
• Farklı sipariş numarası taşıyan e-postalar ayrı tutuluyor. Aynı tedarikçi adının geçmesi tek başına iki işi birleştirmiyor.
• "13.00'te takip et" gibi öneriler e-postadan gelmediği için ayrı etiketle gösteriliyor.

Karşılaştırma (28 kurgusal e-posta, küçük bir veri seti; eşik dev setinde ayarlandı, sonuçlar ayrı test setinde):
• BM25 (kelime tabanlı): precision 1.00, recall 0.29, F1 0.44. Ana senaryodaki üç e-postayı birleştiremedi: "Teklif değerlendirmesi" ile "Eksik revizyon" arasında neredeyse ortak kelime yok.
• BİLGE: [ölçüm sonrası doldurulacak]

[Demo videosu]

Kod ve değerlendirme betiği GitHub'da: [repo bağlantısı]

Built with Bilge · Bilge Community License 1.0

#yapayzeka #NLP #Türkçe #embedding #BİLGE
