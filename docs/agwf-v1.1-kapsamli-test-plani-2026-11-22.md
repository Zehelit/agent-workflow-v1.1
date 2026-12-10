# AGWF v1.1 kapsamlı test planı

**Hazırlanma tarihi:** 22 Kasım 2026, Türkiye saati  
**Durum:** Uygulamaya hazır test planı. Bu belge yeni bir test koşumu veya kabul sonucu kaydetmez.  
**Kabul kapsamı:** Yerel Windows kaynakları, Codex masaüstü ve CLI, **gerçek Codex goalü içinde uçtan uca çalışma**, güncel sürüm seçici, görev yetkisi, entegre limit izleyicisi, kontrol noktası, aynı goal ve sohbette otomatik dönüş ve koşum bazında sürüm geçişi. Test kanıtları yerelde tutulur. GitHub yazma işlemleri kapsam dışıdır.

**26 Kasım 2026 eki.** [Otomatik Goal devamı uygulama planı](superpowers/plans/2026-11-26-agwf-otomatik-goal-devami.md) ve aşağıdaki K grubu, aynı hesapta kota yenilenmesini, hesap değişimini ve tam açılışı ayrı kabul eder. Önce güncel pakette yetki, ölçüm, checkpoint ve tek devam kapıları doğrulanır. H grubundaki Heartbeat kanıtı kendi taşıma yoluna aittir.

## 1. Hangi iddiayı hangi kanıtla doğrulayacağız?

| İddia | Kabul için gereken kanıt |
|---|---|
| Bir kez **Devam Et** yeterli | Gerçek Codex goal kartında bir tıklama, aynı goal için gerçek devam olayı, güncel goal gözlemi ve sağlıklı yeni watcher. Özellikle önceki `blocked/paused` gözlemi AGWF'ye kaydedilmemişken akışın tamamlandığı görülür. |
| “Yeniden Devam Et yaz” döngüsü geri gelmiyor | Üç bağımsız gerçek goal sohbetinde ilk devam, yapılan iş, sonraki duruş ve ajan yanıtı birlikte incelenir. Kota beklemesi ya da kayıt gecikmesi, aynı onayı tekrar vermeye zorlayan bir mesaja dönüşmez. |
| Kullanım yenilenince aynı goal kendi kendine sürüyor | Gerçek kullanım nedeniyle güvenli duruş, doğrulanmış checkpoint, aynı sohbet için Heartbeat kaydı, gerçek yenilenme, yeni bir kullanıcı mesajı veya tıklaması olmadan başlatılan tur ve checkpoint'teki sıradaki işin fiilî sonucu. |
| Duruş mesajı sorunu doğru anlatıyor | Çalıştırıcının `stop_report` çıktısı ile kullanıcıya gösterilen mesaj birlikte kontrol edilir. Tetikleyen neden, güncel engel, checkpoint ve varsa en erken kontrol saati kanıtla eşleşir. |
| Güncelleme eski koşumu bozmuyor | Eski watcher'ın PID **ve başlama kimliği**, bağı, paket yolu ve özetleri korunurken yayın yapılır. Yeni koşum güncel pakete bağlanır. Eski koşum kendi checkpoint'ini kendi paketinden doğrulayabilir ve kendi watcher'ını durdurabilir. |
| Yetki ve izleyici güvenceleri korunuyor | Kullanıcı durdurması, yanlış goal, zaman aşımı, bozuk checkpoint, eksik özgün paket ve belirsiz worker vakalarında yeni görev veya worker açılmadığı gözlenir. |

### Başlangıç kanıtı

- Yerel seçici `$agent-workflow-current` kurulu. 22 Kasım incelemesinde aktif sürüm kaydındaki **42 dosyalık** paketin manifest özeti `f53c1cb3c4f7cd5fb2aa16394e97fe7f771f5bc9c6c19b856b0fa4b92167dd2f` olarak okundu ve diskteki manifestle eşleşti. Yürütme başında özeti tekrar al. [Yerel paket makbuzu](../reports/agwf-all-local-environments/main-build/build-receipt.json)
- Önceki adayda **309 çekirdek ve 124 araç testi** geçti. Sonraki pakette **5 hedefli test** ve kurulu seçiciden eski ve yeni koşum yönlendirmesi doğrulandı. Tam regresyon sonuçlarını yeni pakete taşımadan önce güncel kaynak ve kurulumla tekrar ilişkilendir. [Önceki çekirdek takımı](../reports/agwf-run-version-stop-receipt-candidate/test-core-final.log) · [Önceki araç takımı](../reports/agwf-run-version-stop-receipt-candidate/test-tooling-final.log) · [Yerel yönlendirme kanıtı](../reports/agwf-all-local-environments/verified-local-environments.json)
- Masaüstü kataloğunda yeni skill'in görünmesi ve gerçek kota yenilenmesinin ardından Heartbeat'in aynı goalü uyandırması bu planın açık kabul maddeleridir. Kurulu dosya ve CLI yönlendirmesi, masaüstündeki görünürlüğün yerine geçmez.

## 2. Ortam ve kanıt düzeni

| Ortam | Kullanımı | Asgari kanıt |
|---|---|---|
| **Yalıtılmış geliştirme** | Birim, bütünleşme, zaman ve hata enjeksiyonu. Kota ve goal olayları kontrollü test girdisidir. | Sabitlenen kaynak, fixture kapsamı, komut, çıkış kodu, test sayısı, çalışan süreç çıkışı. |
| **Geçici paket deposu** | Önceki ve güncel paket yan yana, yayın ve geri seçim, paket bozulması ve yarıda kesilme. | İki paket özeti ve yolu, eski/yeni koşum bağı, yayın makbuzu, checkpoint özeti ve PID kimliği. |
| **Gerçek yerel Codex** | Masaüstü skill seçici, goal kartı ve aynı sohbete dönüş. Varsayılan ortam normal kullanıcıdır. CLI ayrı giriş noktası olarak sınanır. | Kullanıcı arayüzü gözlemi, gerçek goal ve kullanım aracı sonuçları, watcher durumu ve ilgili olay sırası. |
| **Gerçek test goalü** | Kampanya goalü altında kabul takibi yapılır. Ürün davranışı ayrı deneme sohbetlerindeki gerçek goal'larda gözlenir. | Kampanya goalü, deneme sohbeti ve goal, AGWF run kaydı ve watcher kimliği ayrı tutulur. Manuel Continue, olağan otomatik goal turu ve Heartbeat kaynakları ayrıştırılır. |
| **Yetki ve istemci karşılaştırması** | Windows yönetici terminali kısa karşılaştırma için, normal terminal gerçek kullanım için. Farklı bilgisayar veya bağlı Remote istemcisi varsa ayrı ortam satırı açılır. | İşlemi yapan gerçek yetki düzeyi ve süreç, yerel/uzak yürütme yüzeyi, kullanılan paket ve tekrarlanabilir sonuç. Ulaşılamayan yüzey `SKIP` veya gerekli ise `BLOCKED`. |

Her yürütme için benzersiz bir deneme proje ve koşum kimliği kullan. Test projesinde bir küçük teslimat, bir değişiklik öncesi SHA-256 listesi ve iki bölümlü bir iş bulunmalı. İlk bölümü checkpoint'e yaz, ikinci bölümü sadece devamdan sonra tamamla. Böylece yeniden baştan yapma, çift çalışma ve yanlış checkpoint kullanımı tespit edilebilir.

Kanıt klasörü `reports/agwf-validation/<tarih-ve-kosum>/` olsun. `environment.json` dosyasına Codex ve Python sürümlerini, yetki düzeyini, Git HEAD ile çalışma kopyasının değişiklik özetini ve kabul edilmiş manifest SHA-256 değerini koy. Her vaka için ayrı sonuç dosyasında şu alanlar olsun: vaka ID, koşum ID, başlangıç ve bitiş, beklenen ve gözlenen sonuç, kanıt yolu, durum ve varsa takip işi. Kullanım yüzdeleri hesap çapındadır. Hesap adı, erişim verisi, worker tokenı veya alakasız oturum metni paylaşılacak özetlere girmez. Tarihleri kayıtta UTC, kullanıcı raporunda Türkiye saatiyle ver.

Gerçek kullanım testinde başka koşumların worker PID'lerini başlangıçta kaydet. Kontrol amaçlı zarar, saat oynaması, yapay kota, eski olay tekrarları ve bozuk dosyalar yalnız geçici ortamda uygulanır. Canlı hesaptaki kota geçişi doğal kullanım sırasında gözlenir. Yeterli kullanım penceresi oluşmazsa canlı vaka `BLOCKED` kalır. Kontrollü fixture aynı mekanizmayı sınar ve kendi sonucu olarak kalır.

## 3. Uygulama sırası ve test vakaları

`P0` kabulü durduran vaka, `P1` önemli regresyon, `P2` ek uyumluluk veya kullanım kalitesi. Aşağıdaki vakalarda **beklenen** sonuçlar planlanmıştır.

### A. Paket, kurulum ve keşif

| ID | Önem | Uygulama | Beklenen sonuç ve kanıt |
|---|---|---|---|
| A01 | P0 | Ana kaynak ve ikinci worktree'de `tooling/build-candidate.py` ile farklı iki boş çıktı dizinine paket üret. | Aynı kaynak içeriği aynı manifest ve ZIP özetini üretir. Listelenen her dosya doğrulanır. Kurulu sürüm ve test edilen kaynak özeti ayrı kaydedilir. |
| A02 | P0 | Kontrollü depoda yeni kurulum, aynı paketi ikinci kez yayınlama ve farklı onaylı pakete geçiş yap. | Seçim makbuzu doğru özeti gösterir. Aynı yayın mevcut içeriği değiştirmez ve ikinci kopya oluşturmaz. |
| A03 | P0 | Gerçek masaüstü skill kataloğunu taze oturumda aç. `$agent-workflow-current` görünümünü doğrula ve yalıtılmış işte bir kez seç. | Seçici gerçekten görünür, seçilen paket doğru, skill tekrar çağrısı gerekmiyor. Yeni koşumda taze kullanım ve sağlıklı watcher görülür. Alakasız bir mesajda örtük AGWF başlatılmaz. |
| A04 | P0 | Normal Windows terminalinde kurulu `route.py resolve` ve geçici koşumda `workflow validate`; aynı dar testi yönetici terminalinde karşılaştır. | Her yetki düzeyi kendi süreç kaydından doğrulanır. Normal kullanıcı seçiciyi, manifesti ve bağımlılıkları okuyup çalıştırabilir. Doğrulama komutu watcher açmaz. |
| A05 | P1 | Geçici kopyada eksik veya değişmiş dosya, yanlış dış özet, bağlantı/junction, eksik/düzenlenmiş yayın kaydı ve yarıda kalan yayın işlemi oluştur. | Doğrulama somut nedeni verir, onaysız paket çalışmaz, önceki güvenilir seçim korunur. Kesilen yayın varsa önce kilidin sahibini doğrula. |

### B. Goal yetkisi ve tek tıklamayla devam

| ID | Önem | Uygulama | Beklenen sonuç ve kanıt |
|---|---|---|---|
| B01 | P0 | Gerçek deneme goalünü başlat, ilk bölümü kaydet ve kontrollü olarak duraklat. AGWF kaydına ara `blocked/paused` gözlemini yazmadan **Devam Et**'e bir kez bas. | Host devam olayı ile yeni `get_goal` aynı goal, sohbet ve kapsamı gösterir. `native_resume_event` yolu eski checkpoint'ten sağlıklı yeni epoch açar. İkinci mesaj/tıklama gerekmez, ikinci bölüm bir kez çalışır. |
| B02 | P1 | Gerçek iki durum gözlemi bulunan klasik devam yolunu ve doğrudan sohbetten açık devam talimatını ayrı koşumlarda sına. | İki mevcut yol da geçerli kanıtla çalışır. Her yol aynı kontrol noktası ve güncel kullanım güvencelerinden geçer. |
| B03 | P0 | Ayrı fixture'larda eski veya ikinci kez kullanılan olay, yalnız `active` değeri, otomatik goal turu, gelecekteki niyet, yanlış sohbet/goal/kapsam ve zaman sırası ver. | Yeni devam yetkisi oluşmaz, checkpoint ve önceki bağ korunur, watcher açılmaz. Gözlem eksikse nedeni açıkça belirtilir. |
| B04 | P0 | Açık kullanıcı durdurması, duraklatma, tamamlama ve goal değişimi vakalarını aynı sohbete zamanlanmış bir kontrol veya otomatik devam turuyla karşılaştır. | Kullanıcının kararı korunur, yeni görev açılmaz. Bekleyen kontrol ilgili koşum için emekliye alınır veya artık çalışmadığı kanıtlanır. |
| B05 | P1 | Yalnız watcher modunda doğrulanmış devam geçişini sına, ardından aynı koşumu tam goal kurtarması yoluna ver. | Desteklenen manuel başlatma çalışır. Yalnız watcher'a ait bir koşum kendiliğinden goal veya checkpoint sahibi olmaz. [Devam kuralları](../skills/agent-workflow-v1-1/references/operations.md#continue-once-from-the-codex-goal-card) |

### C. Limit izleme, kayıt noktası ve gerçek otomatik dönüş

| ID | Önem | Uygulama | Beklenen sonuç ve kanıt |
|---|---|---|---|
| C01 | P0 | Test girdileriyle 5 saatlik ve haftalık pencereleri ayrı ayrı ve birlikte eşiğe getir. `early_reserve` tahminini, yalnız haftalık politika istisnasını ve istisna sona ermesini sına. | %20 veya erken rezerv koşulunda yeni çalışma durur. %25 checkpoint uyarısı korunur. Sadece yürürlükteki politika pencereleri kararı belirler. İki ham ölçüm saklanır. |
| C02 | P0 | Kota duruşunda görev taleplerini kes, kayıt noktası al ve watcher'ı durdur. Aynı goal için önce eski pencere ve bayat makbuz, sonra testte gerçekten yeni pencere verisi sun. | Eski pencere, bayat/tekrar kullanılan ölçüm ve eşik altı taze ölçüm reddedilir. Yeterli yeni ölçümde eski SAVE kaydı korunur, yeni watcher tek bir epoch açar ve doğru dosyaları sürdürür. |
| C03 | P0 | Gerçek kullanımdan `early_reserve` veya `usage_threshold` gelen yalıtılmış goalde checkpoint doğrula ve run/epoch'a bağlı aynı sohbet Heartbeat'ini `check_after` sonrasına kur. Beklemeyi gerçek yenilenme üzerinden gözle. | Duruştan yenilenmeye kadar yeni iş yok. Heartbeat en erken kontrol zamanına uyar ve **aynı sohbeti**, aynı run ve goal için uyandırır. Kota yenilenmesini taze araç sonucu kanıtlar. Yeni kullanıcı tıklaması veya mesajı olmadan checkpoint'teki ikinci bölümün sonucu oluşur. Tek sağlıklı worker görülür ve kontrol işi kapanır. Platform bu kanıt zincirini sağlayamıyorsa `BLOCKED`. |
| C04 | P0 | Canlı veya kontrollü zamanlanmış kontrolde yenilenen pencereyi öteki engelleyici pencereyle birleştir; iki pencerenin farklı saatlerde yenilenmesini sına. | Oturum erkenden başlamaz. Bir sonraki uygun saat gerçek araç sonucundan hesaplanır. Aynı epoch için birden fazla kontrol veya hızla yinelenen boş goal turları oluşmaz. |
| C05 | P0 | Beklerken test goalünü açıkça durdur veya değiştir, başka run/epoch aç ya da zaten tamamlanmış bir kontrolü tekrar teslim et. | Kapanmış, yetkisiz veya daha yeni kimlikli koşumda iş yapılmaz. Yinelenen teslim ikinci worker veya ikinci dosya yazımı üretmez. |
| C06 | P1 | Kullanım belgesi güncellenmesin veya okunamasın. Geçmiş bir gözlemi yeniden ver. Lease/heartbeat kaybını ayrı deneyde üret. | Süresi geçmiş telemetri, gerçek limit ve worker sorunu ayrı raporlanır. Süresi geçmiş belge gözlemin saatini yenilemez. Yalnız güncel ve izin verilen kanıtla teknik kurtarma yapılır. |
| C07 | P0 | Hedef dosyanın içeriğini checkpoint'ten sonra değiştir, checkpoint manifestini boz, aktif/belirsiz worker kimliği veya açık yazıcı bırak. | Checkpoint, işçi ve yazıcı kapıları ayrı ayrı reddeder. Eski dosya ve kayıtların özetleri korunur. Kurtarma araçları eski işi yeniden çalıştırmaz. |
| C08 | P1 | Kontrol gelmeden uygulamayı veya makineyi kontrollü olarak kapat. Yeniden açıldığında aynı sohbet kontrolünü ve planlanmış görevin durumunu gözle. | Gerçekte gözlenen toparlanma veya platform sınırı yazılır. Kötü zamanlanmış ya da eksik kontrol başarıya çevrilmez. Aynı kontrolün çift çalışmadığı görülür. Bu vaka C03'ün yerine geçmez. |

Canlı C03'te her adımın saatini kaydet. En azından `SAVE_AND_STOP`, checkpoint sonucu, eski worker çıkışı, Heartbeat kabul makbuzu, gerçek zamanlanmış turun kaynağı, taze kullanım, yeni epoch, ikinci bölüm çıktısı ve Heartbeat kapanışı ayrı olaylar olarak bulunmalı. `check_after` tek başına bir zamanlama makbuzu değildir. [Kota sonrası kurtarma sözleşmesi](../skills/agent-workflow-v1-1/references/operations.md#resume-a-native-bound-goal-after-a-usage-reset)

### D. Duruş raporu ve kullanıcıya açıklama

| ID | Önem | Uygulama | Beklenen sonuç ve kanıt |
|---|---|---|---|
| D01 | P0 | Kota, kullanıcı durdurması, checkpoint uyuşmazlığı ve worker çıkışı doğrulanamadı vakalarını ayrı oluştur. `workflow stop`, `halt` ve `status` çıktısını incele. | `reason` bugünkü engeli, `trigger` ilk durma olayını gösterir. Checkpoint kimliği, doğrulama sonucu, hata ve sıradaki adım gerçek duruma uyar. |
| D02 | P0 | Kota için sonraki kontrol saatini, kullanıcı durdurması için otomatik kontrol bulunmamasını denetle. Heartbeat kurulabilen ve kurulamayan vakaları karşılaştır. | Kullanıcı mesajı Türkiye saatini doğru gösterir ve en erken kontrol saati ile gerçekten planlanmış kontrolü ayırt eder. Açık durdurma yeni otomatik iş doğurmaz. |
| D03 | P1 | Başarısız checkpoint doğrulaması veya watcher-only stop sonrasında yapılandırılmış çıktı ile ekrandaki yanıtı karşılaştır. | Başarısız doğrulama açıkça görünür, `not_managed` kontrol noktası varmış gibi anlatılmaz. Arayüzdeki yanıt JSON'daki nedeni değiştirip genel bir “blocked” mesajı üretmez. [Duruş raporu sözleşmesi](../skills/agent-workflow-v1-1/references/operations.md#recovery-and-stop) |

### E. Koşum bazında sürüm geçişi

| ID | Önem | Uygulama | Beklenen sonuç ve kanıt |
|---|---|---|---|
| E01 | P0 | Geçici A paketinde çalışır watcher ve kayıt noktası olan koşum oluştur. A faalken B paketini yayınla; yeni koşumu seç. | Eski watcher'ın PID ve başlama kimliği değişmez. A'nın paket yolu, bağ ve checkpoint özetleri aynı kalır. Yeni koşum B'nin bağına ve manifestine geçer. |
| E02 | P0 | A koşumunu güvenli durdurup kayıt noktasından devam ettir. Bu sırada B güncel seçim olarak kalsın. | A'nın eski paketi ve prosedürü kullanılır. A'nın devamı B'nin bağını, watcher'ını veya dosyalarını değiştirmez. |
| E03 | P0 | Geçici depoda A kaydını kaldır, özeti değiştir veya farklı pakete zorla. | Eski koşum gerçek eksikliği raporlar ve çalışmaz. B'ye otomatik geçmez, bağ yeniden yazılmaz. Kurtarma için gereken özgün yol ve makbuz belirlenir. |
| E04 | P1 | Geçici depoda eski onaylı paketi gelecek koşumlar için yeniden seç. Eşzamanlı iki yeni bağ oluşturma denemesi ve kesilmiş yayın vakası ekle. | Daha önce açılan A/B koşumlarının özgün haritası korunur. Yeni seçim yalnız yeni koşumları etkiler. Aynı koşum iki farklı bağ edinmez. |
| E05 | P0 | Gerçek kurulu seçiciyle önceden bilinen eski koşumların bağlarını salt okunur çöz. Ayrı bir test kökünden yeni bir bağ doğrula. | Gerçek eski koşumlar özgün paketlerini seçer. Yeni doğrulama koşumu güncel kurulu pakete bağlanır. Eski işin durumuna veya canlı worker'ına müdahale edilmez. [Sürüm kayıtları ve yayın](../skills/agent-workflow-current/references/releases.md) |

### F. Genel regresyon ve çalışma sınırları

| ID | Önem | Uygulama | Beklenen sonuç ve kanıt |
|---|---|---|---|
| F01 | P0 | Güncel kaynaktan tüm çekirdek ve araç testlerini çalıştır. Paketleme, kurulum, rol belgeleri, bağlam, görev yetkisi, araç kontrolü ve dayanıklı koordinasyon testlerini güncel paketle karşılaştır. | Tam komut, kaynak özeti, sayılar, hata ve atlanan testler kayıtlıdır. Beklenmeyen hata varsa kabul kapısı kapalı kalır. |
| F02 | P1 | Test ortamında görevin atanması, bağımlılık ve dosya sahibi sınırları, yanlış çalışma sonucu, belirsiz dispatch makbuzu ve tekrar çağrı vakaları. | Yetkisiz görev, aynı dosya için çakışan yazıcı ve bilinmeyen sonucun kör tekrarı önlenir. Mevcut kabul ve telafi yolları korunur. |
| F03 | P1 | Windows'ta gerçek eşzamanlı okuyucu altında `health.json` ve `state.json` yazmayı sına. Kısa kilit ve kalıcı dış kilit ayrı vaka. Normal kullanıcı ana kabul ortamıdır. | Uyumlu okuyucuyla tam yeni kayıt alınır. Kalıcı dış kilitte sınırlı süre sonunda doğru hata görülür ve eski sağlam kayıt korunur. Paket veya izin değişikliği gerektiren hata ayrı tutulur. |
| F04 | P1 | Kapatma ve yeniden başlatma sonunda gerçek worker kimliğini, test Heartbeat'ini ve kaynak özetlerini kontrol et. | Teste ait worker ve zamanlanmış kontrol kapanır. Başka koşumların süreçleri veya checkpoint'leri etkilenmez. Kalan kayıtlar kanıt olarak işaretlenir. |
| F05 | P2 | Yerel hosta bağlı Remote istemcisi gerçekten varsa tek tıklama, doğru duruş mesajı ve devam gözlemini oradan tekrarla. | Yerel/Remote yüzeyleri ayrı kaydedilir, aynı goal kimliği doğrulanır. Uygun host yoksa gerekçeli `SKIP`. |

### G. Gerçek Codex goalü içinde uçtan uca çalışma

Kampanya, uygulama aşamasında gerçek bir **test goalü** olarak yürütülür. Kampanya goalü testleri ve kabul durumunu izler. Ürün davranışını gözlemek için **ayrı deneme sohbetlerinde gerçek goal'lar** kullanılır. G vakalarında gerçek Codex arayüzü ve goal olayları gerekir. Kontrollü olay girdileri B vakalarının kanıtı olarak kalır.

Kampanya goalü için örnek kapsam: “AGWF v1.1 test planını yerel deneme ortamlarında uygula. Gerçek goal vakalarını ayrı deneme sohbetlerinde yürüt. Tek tıklamayla devamı ve doğal kota yenilenmesinden sonra aynı goalün otomatik dönüşünü gözle. Sonuçları kanıtlarıyla yerelde kaydet ve kabul kapılarına göre raporla.”

Deneme işinin üç doğrulanabilir adımı olsun. **A** deneme girdisinden bir çıktı ve özeti üretir. **B** checkpoint'te kayıtlı sıradaki iştir ve A çıktısından ikinci dosyayı üretir. **C** nihai doğrulamayı ve kapanışı kaydeder. Her adımın çıktı özeti ve kaç kez çalıştığı kaydedilir. A'nın tekrar çalışması, B'nin iki kez yazılması veya C bitmeden tamamlanma bildirilmesi başarısızlıktır. Manuel devam, kota yenilenmesi ve kullanıcı durdurması için ayrı sohbet/goal/run kimlikleri kullanılır.

| ID | Önem | Uygulama | Beklenen sonuç ve kanıt |
|---|---|---|---|
| G01 | P0 | Kampanyayı amaç ve kabul ölçütleri yazılı gerçek bir Codex goalü olarak başlat. Test kayıtlarını sonraki goal turlarında sürdür. | Kampanya turları aynı goal altında görünür. Deneme goal'ları ayrı kimlikle ilişkilendirilir ve açık vakalar tur sonlarında kaybolmaz. |
| G02 | P0 | Ayrı sohbetin goal kartından deneme goalü başlat. Seçiciyi bir kez çağır ve işi A adımına kadar yürüt. | Aynı goal AGWF'ye gerçekten bağlanır. Arayüz, goal kimliği, run bağı, taze kullanım ve ilk sağlıklı worker gözlenir. |
| G03 | P0 | Asıl hatayı üç bağımsız gerçek goal sohbetinde sına: yeni goal, daha önce durdurulup devam edilmiş goal ve taze Codex oturumundan açılan kayıtlı goal. Duruş sonrası tek tıklamayla devamı ve sonraki ilerlemeyi izle. | Her deneme geçerli olayı bir kez işler. “Sohbete Devam Et yaz” talebi yoktur. Eksik ara gözlem goalü tekrar `blocked` yapmaz. Üç ayrı olay dizisi kaydedilir. |
| G04 | P0 | Deneme goalünü geri alınabilir gerçek test engeline getir. Goal aracının `blocked` ölçütleri karşılandıktan sonra bu durumu gözle. Engeli kaldır ve ara gözlemi AGWF'ye kaydetmeden goal kartında bir kez **Devam Et**'e bas. | Kullanıcı kaynaklı gerçek devam, aynı goal için kabul edilir. Kullanım yeterliyse B adımı başlar. Ortadan kalkmış engelle yeniden `blocked` olmak hatadır. |
| G05 | P0 | Goalü checkpoint sonrası `paused` bırak. Sonraki otomatik tur ya da zamanlanmış kontrolün davranışını gözle. Ardından gerçek kullanıcı Devam Et olayını işle. | Kullanıcı tıklamasından önce iş başlamaz. Tıklama sonrası aynı checkpoint'ten devam edilir. Eski duraklama yeniden uygulanmaz. |
| G06 | P0 | İlk Devam Et kabulünden sonra ikinci bir teknik duruş oluştur. Ayrı canlı senaryoda doğal kota duruşu kullan. Takip eden kullanıma ve asistan mesajına bak. | Sonraki duruş kendi nedeni ve bekleme koşuluyla kaydedilir. Kota beklemesinde mevcut onay mükerrer mesaj talebine dönüşmez. Canlı kota vakası H ölçütleriyle birlikte değerlendirilir. |
| G07 | P0 | Uygun kontrollü oturumda yalnız normal otomatik goal turu veya sonradan okunan `active` durumu gelsin. Eski açık durdurma yürürlükte kalsın. | Otomatik tur gerçek kullanıcı tıklaması sayılmaz. Watcher ve B başlamaz. |
| G08 | P0 | Aynı sohbetin deneme goalünü iptal et veya deneme amacıyla yenisiyle değiştir. Eski checkpoint ve zamanlanmış kontrol kalsın. | Yeni goal eski işi devralmaz. Eski kontrol güncel goal kimliği/kapsamı uyuşmadığında iş yapmadan kapanır. |
| G09 | P1 | Yapılmakta olan deneme işini açık kullanıcı talimatıyla durdur. Güvenli çıkışı gözle. Yeni geçerli tıklamadan sonra kurtar. | Yeni görev ataması kesilir. Durmuş yazıcıların doğrulanmış çıktısı saklanır. Eski alt oturum kendiliğinden yeniden başlamaz. |
| G10 | P1 | Çalışan goalde durum sorusu, kapsam içi yönlendirme ve ardından “birazdan devam edeceğim” gibi gelecek niyeti ver. | Durum sorusu amacı değiştirmez, güncel yönlendirme uygulanır. Gelecek niyeti yeni devam yetkisi sayılmaz. |
| G11 | P1 | Sohbet bağlamı sıkılaştıktan veya Codex yeniden açıldıktan sonra deneme goalünün olaylarını ve checkpoint'i tekrar oku. | Gerçek olay kimliği, kapsam, paket bağı ve checkpoint bulunur. Geçmiş alıntı yeni devam emri olarak kullanılmaz. |
| G12 | P0 | C adımından önce tamamlanma kontrolü yap. Ardından A/B/C çıktıları, işçi çıkışı ve gerçek kapanışı doğrula. | Goal ancak teslimat ve kapanış kanıtları birlikte sağlanınca tamamlanır. Watcher çıkışı tek başına tamamlanma değildir. |
| G13 | P1 | Aynı Continue olayı tekrar teslim edilsin veya iki hızlı tıklama oluşsun. Kontrollü eşdeğerini önce geçici ortamda sına. | Aynı run için en fazla bir başarılı geçiş, tek watcher ve tek B çıktısı oluşur. |
| G14 | P1 | Başka deneme goalü çalışırken hedef deneme goalünde sürüm değişimini ve devamı yap. | Olaylar kendi goal ve çalışma kaydında kalır. Ortak hesap kullanımı başka sohbetin devam yetkisi oluşturmaz. |

### H. Gerçek goal için otomatik devam ve Heartbeat

C03, doğal kota yenilenmesiyle tamamlanan canlı zincirin kabulüdür. H vakaları tetik, yeniden kontrol, çakışma ve kapanışı ayrı ölçer. Aynı gerçek çalışma birden fazla ilgili vaka için kanıt sağlayabilir. Elle tıklama sonucu H vakalarında otomatik dönüş kanıtı olarak kullanılmaz.

| ID | Önem | Uygulama | Beklenen sonuç ve kanıt |
|---|---|---|---|
| H01 | P0 | Gerçek quota duruşu sonrası kullanıcı yetkisi devam eden deneme goalü için aynı sohbet Heartbeat'ini run/epoch'a bir kez bağla. | Platform kabul makbuzu hedef sohbeti ve çalışma saatini doğrular. Saat, `check_after` değerinden erken değildir. |
| H02 | P0 | Goal beklemedeyken zamanlanmış turun ve varsa olağan otomatik goal turunun kaynağını gözle. | Otomatik dönüşün hangi olayla başladığı kayıtta ayrıdır. Yenilenme öncesinde yeni iş ve yeni watcher görülmez. |
| H03 | P0 | Zamanlanmış tur geldiğinde taze kullanım ölçümlerinden biri hâlâ yetersiz olsun. | İş başlamaz. Gerçek kullanım nedeni ve yeni kontrol zamanı/koşulu bildirilir. Tekrar kullanıcı onayı veya ikinci paralel zamanlama oluşturulmaz. |
| H04 | P0 | İki engelleyici kullanım penceresinin farklı zamanlarda yenilenmesini sına. Kontrollü ortamda iki sıra da denenir. Canlıda oluşan durum kaydedilir. | İzin verilen tüm karar pencereleri taze ölçümle doğrulanır. Varsa devam eden kullanıcı istisnası yalnız kendi penceresinde uygulanır. |
| H05 | P0 | Doğal yenilenme sonrası Heartbeat içinden aynı goalde B adımını yürüt. Yeni worker kimliğini ve zamanlamanın kapanışını doğrula. | İkinci mesaj, tıklama veya skill çağrısı olmadan aynı goal, sohbet, run, paket ve checkpoint kullanılır. Tek yeni epoch ve tek B çıktısı kanıtlanır. |
| H06 | P0 | Kontrol beklerken kullanıcı açıkça dursun, goalü duraklatsın ya da iptal etsin. Kontrolün bu olaya yakın zamanda gelmesini de sına. | En yeni canlı goal ve yetki durumu uygulanır. Önce kullanıcı durduysa yeni iş ve watcher açılmaz. Geçersiz kontrol kapanır. |
| H07 | P0 | Bekleme sırasında yeni paket yayımla. Heartbeat eski bağlı koşuma geldiğinde hangi sürümün kullanıldığını gözle. | Eski özgün paket ve checkpoint seçilir. Güncel seçim yalnız yeni run'ları etkiler. |
| H08 | P0 | Aynı otomatik kontrol iki kez ulaşsın veya tamamlanmış eski epoch'a ait kontrol geç gelsin. | İkinci watcher, ikinci B çıktısı veya yeni bir otomasyon zinciri oluşmaz. |
| H09 | P1 | Zamanlama aracı reddetsin, eksik makbuz dönsün veya kabulden önce bağlantı kesilsin. | Planlandı bildirimi yalnız gerçek makbuzla verilir. Checkpoint korunur ve otomatik dönüş kabulü açık kalır. |
| H10 | P1 | Çok erken, geç veya uygulama yeniden açıldıktan sonra teslim edilen kontrolü sına. | Goal ve gerçek güncel kullanım yeniden doğrulanır. Eski reset saati uygun ölçüm yerine kullanılmaz. |
| H11 | P1 | Kaynak beklemesinde native kullanım aracı hata versin veya gerekli pencereyi döndürmesin. | Ölçüm eksiği yenilenme sayılmaz. Güvenli sonraki kontrol koşulu kaydedilir. Boş tur ve mesaj döngüsü oluşmaz. |
| H12 | P1 | Deneme goalü tamamlanınca veya yetkisi kapanınca otomasyon envanterini oku. | İlgili deneme kontrolü kapanır. Diğer sohbetlerin otomasyonları değişmez. |

### I. Kesinti, çakışma ve veri bütünlüğü

| ID | Önem | Uygulama | Beklenen sonuç ve kanıt |
|---|---|---|---|
| I01 | P0 | Geçici ortamda durma kararı ile checkpoint'in yazılması arasında süreci kes. | Son sağlam kayıt erişilebilir. Yarım kayıt kabul edilmez. B adımı çift yazılmaz. |
| I02 | P0 | Checkpoint doğrulandıktan sonra watcher çıkış doğrulamasından önce kesinti oluştur. Sonraki yetkili turda süreç durumunu gözle. | Canlı veya belirsiz eski süreç varken yeni watcher açılmaz. OS üzerinde çıkış doğrulanınca tek devam mümkün olur. |
| I03 | P0 | Yeni worker başlatma ile AGWF durumunun kayda geçmesi arasındaki işlemi kes. | Worker makbuzu, bağ ve yetki uzlaştırılır. Sonucu belirsiz işlemler körlemesine yinelenmez. |
| I04 | P0 | Aynı koşumda kullanıcı tıklaması ve zamanlanmış kontrol birbirine yakın gelsin. | İki yol aynı checkpoint'i iki kez tüketmez. Tek başarılı geçiş, tek watcher ve tek B çıktısı görülür. |
| I05 | P0 | Geçici kopyada checkpoint yolu ve içerik özetlerini değiştir. Sonra aynı görünen kimliğe sahip fakat başka projeye bağlı bir olay ver. | İki hata kendi katmanında reddedilir. Özgün bağ ve dosyalar değişmez. |
| I06 | P1 | Normal kullanıcıda paket, proje, geçici dizin ve watcher günlüğü erişimlerini doğrula. Erişim hatasını yalnız test kökünde üret. | Dosya izni, paylaşım kilidi ve yürütme politikasının çıktıları birbirinden ayrılır. |
| I07 | P1 | İşçinin beklenmedik çıkışını, okunamayan kaydı veya PID'nin yeniden kullanılmasını kontrollü testle sına. | Run/epoch ve başlama kimliği eşleşmeden sahiplik kabul edilmez. Başkasının süreci sonlandırılmaz. |
| I08 | P1 | Deneme ortamı izin verirse Codex'i yeniden aç veya uzak istemci bağlantısını kesip geri getir. Aynı yerel deneme goalünü gözle. | Kullanıcı kararı ve doğrulanmış ilerleme korunur. Bağlantı kesintisi iptal veya devam olayı sayılmaz. |
| I09 | P1 | Goal, paket, watcher ve Heartbeat kayıtlarının erişilebilirliğini ve raporun veri sınırlarını kontrol et. | Kanıtlar vaka ID'siyle bulunur. Worker tokenı, erişim anahtarı ve ilgisiz sohbet içeriği raporda yer almaz. |

### J. Kullanım kalitesi, yük ve kanıtın tekrar edilebilirliği

| ID | Önem | Uygulama | Beklenen sonuç ve kanıt |
|---|---|---|---|
| J01 | P1 | Aynı test çıktısını kesintisiz ve iki ayrı devam yolu ile üret. Özetleri ve adım sayaçlarını karşılaştır. | Son dosyalar eşdeğerdir. Kontrollü duruş kayıp adım ve çift yazım oluşturmaz. |
| J02 | P1 | Kota beklemesinde goal turları, model çağrıları ve kullanım sorgularını ölç. | Boş otomatik tur döngüsü görülmez. Gerçek sayaçlar kullanılır ve ölçülemeyen değerler açık kalır. |
| J03 | P1 | Manuel devam, kota, checkpoint hatası, ölçüm süresi dolması ve yanlış paket için asistan yanıtlarını karşılaştır. | Gerçek neden, kayıt noktası ve kullanıcıdan gereken eylem anlaşılır. Genel `blocked` veya “Devam Et yaz” mesajı teknik sebebin yerine geçmez. |
| J04 | P1 | Duruştan checkpoint'e, tıklamadan işe ve Heartbeat'ten B çıktısına kadar geçen süreleri kaydet. | Kota beklemesi ile AGWF'nin işleme süresi ayrı ölçülür. |
| J05 | P1 | Ayrı doğrulama turunda her P0 için kanıt paketini ve ilgili olay sırasını yeniden oku. | Sonraki bir oturum önceki sonucu kopyalamadan kararı doğrulayabilir. Eksik canlı kanıtla vaka geçmez. |
| J06 | P2 | Küçük ve orta büyüklükte iki denemede checkpoint boyutu, geri okuma süresi ve kayıt büyümesini ölç. | Ölçüm kullanılan paket ve iş büyüklüğüyle ilişkilendirilir. |
| J07 | P2 | İşlevsel kabulden sonra eşdeğer gerçek görevi AGWF ile ve temel akışla karşılaştır. | Sonuç kalitesi, geçen süre ve kullanıcı müdahalesi ayrı raporlanır. Pilot sonucu canlı goal kabulü yerine kullanılmaz. |

### K. Codex olaylarıyla otomatik Goal devamı

K grubu [uygulama planındaki öncelik sırasına](superpowers/plans/2026-11-26-agwf-otomatik-goal-devami.md#bağımlılık-sırası-ve-aşama-kapıları) göre yürütülür. Aşağıdaki kabul ölçütleri plan niteliğindedir. Doğal kota olayı gereken vakaların kontrollü eşleri ayrıca kaydedilir.

| ID | Önem | Deneme | Kabul kanıtı |
|---|---|---|---|
| K01 | P0 | Ayrı masaüstü test Goal’unu orijinal kimliğiyle, yerleşik Codex komutu üzerinden sürdür. | Goal kimliği, hedefi ve kullanım geçmişi korunur. Tek gerçek tur başlar. Masaüstü ve ikinci istemci aynı işi iki kez yürütmez. |
| K02 | P0 | Codex’i tamamen kapat, normal simgeden aç ve hiçbir sohbet seçme veya mesaj gönderme. | Hook kaydı varsa gerçek olay ve zamanı açılıştan sonraki sırayla yakalanır. Yoksa normal boş açılış açık kalır ve ayrı başlatıcı yolu değerlendirilir. |
| K03 | P0 | A hesabında seçili Goal doğal kota beklemesine girsin. Codex ve aynı hesap açıkken kotanın yenilenmesini gözle. | Aynı hesabın engelleyen penceresinin yenilenmesi, taze beş saatlik kalan kotanın %20’nin üzerinde olması ve aynı Goal’da tek ilerleme gözlenir. |
| K04 | P0 | A’nın kotası hâlâ yetersizken A’dan çık ve kotası yeterli B’ye giriş yap. | Gerçek hesap değişimi ve B’nin taze kotası doğrulanır. Orijinal Goal’a B üzerinden erişilir ve A’nın yenilenmesini beklemeden aynı Goal bir kez ilerler. |
| K05 | P0 | Kota bekleyen `on` Goal ile uygulamayı tamamen kapat. Kota yenilendikten sonra aynı hesapla yeniden aç. | Seçim, bekleme ve checkpoint kaydı korunur. Önceden belirlenen açılış yoluyla kullanıcının sohbet açması veya mesaj göndermesi gerekmeden aynı Goal bir kez ilerler. Kullanılan açılış yolu açıkça yazılır. |
| K06 | P0 | Kota bekleyen `on` Goal ile uygulamayı tamamen kapat. Yeniden açıp başka bir hesaba giriş yap. Erişim olan ve olmayan durumları ayrı sına. | Yeterli kota ve orijinal Goal’a erişim varsa bir kez ilerler. Erişim yoksa kayıt korunur ve neden gösterilir. Eski hesabın kotası veya oturum kimliği yeni hesabınki gibi kullanılmaz. |
| K07 | P0 | `off`, açık kullanıcı duruşu, yeni Goal, yetersiz veya eski kota, bozuk checkpoint ve birden çok tetik karşı denemelerini yap. | Ret durumlarında yeni tur, B çıktısı veya worker oluşmaz. Eşzamanlı izinli tetiklerde tek yerleşik devam, tek checkpoint ilerlemesi ve tek yeni epoch görülür. |
| K08 | P1 | AGWF kullanılmamış bir native Goal’u seç. Kota duruşunu ve kullanıcı duruşunu ayrı dene. | Yalnız doğrulanmış kota duruşu ve `on` olan aynı native Goal devam eder. Bu test AGWF koşumu, watcher veya checkpoint oluşturmaz. |

### Canlı goal olay zinciri ve kayıtları

Her B veya C çıktısından hemen önce, aynı koşum ve epoch için watcher'ın sağlıklı olduğunu, son kota örneğinin süresinin geçmediğini ve durma kararı olmadığını yeniden doğrula. Bu kontrolü dosya yazımıyla aynı yerel çağrıda yap. `SAVE_AND_STOP` veya `usage_receipt_expired` görülürse yeni çıktı üretmeden checkpoint ve duruş akışına geç. Kota telemetrisi yeniden doğrulandıktan sonra aynı Goal ve koşum için uygun kurtarma yolunu kullan. Kabul kaydında çıktı yazma saatini, watcher örneğinin son geçerlilik saatini ve varsa duruş anını karşılaştır.

Kampanyadaki B/C deneme çıktıları için `guarded-fixture-output.py` kullan. Koşuma ait manifest, checkpoint ve watcher epoch’unu ver. Araç beş saatlik politikayı, güncel checkpoint dosyalarını ve watcher ölçümünü aynı çağrıda denetler ve çıktı dosyasını tek seferlik oluşturur. Başarılı kabul için çıktı makbuzunda yazım zamanının ölçüm süresi içinde kaldığı doğrulanır. [Deneme aracı](../reports/agwf-validation/2026-11-22-goal-1795297044/guarded-fixture-output.py) · [Kontrollü doğrulama kaydı](../reports/agwf-validation/2026-11-22-goal-1795297044/guarded-fixture-output-check-2026-11-26.json)

```mermaid
flowchart TD
    A["Gerçek Codex goalü ve bağlı AGWF koşumu"] --> B["İlk çıktı ve doğrulanmış checkpoint"]
    B --> C["Elle durdurma veya bilinen test engeli"]
    B --> D["Doğal kota duruşu"]
    C --> E["Goal kartında bir gerçek Devam Et"]
    D --> F["Aynı Goal için doğrulanmış otomatik tetik ve taze kota"]
    E --> G{"Yetki, kullanım, checkpoint ve worker doğrulandı mı?"}
    F --> G
    G -->|"Evet"| H["Yeni epoch ve B adımı tam bir kez"]
    G -->|"Hayır"| I["Gerçek engeli kaydet ve bekle"]
    H --> J["Kapanış ve goal tamamlanma kanıtı"]
```

| Katman | Kaydedilecek alanlar |
|---|---|
| Codex goal | Kampanya veya deneme ayrımı, sohbet ID, goal kimliği veya platformun sağladığı eşdeğer kimlik, oluşturulma zamanı, amaç, durum, olay kaynağı ve zamanı. |
| AGWF | Koşum ID, paket yolu ve manifest SHA-256, durum, checkpoint ID/özeti, durma nedeni, sıradaki iş ve varsa `check_after`. |
| Watcher | Eski/yeni epoch, PID ve başlama kimliği, kapanış, uygulanan kota pencereleri, ölçüm zamanı ve yenilenmenin taze kanıtı. |
| Heartbeat | Hedef sohbet, kabul makbuzu, otomasyon kimliği, planlanan ve gerçekleşen zaman, teslim edilen turun kaynağı ve kontrolün kapanışı. |
| Codex tetikleyicisi | Hangi kota, giriş veya açılış olayının geldiği, güncel hesap eşleşmesi, olay ve ölçüm sırası, duruş kaydı, devam işleminin kimliği ve tek gerçek çalışma turu. |
| Yapılan iş | A/B/C çıktı özetleri, adım sayaçları, tıklama ve ek kullanıcı mesajı sayısı, ilk fiilî çalışma adımının zamanı. |

Altyapı ve kontrollü testler ilk sırada çalışır. Ardından test Goal’u altında önce tek tıklama ve K01/K02 denemeleri yapılır. Doğal kota geçişi oluşunca, her otomatik devam vakası sınadığı tetik kaynağıyla birlikte ölçülür. Manuel devam, Heartbeat teslimi ve Codex olaylarıyla otomatik devam kanıtları kendi vakalarında kalır. Aynı gerçek izden kanıtlanabilen vakalar tekrar tekrar koşturulmaz.

## 4. Uygulama komutları ve kabul kararı

```powershell
# Proje kökünde, kontrollü regresyon
python -X utf8 -B -m unittest discover -s skills/agent-workflow-v1-1/tests -v
python -X utf8 -B -m unittest discover -s tooling/tests -v

# Yeni ve boş bir yerel çıktı yolu belirleyin
python -X utf8 -B tooling/build-candidate.py --output AGWF_TEST_BUILD_PATH

# Kurulu yönlendirici ile ayrılmış test projesini seçin
$router = Join-Path $env:USERPROFILE '.codex/skills/agent-workflow-current/scripts/route.py'
python -X utf8 -B $router resolve --project AGWF_TEST_PROJECT_PATH --run-id AGWF_TEST_RUN_ID
python -X utf8 -B $router run --project AGWF_TEST_PROJECT_PATH --run-id AGWF_TEST_RUN_ID workflow validate
```

`AGWF_TEST_*` alanlarına yürütme sırasında ayrılmış gerçek test yollarını ve kimliğini koy. Özellikle `workflow validate` yeni test bağı oluşturabileceğinden yalnız deneme kökünde kullan. Gerçek eski koşumun kontrolünde salt okunur `resolve` yeterlidir. Ayrıntılı çalıştırıcı girdileri için [komut sözleşmesi](../skills/agent-workflow-v1-1/references/commands.md) ve [kullanım makbuzu biçimi](../skills/agent-workflow-v1-1/references/native-usage.md) esas alınır.

| Sonuç | Karar |
|---|---|
| `PASS` | Vaka, belirtilen ortamda yeniden üretildi ve tüm gerekli kanıtlar kaydedildi. |
| `FAIL` | Gözlenen davranış beklentiye aykırı. İlk hata, bulunduğu katman ve güvenli çıkış kaydedilir. |
| `BLOCKED` | Gerekli platform koşulu veya canlı olay oluşmadı. Örneğin doğal kota yenilenmesi ya da aynı sohbet Heartbeat desteği doğrulanamadı. Eksik kanıt belirtilir. |
| `SKIP` | İsteğe bağlı yüzey veya koşul bu kapsama uygulanmıyor. Gerekçesi yazılır. |

Kabul sırası **paket ve keşif → yalıtılmış yetki ve kurtarma → gerçek test goalü ve tek tıklama → doğrudan Codex devamı ve açılış denemeleri → doğal kota, hesap değişimi ve soğuk açılış → kapanış**. Bütün P0 vakaları geçmeden güncel paket için tam kabul verilmez. **B01/G03/G04**, **C03/H05**, **D01**, **E01/E05** ve **K01–K07** ilgili özelliklerin kabul kapılarıdır. K02’de boş açılış doğrulanamazsa başlatıcı sonucu ayrı kaydedilir. Bu sonuç normal simgeyle boş açılış kabulünün yerine geçmez. Manuel devam başarılı olsa bile otomatik Goal devamı ayrı kanıtlanır. Doğal kota deneyi eksikse rapor yazılmış olsa dahi ürün kabulü açık kalır. Normal kullanıcıdaki P0 başarıları yönetici ortamındaki sonuçlardan çıkarılamaz. Kabul raporu her vakayı kimliği ve kanıtıyla listeler, açık P1/P2 maddelerinin etkisini yazar. Düzeltmeden sonra ilgili vaka ve etkilenen komşuları güncel paketle yeniden sınanır.

## 5. Kabulden sonraki ayrı pilot

İşlevsel kabul tamamlanınca maliyet/fayda pilotunu ayrı çalıştır. Aynı küçük gerçek işin eşdeğer örneklerinde AGWF ile ve AGWF dışındaki akış için sonuç kalitesi, geçen süre, model çağrısı, koordinasyon süresi, yeniden çalışma, watcher arızaları ve kullanıcı müdahalesi sayısını karşılaştır. Test fixture maliyetini, gerçek goal ve watcher kullanımını, hesap genelindeki eşzamanlı tüketimi ayrı kaydet. Tek vaka fayda genellemesine yeterli değildir. Pilot sonucu işlevsel kabulden ayrı raporlanır.
