# Hermes Agent alt işçi sonucu ve bağlam sınırı

3 Aralık 2026 · Hermes kaynak `d29f666`, Windows · Tüketici Codex App Server ve `gpt-6.2-sol / medium`

Hermes'in gerçek özet bütçesi işlevi **43.156 baytlık** sentetik işçi sonucunu **2.768 bayta** indirdi. Baş ve son işaretler kaldı, ortadaki kritik işaret yalnızca tam sonuç dosyasındaydı. Gerçek Codex tüketicisi tam metinde ve kısa metinden dosyaya geri dönerek doğru işareti buldu. Dosya okunamadığında işaretin eksik olduğunu bildirdi. Bu, Hermes'in gerçek paketleme kodunu ve canlı bir model tüketicisini birleştiren mekanizma testidir. [Canlı tüketici ve yanıt kanıtı](kanit/live-summary-model-2026-12-03.json)

## Birinci tur ve sağlayıcı sınırı

İzole Hermes profilindeki `auth status openai-codex`, Hermes'e ait sağlayıcı kimlik doğrulamasının bulunmadığını gösterdi. Hermes'in `codex_app_server` çalışma modu doğrudan Codex'e gider ve in-process `delegate_task` mekanizmasını kullanmaz. Bu nedenle gerçek Hermes alt ajanlarının sağlayıcı tüketimi için bu moddan çıkarım yapılmadı. Native Hermes parent ve child sağlayıcı koşumu açık kaldı. Pinned Hermes `delegate_task`, havuz sınırı, temiz child bağlamı ve birleştirilmiş teslim için daha önce gerçek CLI ve yerel Responses fikstürüyle denetlendi. [Hermes runtime seçiminin kaynak sözleşmesi](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/hermes_cli/codex_runtime_switch.py) · [CLI delegasyon ve toplu teslim röntgeni](RONTGEN-SONUC-2026-12-03.md)

## İkinci tur ve canlı özet tüketicisi

Hermes’in `_apply_summary_budget` işlevine mevcut promptu 120.000, context boyutu 131.000 ve çıktı rezervi 8.000 token olan sentetik bir parent verildi. Beş sonuç içinde ilk işçi uzun rapor, diğerleri kısa rapor taşıdı. İşlevin tam metni dosyaya kayıpsız yazdığı doğrulandı. Aşağıdaki sonuçlar aynı işaret ve aynı modelle dört ayrı Codex oturumunda alındı. [Çalıştırıcı](kanit/live_summary_probe.py) · [Özet bütçesi ve depolama kaynağı](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/results.py)

| Tüketici girdisi | Yanıt | Ham girdi | Cache girdi | Çıktı | Cache dışı girdi + çıktı | Sonuç |
|---|---:|---:|---:|---:|---:|---|
| Tam sonuç | 1 | 32.118 | 0 | 20 | 32.138 | Doğru işaret |
| Kısa sonuç, geri okuma yok | 1 | 22.531 | 0 | 11 | 22.542 | `MISSING` |
| Kısa sonuç, orijinal dosya erişilebilir | 2 | 45.313 | 22.528 | 141 | 22.926 | Bir hedefli araç çağrısı ve doğru işaret |
| Kısa sonuç, dosya bulunamıyor | 3 | 68.357 | 44.928 | 191 | 23.620 | İki araç çağrısı ve `MISSING` |

Kısa sonuç ve bağlı dosya doğru işareti geri getirdi. Bu kolda ham girdi, tam metni doğrudan veren tek çağrıdan daha yüksekti. Cache farkı nedeniyle cache dışı tüketimin düşmesi, aynı etkinin başka sırada veya başka sağlayıcıda tekrarlanacağını göstermiyor. Çocukta daha önce üretilmiş raporun maliyeti bu hesapların dışında. Eksik dosya kolundaki ikinci okuma, hata yolunun da tüketim ve süreye yansıyabileceğini gösteriyor. [Yanıt kayıtları ve sayaç kapsamı](kanit/live-summary-model-2026-12-03.json)

Özet sınırı ve child çıktı redaksiyonu için pinned checkout'ta **20 test geçti**. **Güçlü taraf**, uzun teslimi küçültürken geri okunabilir tam bir dosya bırakması. **Gözlenen zayıflık**, orta satırdaki karar bilgisinin ilk teslimde kaybolması ve geri okuma başarısız olursa sonucun kurtarılamaması. Gerçek Hermes parent ve child sağlayıcı çağrılarıyla toplu teslimin uçtan uca maliyeti ve model erişimi bu ortamda doğrulanamadı. [Önceki kapsam ve karşı kontroller](RONTGEN-SONUC-2026-12-03.md#iki-turlu-şüpheci-denetim)


## 5 Aralık 2026 sağlayıcı ve canlı tüketici tekrarı

Hermes'in gerçek `auth status openai-codex` komutu izole profilde `logged out` ve kayıtlı kimlik bilgisi yok sonucu verdi. Bu ortamda doğrudan Hermes parent ve child sağlayıcı zincirini çalıştırmak için Hermes tarafında ayrı oturum açılması gerekiyor. [Sağlayıcı durumu](kanit/tekrar-2026-12-05/hermes-openai-auth.log)

### Hermes ana ajanı ve iki alt ajanla gerçek sağlayıcı koşumu

İzole Hermes profilinde OpenAI yetkilendirmesi tamamlandı. Hermes `codex_responses` çalışma yolunda tek `delegate_task` çağrısıyla validation ve pricing oturumlarını açtı. İkisi de `gpt-6.2-sol` ve kayıtlı `reasoning_config.effort: xhigh` ile beklenen `2` ve `65` yanıtlarını verdi. Ana CLI `--reasoning xhigh` ile başlatıldı ve `{"validation":2,"pricing":65,"total":67}` döndürdü. Alt ajan oturumlarının çalışma aralığı 1,682 saniye örtüştü. Bu süre Hermes oturum zamanlarından hesaplandı. Wire düzeyinde effort gözlemi mevcut değil. [Oturum ve sayaç denetimi](kanit/xhigh-2026-12-05/audit.json) · [Çalıştırıcı](kanit/hermes_xhigh_native.py)

| Ajan | Sağlayıcı yanıtı | Cache dışı girdi | Cache içi girdi | Çıktı |
|---|---:|---:|---:|---:|
| Ana ajan | 2 | 3.832 | 2.560 | 97 |
| Validation | 1 | 1.148 | 0 | 5 |
| Pricing | 1 | 1.144 | 0 | 5 |
| Toplam | 4 | 6.124 | 2.560 | 107 |

Ana CLI raporunun 6.489 tokenı iki alt ajanı içermiyor. Üç oturumu topladığımızda **8.791 ham token**, **6.231 cache dışı girdi ve çıktı** oluştu. Her oturumun `session_model_usage` kaydı `openai-codex` ve `subscription_included` gösterdi. Bu gözlem hesap kotasının yüzde değişimini ölçmüyor. [Ana kullanım dosyası](kanit/xhigh-2026-12-05/parent-usage.json) · [Ham oturum kaydı](kanit/xhigh-2026-12-05/result.json)

Özetleme deneyinin ilk başlatıcısında ana Python ortamında `ruamel` eksikti. Hermes'in mevcut sanal ortamıyla tekrar çalıştırılınca dört Codex tüketici kolu da kendi kabulünü geçti. **43.156 → 2.776 bayt** küçülen özet, kritik orta bilgiyi taşımıyordu. Tam metin ve dosyadan geri okuma aynı doğru değeri verdi. Dosya erişimi olmayan iki kolda beklenen `MISSING` yanıtı geldi. Bu deney Hermes paketlemesini ve gerçek bir tüketiciyi ölçüyor. Native Hermes child tokenı için gereken sağlayıcı oturumu hâlâ açık. [Fikstür](kanit/tekrar-2026-12-05/fixture.json) · [Dosyadan geri okuma](kanit/tekrar-2026-12-05/compact-recover.json) · [Eksik dosya kontrolü](kanit/tekrar-2026-12-05/compact-missing.json)
