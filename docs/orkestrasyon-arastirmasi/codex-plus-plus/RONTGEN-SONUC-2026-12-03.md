# Codex++ — Orkestrasyon incelemesi ve deney sonuçları

3 Aralık 2026 · Windows. Başlangıç revizyonu `f14c28d8804b503c6fa07f7661c07f765a04e5d7`. Araştırma sırasında varsayılan dal ve `v2.9.3` sürümü `4e3bbd207f9ab483e23d79f42876a99853daaac0` commit’indeydi. 2.9.3 Windows x64 ZIP, yayımlanan SHA-256 ile eşleşti. İş birliği modüllerinde ve yönetici tarafındaki iş birliği komut dosyasında iki revizyon arasında fark yoktu. İncelenen ağ geçidi kullanım dosyasında 108 ekleme, 25 silme vardı. Kullanım kanıtı yeni revizyona bağlı. [İnceleme planı](INCELEME-ARASTIRMA-RAPORLAMA-PLANI.md) · [Sabit kaynak ağacı](https://github.com/BigPizzaV3/CodexPlusPlus/tree/4e3bbd207f9ab483e23d79f42876a99853daaac0) · [Paket sürümü](https://github.com/BigPizzaV3/CodexPlusPlus/releases/tag/v2.9.3)

## Ürün ve çağrı zinciri

Codex++ masaüstü yönetimi, yerel ağ geçidi ve ayrı CLI işçisi iş birliği sunar. Bu inceleme iş birliği ürün yolunun gerçek Windows sürümündeki stdio MCP arabirimini, ayrı CLI süreçlerini, kuyruk sahipliğini ve kullanım kaydının sınırını takip eder. Yönetici uygulamasının yerel durumda sakladığı profil, MCP çağrısındaki ajan ve varsayılan seçimi etkiler. Görev kabulü SQLite’daki işlemden geçer. Açılan süreç hedef CLI’yı mevcut çalışma dizininde çalıştırır ve talimatı stdin ile verir. CLI çıktısındaki native oturum/sonuç olayları görev kaydını ilerletir. [MCP giriş noktası](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/agent_collaboration/mcp.rs#L299) · [Durum yazımı](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/agent_collaboration/mod.rs#L273)

```mermaid
flowchart TD
  K["Codex yapılandırması"] --> M["Codex++ stdio MCP"]
  M --> P["Ajan profili ve izinli çalışma dizini"]
  P --> S{"Profilde çalışan slot var mı?"}
  S -->|Var| X["Ayrı CLI süreci"]
  S -->|Dolu| Q["Profilin SQLite kuyruğu"]
  Q -->|Sırası gelince| X
  X --> A["Oturum kimliği ve sonuç olayları"]
  A --> D["Terminal görev durumu"]
  D --> G["get_task veya wait_task"]
```

CXP-01'de normal Codex CLI yapılandırması geçici bir profilde boşken MCP kaydı eklendi. Ardından Codex App Server `mcpServerStatus/list` üzerinden sunucuyu ve 11 aracı gerçekten keşfetti. Bağımsız stdio başlangıcı sürümü `2.9.3` olarak doğruladı. İş birliği kapalıyken de araç listesi okunabiliyordu, görev çalıştırma ise reddedildi. Var olmayan CLI yolu, kayıtlı ama erişilemez olarak bildirildi. Masaüstü yönetici UI’si bu kolda açılmadı. [İzole Codex kaydı](kanit/isolated-codex-registration.json) · [Codex App Server keşfi](kanit/codex-app-server-discovery.json) · [MCP ve süreç olayları](kanit/fixture-events.jsonl)

## İş dağılımı, profil ve paralellik

| İncelenen yol | Kaynak davranışı | Deney sonucu |
|---|---|---|
| Codex | `exec --json`, varsa açık model, devam için native oturum kimliği | Gerçek sürece `--model` geçilmediğinde varsayılan konfigürasyona bırakıldığı argümanlardan görüldü. Yerel CLI fikstürü bir oturum kimliği döndürdü. |
| Claude Code | `-p --output-format stream-json`, varsa `--model` ve `--resume` | Açık `fixture-explicit-model` argümanı ve ayrı fixture oturum kimliği bağlandı. |
| DeepSeek Harness | Headless profil ve JSON çıktı, model rotası gerekiyorsa geçici overlay | Kaynak okuması. Bu CLI için canlı sağlayıcı testi yok. |
| Antigravity | Stream JSON önkoşulu kontrol edilir, oturum kimliği varsa `--conversation` kullanılır | Kaynak okuması. Bu CLI için canlı sağlayıcı testi yok. |

Profil sınırı 1 olduğunda A/B/C sıralı çalıştı ve ilk iki fiziksel süreç **0 saniye** örtüştü. Aynı koşum sınır 2 ile tekrarlandığında A ve B **0,173 saniye** örtüştü, C slot bekledi. Böylece ürünün paralel süreç açtığı gözlendi. Süreler deterministik test komutuna ait. Model gecikmesi veya maliyet ölçümü yapılmadı. `wait_task` bekleyen görevi zaman aşımında hâlâ bekliyor olarak döndürdü. Ayrı profil ilk profil doluyken ilerledi. Bir çalışan ve sekiz sıradaki iş varken sonraki gönderim reddedildi ve kayıt sayısı artmadı. [Süre çizelgesi](kanit/process-timeline.json) · [Profil, limit ve işçi kodu](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/agent_collaboration/mod.rs#L467) · [CLI argümanları](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/agent_collaboration/executor.rs#L576)

Aynı dizindeki iki iş uyarıyla çalıştı. Kullanıcının seçtiği ayrı Git worktree’lerde uyarı yoktu ve işaret dosyaları doğru ağaçlara düştü. Paralellik ayarı kendi başına çalışma dizinini ayırmıyor. Kaynakta dizin çakışması teslimin başarısız sayılma koşulu olarak uygulanmıyor. [Aynı dizin uyarısı ve worktree olayları](kanit/fixture-events.jsonl)

## İptal, sahiplik ve teslim

| Olay | Gerçek Windows MCP + sentetik CLI gözlemi |
|---|---|
| Bekleyen iş iptali | Bekleyen iş `cancelled` oldu ve işaret/PID üretmedi. |
| Çalışan iş iptali | İş terminalinde `cancelled` gözlendi, PID kapandı, sonuç işareti yoktu ve sıradaki iş bitirebildi. |
| Bir dakikalık çalışma sınırı | Görev **59,9 saniyede** `interrupted` oldu ve CLI PID’si kapandı. Hata metni bir dakikalık çalışma sınırını, progress alanı genel bir başarısızlık mesajını gösterdi. |
| Kuyruk sahibinin kapanması | Aynı SQLite durumunda bir MCP işleminin stdin’i kapatıldı. Bu sahibin çalışan işi `interrupted`, bekleyen işi `failed` oldu. İkinci MCP işlemine ait bekleyen iş başladı ve tamamlandı. |

İki MCP işlemi aynı state’i paylaşsa da, birinin EOF temizliği diğerinin işini kaldırmadı. Kira zaman aşımı senaryosu ve gerçek sağlayıcı alt süreç ağacı ayrı kanıt ister. Paketlenen CLI’nun gerçek zaman aşımı durumu `interrupted`. İlk test sürümüm `failed` bekliyordu. Kaydedilen gerçek durumu kaynak davranışıyla doğrulayıp testi buna göre düzelttim ve baştan çalıştırdım. [Koşum olayları](kanit/fixture-events.jsonl) · [Sahiplik kodu](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/agent_collaboration/queue_owner.rs)

## Kullanım kapsamı

Doğrudan CLI fikstürü bir native oturum kimliği ve sentetik **11 girdi, 3 cache, 7 çıktı** değeri gönderdi. Görev kaydında oturum kimliği ve sonuç oluştu. Usage veya token alanı oluşmadı. Bu doğrudan MCP→CLI kolunda ağ geçidine çağrı yapılmadı. MCP iş kaydı ile ağ geçidinin istek kullanım kaydı ayrı gözlemlerdir. [CLI sonuç parser’ı](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/agent_collaboration/executor.rs#L1032) · [Ağ geçidi sayaç kaynak kodu](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/gateway/usage.rs#L481)

Ağ geçidinin güncel Rust kodu yerelde derlendi. Beş kullanım testi ve bir SSE ayrıştırıcı testi geçti. SSE fikstürü 10 önbellek dışı girdi, 90 önbellekli girdi ve 7 çıktıyı **100 ham girdi, 90 cache ve 7 çıktı** olarak okudu. İstek defteri testleri geçici store’da ajan ve sağlayıcı gruplarını, cache alanını, eksik tokenı ve fiyat hesabını kontrol etti. Canlı gateway trafiği bu fikstürlerin kapsamı dışında. Ayrıca ajan iş birliği çekirdeğinde **29 test geçti, 1 test atlandı**. [Derlenmiş test sonuçları](kanit/upstream-test-results.json) · [SSE sayım fikstürü](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/gateway/server.rs#L1922)

## Deney matrisi

| Deney | Kanıt düzeyi | Durum ve sınır |
|---|---|---|
| CXP-01 | `live` yerel MCP ve Codex config | Kayıt, araç keşfi, kapalı state ve eksik CLI gözlendi. Masaüstü otomatik yenileme `not_run`. |
| CXP-02 | `live` MCP ve süreç, `mock` CLI | Aynı profilde eşzamanlılık 1 ve 2 ve bekleme gözlendi. |
| CXP-03 | `live` MCP ve süreç, `mock` CLI | Sekiz bekleyen iş sınırı ve bağımsız profil doğrulandı. |
| CXP-04 | `live` Git ve MCP, `mock` CLI | Ortak dizinde uyarı, iki ayrı worktree’de konum ayrımı doğrulandı. |
| CXP-05 | `live` MCP ve süreç, `mock` CLI | Bekleyen/çalışan iptali ve bir dakikalık sınır gözlendi. |
| CXP-06 | `live` iki MCP işlemi, `mock` CLI | Kontrollü EOF ve diğer sahibin devamı doğrulandı. |
| CXP-07 | `mock` sağlayıcı | İki CLI sözleşmesi, model argümanı, görev/oturum ve çıktı hash’i bağlandı. Fiili sağlayıcı modeli ve effort `blocked`. |
| CXP-08 | `mock` sayaç, `live` MCP ve kaynak testleri | Doğrudan CLI iş kaydında usage alanı yok. Gateway SSE okuma ve toplamlaştırma eşdeğer test fişleriyle doğrulandı. Gerçek ortak sağlayıcı oturumu mutabakatı `blocked`. |

**Kapanış durumu.** Sekiz senaryonun raporu ve kanıtı gözden geçirildi. İş kuyruğu, paralel CLI süreçleri ve kapanışlar gerçek ürün ikilisinde sentetik işlerle gözlendi. Masaüstünün etkin kullanıcı profiline kayıt, gerçek model hesabında çalışma ve canlı ağ geçidi trafiği açık kaldı. Plan revizyonundan yeni kararlı sürüme geçişin kapsamı ve doğrulama komutları manifestte kaydedildi. [Ortam manifesti](kanit/manifest.json) · [Fikstür çalıştırıcısı](kanit/fixture.py) · [Sentetik CLI](kanit/synthetic-cli.cs)

## AGWF için ikinci denetim

- **CXP-03 ve CXP-07 · Kuyruk tekrarı ile devam ayrı.** MCP `delegate_task` girdisinde idempotency anahtarı yok. Her yeni enqueue yeni UUID üretir. Aynı kabul edilmiş görev için SQLite yürütme hakkının tek kişiye verilmesi, istemcinin aynı mesajı iki kere göndermesini tek görev yapmaz. `continueTaskId` tamamlanmış ve native session kimliği olan kayda bağlanır, aynı ajan ve cwd’yi zorunlu kılar. O session’da başka iş zaten bekliyor veya çalışıyorsa devam reddedilir. AGWF için değişmez `dispatch intent` ve native follow-up kimliği ayrı tutulmalı. [MCP girdi şeması](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/agent_collaboration/mcp.rs#L250) · [Kuyruk ve devam](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/agent_collaboration/mod.rs#L521)
- **CXP-05 · Başarı kontratı.** `completed` için exit 0, native terminal başarı işareti, boş olmayan cevap ve session ID birlikte aranıyor. Bağımsız test veya dosya kabulü çalıştırılmıyor ve ürün hata mesajı daha önceki workspace etkilerinin kalabileceğini bildiriyor. `wait_task` her 200 ms’de bir yerel store’a bakar. Bu içerideki sorgulamalar ayrı model çağrısı sayılmaz. [Alt süreç sonlandırma](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/agent_collaboration/executor.rs#L850) · [Bekleme döngüsü](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/agent_collaboration/mcp.rs#L347)
- **CXP-08 · Üç ayrı veri yüzeyi var.** Önceki deney iş birliği görev kaydı ve gateway defterini ayırdı. Üründe bunlara ek olarak erişilebilen yerel Codex UUID’si için rollout dosyasından byte bütçeli oturum özeti çıkaran `session_summary` bulunuyor. Uzak session ve bulunamayan rollout için `unavailable` dönüyor. Bu özetin ayrı bir kaynak olması gateway isteklerini child task’a otomatik bağlamıyor. AGWF karşılaştırmasında task kimliği, native session ve ayrı model yanıtı için açık join kanıtı gerekli. [Yerel rollout özeti](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-data/src/whale_usage.rs#L29)

## İki turlu şüpheci denetim

### Tur 1 — Kaynak ve çağrı zinciri

Paketle eşleşen `4e3bbd2` revizyonunda aynı veritabanındaki queued ve running işler farklı sona eriyor. Kuyruk kiralaması 60 saniye. İş henüz CLI başlatmadıysa ve sahibi OS kilitli marker ile canlı görünüyorsa süre aşsa da sıra korunuyor. Sahip yokken sıra failed veya cancelled oluyor. Çalışan işin 30 saniyelik yenilemesi kaybolunca sonuç interrupted veya cancelled oluyor. Çalışan yolunda aynı marker canlılık istisnası yok. Sonuç belirsiz olarak kaydediliyor ve otomatik yeniden deneme yapılmıyor. Store erişimi eski kayıtları değerlendiriyor. Bunu fiziksel sürecin durmuş olduğunun kanıtı saymak ikinci yürütücü riskini gizler. [Durum mağazası](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/agent_collaboration/mod.rs#L273-L315) · [Süre sonu dalları](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/agent_collaboration/mod.rs#L990-L1043)

### Tur 2 — Kanıtın sınandığı karşı örnek

CXP-06 fikstüründeki ilk MCP, stdin kapanışıyla normal çıkış kodu 0 döndü. Aynı store kullanan ikinci MCP kendi işini bitirdi. Ham zaman çizelgesinde limit 1 için 0, limit 2 için 0,173 saniye örtüşme var. Geçmiş paket testinde yabancı sahibin yalnız marker kilitliyken canlı sayılması geçti. Bu kanıtlar, lease bitmişken canlı fakat yanıt vermeyen çalışan CLI'nın durumunu ölçmüyor. İki farklı kayıp senaryosu ayrı tutulmalı. Kuyrukta hiç açılmamış iş tekrar gönderilebilir. Başlatılmış iş için native oturum ve çalışma dizini kontrolü gerekiyor. [EOF deney kodu](kanit/fixture.py) · [Süre izi](kanit/process-timeline.json) · [Kilit testi](kanit/upstream-test-results.json)


## 5 Aralık 2026 yeniden doğrulama

İki gerçek tek slot koşumunda da 2/2 ürün teslimi doğrulandı. Bu makinedeki native bitiş sonrası onlarca saniyelik bekleme, bağımsız CLI'da test için eklentiler kapatılınca iki işte de yaklaşık bir saniyeye indi. [Teslim ve Windows süreç izi](CANLI-INCELEME-2026-12-03.md#5-aralık-2026-teslim-gecikmesi-tekrarı)

Windows süreç kontrolünde çıktı borusunu devralan alt süreç ayrıca sınandı. İki kolda da ürün doğru sonucu verdi. Borular devralınmadığında teslim 0,074 saniyede, devralındığında alt süreç sona erdikten sonra 4,347 saniyede geldi. Bu mekanizma ürün üzerinde tekrarlandı. Canlı eklenti zincirindeki belirli boru sahibi açık. [Kapanış ve boru devri deneyi](CANLI-INCELEME-2026-12-03.md#windows-alt-sürecinde-çıktı-borusu-kontrolü)

Model turu başlatılmayan Codex kontrolünde, eklentiler açıkken Git Trace2 `feder-cr` ve `rea` marketplace’lerinin başlangıçta ağ komutu çalıştırdığını kaydetti. Eklentiler kapalıyken bu iki marketplace çağrısı görülmedi. [Başlangıç Git izi](CANLI-INCELEME-2026-12-03.md#codex-başlangıcındaki-git-marketplace-istekleri)
