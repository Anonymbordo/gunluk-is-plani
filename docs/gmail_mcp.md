# Kendi e-postalarınla BİLGE

Streamlit'i başlat: `python -m streamlit run app.py` ve **Gmail İş Planı** sayfasını aç (`http://localhost:8501/Gmail_Is_Plani`): solda gelen kutusu, sağda iş kartları ve “Benzer e-postalar” görünümü. E-postalar açılışta BİLGE ile hazırlanır. Ana sayfa kurgusal demo günüdür.

Gmail MCP bağlantısı Codex oturumunda kullanılır. Codex bağlı hesabı doğrular, seçilen Gmail sorgusunun sınırlı sayıdaki sonucunu `search_email_ids` ve `batch_read_email` ile okur. MIME yanıtları `.private/gmail_mcp_raw.json` içine aktarılır. `python scripts/import_gmail_mcp.py` bunları `.private/gmail.json` biçimine dönüştürür. Streamlit bu son aktarımı okur; kendi başına Gmail'e bağlanmaz. Yenilemek için Codex'e **“Gmail maillerimi MCP ile yenile”** yaz, ardından sayfadaki **Aktarımı yükle** düğmesine bas.

İlk kapsam: `in:inbox -category:promotions -category:social`, en fazla 20 mesaj. Başka tarih, gönderici veya Gmail etiketiyle kapsam daraltılabilir. Sayfada kullanılan sorgu ve son aktarım zamanı görünür. Bu bir sürekli senkronizasyon değildir. Ekler indirilmez; posta gönderme, arşivleme ve okundu işaretleme araçları kullanılmaz.

Sayfadaki **Aktarımı yükle** düğmesi son yerel aktarımı yeniden işler; Gmail'den yeni mesaj çekmek için önce Codex'e “mailleri yenile” yaz. Uzun metinler tokenizer ile 512 tokenlık, 64 token örtüşmeli parçalara bölünür; kodlama batch=1 yapılır. Parça embedding'lerinin ortalaması normalize edilerek e-posta vektörü oluşturulur. İzleme URL'leri yalnız kodlama girdisinden çıkarılır. Orijinal düz metin kaynak olarak saklanır. HTML, çalıştırılmadan düz metne dönüştürülür; dış resimler yüklenmez.

İstem, bağlantı türü ve eşik demo verisinin dev setinde seçilen ayardan (`results/thresholds.json`) başlangıç olarak alınır; bu gerçek posta kutusunda başarı ölçümü değildir. Gruplama ve Türkçe alan çıkarım kuralları iş adayları üretir; özellikle bültenler, alıntılanmış yanıtlar ve İngilizce mesajlar yanlış/eksik adaylara yol açabilir. Kaynak e-posta ve cümleyi kontrol et. Eşik yalnız bu sayfada değişir; ana demo korunur. Model yüklenmezse BİLGE skoru üretilmez.

Gerçek e-postalar ve bu sayfanın ekran görüntüleri yalnız Git'in yok saydığı `.private/` klasöründe tutulmalıdır. Uygulama embedding'leri bu akışta diske yazmaz. Kaynak dosyalar düz metindir; bilgisayara erişebilen kişiler okuyabilir. Kamuya açık sunucuya bu klasörü veya kişisel e-posta ekranını yayımlama. Gmail OAuth token'ı Streamlit'e veya repoya aktarılmaz.
