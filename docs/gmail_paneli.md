# Gmail içinde BİLGE paneli

[Chrome ve Edge eklentisi](../gmail_extension/) Gmail sekmesindeki mesajları [yerel FastAPI sunucusuna](../gip/agent_server.py) gönderir. Sunucu iş kartlarını ve konuşma metnini üretir. Bu akış Streamlit’teki [MCP aktarımından](gmail_mcp.md) bağımsız çalışır.

## Kurulum

Proje kökünde Python 3.12 ile bir sanal ortam oluşturup etkinleştirin. BİLGE erişimi için [model lisansını kabul edin](bilge_kullanim_rehberi.md) ve kendi Hugging Face hesabınızı kullanın.

```bash
python -m pip install -r requirements-gmail.txt
hf auth login
python -m gip.agent_server
```

1. Sunucuyu açık bırakın. Windows’ta etkin ortamdan `agent_baslat.cmd` de çalıştırabilirsiniz. [Durum sayfasında](http://127.0.0.1:8765/health) kullanılan yöntem görünür. BİLGE yüklenemezse BM25 çalışır.
2. Chrome’da `chrome://extensions`, Edge’de `edge://extensions` sayfasını açın. Geliştirici modunu açıp **Paketlenmemiş öğe yükle** ile `gmail_extension` klasörünü seçin.
3. Gmail sekmesini yenileyin. Sağdaki İş Planı panelinde **Asistan** düğmesiyle bildirimleri açın. Sunucuyu kapatıp eklentiyi devre dışı bırakarak işlemi durdurabilirsiniz.

## Gizlilik

- Eklenti Gmail oturumunuzda çalışır. Konu, gövde, gönderen ve tarih yerel sunucuya iletilir. Maskeleme sunucuda, vektör oluşturulmadan önce yapılır.
- Mesaj gövdeleri ve son plan sekme belleğinde tutulur. Eklenti görülen mesaj kimliklerini, ses tercihini ve sabah özeti tarihini tarayıcıda saklar. Önceki sürümlerin tuttuğu verileri temizlemek için eklentiyi kaldırıp yeniden yükleyebilirsiniz.
- Sunucuda ham mesaj kaydı ve vektörlerin diske yazılması varsayılan olarak kapalıdır. `GIP_DEBUG_MAIL=1` ve `GIP_CACHE_VECTORS=1` bunları ayrı ayrı etkinleştirir. Ses dosyaları, referans ve isteğe bağlı kayıtlar `.private/` içinde kalır. Bu dizini paylaşmayın.
- Sunucuyu yalnızca kendi bilgisayarınızda kullanın. HTTP ses seçeneği konuşma metnini, ses örneğini ve dökümünü belirlediğiniz adrese gönderir. Verilerin yerel kalması için yerel motor kullanın.

## Nasıl okur

- **Gelen kutusu satırları:** gönderen, konu, kısa önizleme ve tarih.
- **Tam metin:** Gmail'in yazdırma görünümünden, aynı oturumla ve salt okunur şekilde alınır. Yeni gelen e-postalarda, metin alınmadan konuşulmaz.
- **Açtığın e-posta:** metni doğrudan sayfadan okunur ve panelde en üstte "Açık e-postanın iş kartı" olarak görünür.

İlk açılışta gelen kutusundaki her şey "görülmüş" sayılır. Sonradan gelen okunmamış e-postalar "yeni" kabul edilir.

## Ses

Kendi sesinizi veya kullanım izni olan bir kaydı `.private/voice/reference.wav`, birebir dökümünü `.private/voice/reference.txt` olarak kaydedin. Ayarları sunucu başlamadan önce ortam değişkenleriyle verin. Windows başlatıcısı `.private/ses_ayar.cmd` dosyasını da okur.

Windows’ta isteğe bağlı [GGUF kurulum betiği](../ses_motoru_kur.cmd), Visual Studio 2022 Build Tools, CMake, Ninja ve CUDA gerektirir. Betik dış kaynak kod indirip derler ve model dosyalarını indirir. CUDA mimarisi 89 için ayarlanmıştır. Donanımınıza göre kontrol edin. Başarılı kurulumdan sonra `agent_baslat.cmd` ile sunucuyu yeniden başlatın.

| `GIP_TTS` | Ne yapar |
|---|---|
| `none` | Yalnızca altyazı (varsayılan) |
| `voxcpm_cli` | Yerel VoxCPM2 GGUF motorunu kullanır. Betik çalıştırılabilir dosya ve model yollarını ayarlar. |
| `cli` | `GIP_TTS_CMD` komutunu çalıştırır; `{text}`, `{out}`, `{ref}`, `{ref_text}` yer tutucuları kullanılabilir (ör. VoxCPM2 GGUF / llama.cpp-omni) |
| `http` | `GIP_TTS_URL` adresindeki OpenAI uyumlu `/v1/audio/speech` sunucusuna referans sesle istek atar |

Üretim süreleri `.private/voice_cache/timings.jsonl` dosyasına yazılır. Panelde her konuşmada **"Yapay zekâ sesi"** etiketi görünür.

## Sınırlar

- Gmail arayüzünün sınıf adları (`tr.zA`, `h2.hP`, `div.a3s`) değişirse okuma bozulabilir.
- Gmail'de "birim" bilgisi yoktur; konuşmada gönderenin adı kullanılır.
- Eşik (`results/thresholds.json`) kurgusal veri setinde seçildi. Gerçek posta kutusunda farklı bir eşik gerekebilir; bunun için etiketli gerçek veri gerekir.
