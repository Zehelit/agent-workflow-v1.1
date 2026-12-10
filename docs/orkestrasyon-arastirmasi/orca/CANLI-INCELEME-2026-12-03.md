# Orca canlı işçi ve terminal teslimi

> **5 Aralık 2026 kapsam kararı.** Bu belgedeki `gpt-6.1-sol` koşumları tarihsel kayıt olarak tutuluyor. Bunlardan çıkarılan görev kabulü, süre, token ve model davranışı sonuçları değerlendirme kapsamı dışında. Yeni model koşumları kendi ayar ve kanıtlarıyla belgelenir.

## GPT-6.2 Sol / xhigh tekrarı

Windows taşınabilir Orca aynı iki göreve ayrı worktree açtı. İlk denemede `worker-start` istemcisi zaman aşımına uğradı. Süre uzatıldığında iki başlangıç makbuzu `turn_start_unobserved` döndü. Yerel `--no-daemon` başlatıcısı PATH'te kullanılan ayrı kontrolde iki görev `awaiting_agent` aşamasında kaldı. Geçerli `gpt-6.2-sol / xhigh` model turu, çıktı veya ürün kapanışı doğrulanmadı. Üç test runtime'ı kapatıldı. [Standart tekrar](kanit/xhigh-2026-12-05/standard-audit.json) · [Bağımsız başlatma kontrolü](kanit/xhigh-2026-12-05/embedded-audit.json)

### Gerçek işçi ve ürün teslimi

Terminal kaydı, önceki özel başlatıcının Orca'nın kendisinin eklediği `--no-daemon` bayrağını ikinci kez eklediğini gösterdi. Tek bayrak, yeni CLI ikilisi ve fikstüre özel klasör güveniyle iki native işçi açıldı. İlk başarılı başlangıçta iki işçi de doğru dosyayı yazdı ve native turunu kapattı. Dar sandbox içindeki `worker_done` istekleri `EPERM` ile bağlantı öncesinde reddedildi. [İlk başarılı başlangıç](kanit/xhigh-2026-12-05/scoped-worker-audit.json) · [Bağlantı reddi](kanit/xhigh-2026-12-05/scoped-delivery-denied.json)

Son koşum `on-request` ile aynı iki işçiyi gerçek `worker-start` üzerinden açtı. Doğru çıktılar `2` ve `65`, iki native işçi turu `gpt-6.2-sol / xhigh`. Sandbox'ta reddedilen aynı yerel teslim komutu iki işçinin kendi terminalinde izin isteğiyle tekrar çalıştı. Codex her biri için bir `codex-auto-review / low` izin incelemesi kaydetti. İşçi turları dörder, izin incelemeleri birer model yanıtı üretti. Dış dosya kabulü **2/2**, `worker_done` ürün makbuzu **2/2** ve bağımlı görev `ready`. İki native işçi turu 39,721 saniye örtüştü. [Native kayıtlar](kanit/xhigh-2026-12-05/settled-worker-audit.json) · [İki teslim ve izin çağrısı](kanit/xhigh-2026-12-05/worker-done-receipts.json) · [Son görev durumları](kanit/xhigh-2026-12-05/task-states.json)

## Tarihsel koşumlar

3 Aralık 2026 · Orca taşınabilir `v1.4.287`, `2b532cb` · Windows x64 · Codex CLI `0.163.0`, `gpt-6.1-sol / medium`

Taşınabilir Orca'nın izole loopback runtime'ı `worker-start` ile iki gerçek Codex işi açtı. Her iş ayrı Git worktree’de bağımsız doğru sonucu yazdı. İkinci turda koordinatörün iki farklı gönderim yolu reddedildi. İşçilerin kendi terminallerinde `worker_done` çalıştıran olumlu kontrolde iki Dispatch tamamlandı ve bağımlı görev `ready` oldu. Aynı profil kapatılıp açıldıktan sonra bu sonuç kayıtlarda kaldı. [Normal koşum ve koordinatör kontrolleri](kanit/live-workers-first-2026-12-03.json) · [Yetkili terminal ve sonuçlar](kanit/live-workers-ownpane-2026-12-03.json)

## Birinci tur ve canlı worktree teslimi

Run, validation ve pricing işleri, ardından ikisini bekleyen dış kabul görevi açıldı. Her iki `worker-start`, `new-child`, `codex`, açık model/effort ve `keep-open` ile çağrıldı. Ürün iki `input_accepted` ve `turnStart: observed` makbuzu döndürdü. Native kayıtlar, makbuzdan bağımsız iki Codex oturumunu aynı iki Git worktree ile eşleştirdi. Bir dosyadaki `2` ve diğerindeki `65` dış testte doğrulandı. İki native tur en az **4,556 saniye** örtüştü. Kayıtlı iki model yanıtında cache dışı girdi + çıktı **66.975**. Bu ilk koşum dosya kabulünün hemen ardından kapatıldığı için Dispatch’ler hâlâ `dispatched` ve bağımlı görev `pending` idi. Bu anlık gözlem, işçilerin doğal akışta hiçbir zaman terminal rapor üretemeyeceği anlamına gelmez. [Koşum ve yapısal kanıt ayrımı](kanit/live-workers-first-2026-12-03.json) · [Çalıştırıcı](kanit/live_worker_probe.py)

## İkinci tur ve terminal otoritesi

| Gönderim | Ürün sonucu | Task ve bağımlılık sonucu |
|---|---|---|
| Koordinatör terminalinden `worker_done` | `worker_identity_changed` | Dispatch `dispatched`, bağımlı Task `pending` kaldı. |
| Koordinatör terminalinde `--from` ile işçi handle'ı | İki işte de `consumer_fenced`, `effectsApplied: false` | Görev kabul edilmedi. |
| İşçilerin kendi terminallerinde takip girdisi | Dış test geçtikten sonra worker'a gelen takip girdisi, kendi terminalinden `worker_done` çalıştırmasını istedi. | İki Task `completed`, Dispatch `completed/succeeded`. Bağımlı Task `ready`. |
| Aynı izole profil ve yeni runtime | Aynı iki Dispatch ve Task tekrar okunabildi. | İki tamamlanma ve bağımlının `ready` kaydı korundu. |

Olumlu kontrol, ölçüm istemcisinin işçinin terminaline açık bir takip girdisi gönderdiği koşumdur. İşçinin doğru çıktıyı üretmesi ile Orca'ya teslim makbuzu yazması bu sayede ayrı sınandı. Koşum **11 kayıtlı model yanıtı**, **373.099 ham girdi**, **334.464 cache girdisi** ve **1.302 çıktı** üretti. Cache dışı girdi + çıktı **39.937**. Bu sayılara takip girdisiyle yapılan teslim çalışması dahildir. Pricing için kaydedilmiş son yanıt var, fakat ilk native turun `task_complete` olayı kapanıştan önce kayda girmedi. Model maliyeti, doğal kullanım ile eşlenmiş karşılaştırma sayısı olarak kullanılmadı. [Native ve ürün olayları](kanit/live-workers-ownpane-2026-12-03.json) · [Yeniden açılış kaydı](kanit/live-restart-2026-12-03.json) · [Kanıt doğrulayıcısı](kanit/audit_live_worker.py)

## Kapanış

**Güçlü taraf**, doğru işçiden gelen terminal kabulünü, bağımlılık serbest bırakmasını ve süreç görünümünü ayrı tutması. Yanlış pane ve koordinatörden aktarılan handle bu kontrolde kabul edilmedi. **Operasyon sınırı**, dosya ortaya çıkınca Dispatch kapanmıyor. Çalışanlar terminal teslim kontratını tamamlayana kadar bağımlı iş bekliyor. Restart, tamamlanan Task ve Dispatch kayıtlarının kalıcılığını gösterdi. `terminalState: retained` eski native terminalin hâlâ çalıştığını ispatlamıyor. Olaylar ayrıca UI wake ile yeni provider çağrısının aynı olay olmadığını gösteren önceki yerel kontrat denetimini tamamlıyor. Canlı uzak worker rotası ve lease/retry devre kesicisinin gerçek süreç davranışı bu gözlemde açık. [Durum ve toparlanma röntgeni](RONTGEN-SONUC-2026-12-03.md)


## 5 Aralık 2026 işçi teslimi tekrarı

Aynı iki worktree görevinin baştaki talimatı, işçiye kendi terminalinden `worker_done` göndermesini açıkça şart koştu. Denetleyici dosyaları kabul ettikten sonra Orca kaydını hemen kapatmak yerine izlemeye devam etti. İki koşumda da gerçek Codex işçileri **2/2** doğru dosya üretti, ek takip girdisi olmadan görevler `completed` oldu ve bağımlı görev `ready` durumuna geçti. İlk koşumda pricing native bitiş olayı kapanıştan önce kayda yetişmedi. İkinci koşumda servis 12 saniye daha açık tutuldu. İki işçinin de aynı ilk native turunda `task_started`, `task_complete` ve tur başına üç kayıtlı model yanıtı görüldü. [İlk tekrar](kanit/tekrar-2026-12-05/first-natural-delivery.json) · [İki native kapanış ve Task durumları](kanit/tekrar-2026-12-05/native-delivery.json) · [Çalıştırıcı](kanit/tekrar-2026-12-05/orca_retest.py)

Windows kaynak testinde çökme kontrolü **1 geçti, 1 başarısız**. Başarısız vaka ilk yazımda bir Enter bekledi ve sıfır gördü. Yeniden başlatma sonrası replay denetimine ulaşmadı. Ardından geçici dizin temizliği `EPERM` verdi. [Hedefli test kaydı](kanit/tekrar-2026-12-05/orca-crash.json)

### Windows mailbox toparlanma kontrolü

Varsayılan Windows planlamasında ilk Enter 881 ms sonra, 500 ms kontrolünde ise tam 500 ms sonra geldi. SQLite dosyası ilk Enter sırasında kapatılıp yeni runtime için yeniden açıldı. İki kolda da eski mesaj erişilebilir kaldı ve Enter tekrar edilmedi. Repaint dahil **3/3** kaynak kontrolü geçti. Deney, kontrollü PTY ve veritabanı hata noktasını kapsıyor. Taşınabilir masaüstü sürecinin zorla sonlandırılması deney kapsamına girmedi. [Test ve hata noktası](RONTGEN-SONUC-2026-12-03.md#windows-mailbox-çökme-sınırının-yeniden-testi)
