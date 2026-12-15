# LinkedIn paylaşımı

“Saat Güncelleme” başlıklı bir e-posta geldi. Hangi teklifin saati değişti?

Gmail için geliştirdiğim Günlük İş Planı doğru kartı buldu. Ama testte beni en çok düşündüren şey, iki yanlış kararın nasıl beş hatalı eşleşmeye dönüştüğüydü.

Videoda Tedarikçi B’nin teklif kartındaki son onay saati 11.30’dan 02.30’a güncelleniyor. Mesajı doğru kartla eşleştirmek için TÜBİTAK BİLGEM’in geliştirdiği Bilge-embedding-1B’yi kullandım.

BİLGE burada nasıl çalışıyor?

• Firma adlarını ve referans numaralarını maskeleyip e-postanın konusunu ve gövdesini birlikte kodluyorum.
• BİLGE, her mesajı 2048 boyutlu bir vektöre dönüştürüyor. İki vektörün yönünü kosinüs benzerliğiyle karşılaştırıyorum.
• Referansları ayrıca kontrol ediyorum. Örneğin iki izin talebi neredeyse aynı cümlelerle yazılmış olsa bile talep numaraları farklıysa ayrı kartlarda kalıyor.

28 kurgusal e-postanın 13’ünü geliştirme, 15’ini test için ayırdım. Testte iki yöntem de 105 çiftin 100’ünde doğru karar verdi. Hata yaptıkları yerler ise çok farklıydı.

• BİLGE ile aynı işe ait 7 çiftin tamamını yakaladım. Farklı işlere ait 5 çift de aynı karta girdi. F1 skoru 0,74.
• Kelime eşleşmesine dayalı BM25 hiç yanlış birleştirme yapmadı ama 7 çiftin 5’ini kaçırdı. F1 skoru 0,44.

Beş hatanın izini sürünce tek bir sipariş kartına ulaştım.

Kartta sipariş onayı ve proforma fatura vardı. Bakım sözleşmesi siparişe benzediği için karta girdi ve iki yanlış eşleşme oluştu. Ardından haftalık satın alma özeti geldi. O da siparişe benziyordu. Bu kez kartta üç mesaj vardı.

Karta girmek için tek bir üyeyle eşiği aşmak yetiyordu. Böylece iki karar, beş hatalı çift üretti.

Maskeleme ayırt edici bilgileri silebilir. Bu örnekte siparişle bakım sözleşmesinin benzerliğini 0,78’den 0,74’e düşürdü ama skor hâlâ eşiğin üzerindeydi. Üstelik iki hatalı mesajda da referans yoktu. Benzer satın alma dili karşısında numara kuralı devreye giremedi.

Katmanları da inceledim. Aynı işe ait çiftleri ayırt etme becerisi (ROC-AUC) düzenli artmadı. Geliştirme setinde 7, 15 ve 16. katmanlar zirveyi paylaştı.

Geliştirme setinde 12 ayarın 10’u aynı F1’i verdi. Az örnekle eşik seçmek zor. Testte de tek bir sıra dışı mesaj sonucu ciddi biçimde değiştirebiliyor. Eşitliği bozan kuralı da ilk test sonuçlarını gördükten sonra belirledim. Bulguları yeni bir veri setinde sınamak gerekiyor.

Videoyu VoxCPM2 ile klonladığım kendi sesimle anlattım.

BİLGE’nin nasıl çalıştığını anlatan görsel rehber, teknik rapor ve kaynak kodları burada
https://github.com/Anonymbordo/gunluk-is-plani

Önemli bir mesajı kaçırmak mı, yoksa iki farklı işi birleştirmek mi?

Built with Bilge
#BİLGE #TÜBİTAKBİLGEM #DoğalDilİşleme #Embedding #YapayZekâ
