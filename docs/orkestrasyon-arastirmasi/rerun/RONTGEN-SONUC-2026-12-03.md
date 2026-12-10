# Rerun — Kaynak ve çalışma röntgeni

3 Aralık 2026 · [Deney planı](INCELEME-ARASTIRMA-RAPORLAMA-PLANI.md) · [İlk kaynak röntgeni](RONTGEN-2026-12-02.md) · [Kanıt manifesti](kanit/manifest.json)

Rerun kalıcı coworker’lar çalıştıran bir ajan ürünü. Bir coworker, kendi işini geçici alt görevlere bölebiliyor, başka bir coworker’a mesajla iş verebiliyor, insan isteği olmadan bir rutin veya webhook ile çalışabiliyor. `delegate_tasks`, `call_agent` ve rutinler ayrı oturum ve yaşam döngüsü kurallarına sahip. [Kaynak](https://github.com/rerun-build/rerun/tree/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine)

## Sürüm ve yürütme ortamı

Planın `8a0b679396ef200f01410ed60c247236ec28545c` revizyonu Windows x64, Node `24.21.0`, pnpm `8.15.4` ve kilitli bağımlılıklarla çalıştırıldı. GitHub’da kararlı `v0.29.0` etiketi `18a9b9cc78662267396aff0650a7a5ea32ab16c4`, varsayılan `dev` ucu `c57eafcbbd6377d943b4f207e5a4e27a94200038` olarak doğrulandı. Ana delegasyon, `call_agent`, webhook rotası ve kullanım sorgusu incelenen üç uçta aynıydı. İş döngüsü ve scheduler farklıydı. Örneğin güncel `dev` kaynakta, bütçe veya abonelik yüzünden bir rutin çalışmazsa aynı occurrence için yalnızca bir skip bildirimi üreten ek mekanizma var. Yerel yürütme Hono engine route’larını ve LibSQL depolarını gerçek kodla çalıştırdı. Model olarak 127.0.0.1 üzerinde scriptli OpenAI uyumlu uç kullanıldı. [Kararlı tag](https://github.com/rerun-build/rerun/releases/tag/v0.29.0) · [Sürüm farkı](https://github.com/rerun-build/rerun/compare/8a0b679396ef200f01410ed60c247236ec28545c...c57eafcbbd6377d943b4f207e5a4e27a94200038) · [CI](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/.github/workflows/ci.yml)

## Kimlik, bağlam ve çalışma alanı

```mermaid
flowchart TD
    A[Coworker model turu] --> B[delegate_tasks]
    B --> C[En çok dört geçici çalışma]
    C --> D[Yeni child oturumu ve ödünç alınan parent workspace]
    D --> E[Sıralı sonuç ve child teardown]
    A --> F[call_agent]
    F --> G[Kalıcı coworker yeni kendi oturumunda başlar]
    G --> H[Dispatch veya beklenen yanıt]
    I[Scheduler veya webhook] --> J[Kalıcı coworker adına yeni run ve thread]
    J --> K[Sonuç, hata veya onay bekleme]
```

| Çalıştırma | Model ve bağlam | Dosya ve oturum | Sonuç yolu |
|---|---|---|---|
| `delegate_tasks` | Çalışan parent turunun model, bağlantı ve effort’u sabitlenir. Child’a hedef/bağlam, parent’ın `SOUL` metni ve anahtar kapsamı gider. Parent’ın mevcut konuşma geçmişi gitmez. Çocukta `delegate_tasks`, `call_agent`, onay ve kullanıcı kartları kapalı. | Yeni geçici ajan ve oturum, parent workspace’i ödünç alır. Aynı anda açılan çocuklar aynı klasörü görebilir. Aynı dosyaya eşzamanlı yazmamaları için araç açıklaması çağıran modeli yönlendirir. | Çağrı bekler ve girdideki sırayla sonuç döner. Windows deneyinde ajan indeks kaydı silindi, yazdığı dosya parent workspace’te kaldı. |
| `call_agent` | Kayıtlı hedef, kendi ajan ayarları ve kendi amaç/araç/bellek bağlamıyla çalışır. Çağıranın izin verilen coworker listesi geçerlidir. | Hedefin yeni oturumu, `originAgentId` ve `originSessionId` taşır. Kendi çalışma alanıyla başlar. | `wait=false` dispatch mesajı verir. `wait=true` sonuç hazır olana kadar çağıranın tool çağrısını bekletir. |
| Rutin / webhook | Coworker ayarları, varsa rutin override ve tetikleme girdisi kullanılır. | Her başlangıca yeni run ve thread. `schedule` ve `trigger` ayrı kaynak türleri. | Sonuç ya da HITL beklemesi hedef thread’e kaydedilir. |

[Geçici ajan kodu](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/delegate.ts) · [Kalıcı coworker çağrısı](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/call-agent.ts) · [Engine kaydı](kanit/engine-observations.json)

## Paralellik, iptal ve Windows temizliği

- Beşli gerçek engine deneyinde dört çocuk isteği örtüştü. Beşinci, önceki işlerden biri serbest kalınca başladı. Daha hızlı biten işlerden bağımsız olarak toplu araç yanıtı A/B/C/D/E sırasını korudu. Tek işte gerçek `fs_read` ve `fs_write` çağrıları parent workspace işaretini okuyup ikinci dosyayı yazdı. Aynı çalışma alanında ayrı Git worktree zorunluluğu yok. [Engine kaydı](kanit/engine-observations.json) · [Havuz kodu](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/delegate.ts)
- İptal deneyi, bir çocuğun `done` olayı çıktığında `POST …/cancel` gönderdi. Parent durum kaydı `cancelled`. Biten çocuğun işareti kalıcı konuşma geçmişinde okunabildi. Bekleyen çocuğun gecikmeli sonucu geçmişe yazılmadı. `wait=true` coworker çağrısı parent sinyalini takip ediyor. `wait=false` bağımsız işini sürdürür ve parent o çocuk sonucunu kendi çağrısı içinde tüketmez. `call_agent` zincirinde üst sınır beş coworker. Doğrudan önceki çağırana bir kez cevap istisnası var. [Alt iş izleme](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/sub-run-watch.ts) · [Kısmi sonuçlar](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/runtime/partial-results.ts) · [Zincir testi](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/call-agent.chain.test.ts) · [Engine kaydı](kanit/engine-observations.json)
- Windows’ta geçici child’ın dosya sistemi temizliği iki upstream testte kaldı ve aynı iki hata ayrı tekrar koşumunda görüldü. Engine’de hata yutan `rm` çağrısını gözlemleyen son kontrol, geçici ajanların `data/system.db` ve `data/system.db-wal` dosyalarını silerken dokuz `EBUSY` kaydetti. Bir önceki koşumda `system.db-shm` de kilitli kaldı. Ajan listeden kalktığı halde geçici dizin kaldı. Testteki çalışma alanı yazımı korundu. [Temizlik yolu](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/delegate.ts) · [İki koşumun testi](kanit/targeted-tests.json) · [Dosya hatası](kanit/engine-observations.json)

## Rutin, onay ve kullanım

- Tek seferlik ve cron yapılandırmaları için yerel engine başlatma endpoint’i gerçekten run ve thread üretti. Webhook’ta aynı geçerli fixture yükü iki defa gönderildiğinde iki farklı run oluştu. Gözlenen endpoint çağrısı idempotent değildi. Zamanlayıcıda sahte saat ve çalışır durum kontratları, bir coworker’ın ekran kullanan başka işi varken rutini beklettiğini ve ekran paylaşımı söz konusu olmadığında iki işin yan yana başlayabildiğini doğruladı. Gerçek zamanlı cron periyodunu sonuna kadar bekleme deneyi yapılmadı. [Scheduler](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/runtime/scheduler.ts) · [Rutin kaydı](kanit/engine-observations.json) · [Scheduler testleri](kanit/targeted-tests.json)
- İnsan onayı aynı thread’de yeni mesajla devam eden bir akış. Yerel deneyde araç `delivered` döndü ve ilk run `done`, session `open` olarak kaldı. Ayrı istemci onay mesajı yollayana kadar işaret dosyası yoktu. Onay yeni run başlattı, thread kimliği korundu ve işaret dosyası yazıldı. Hub’ın ekranda gösterdiği **Needs you** rozeti ölçüm dışında. Geçici çocukta onay aracı yok, onay gerektiren işi kullanıcıyla konuşabilen üst coworker almalı. [Onay akışı](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/docs/agents/human-in-the-loop.mdx) · [Onay kaydı](kanit/engine-observations.json)
- Sahte model her üretilen yanıta 10 input ve 5 output yazdı. Beşli deneyde parent’ın kalıcı kullanım satırı **20 input / 10 output**. Beş child model isteğinin programlanmış toplamı **50 input / 25 output**. Bu çocuklar `/usage/runs` kalıcı coworker listesine ayrı satır olarak gelmedi ve parent’ın satırına da eklenmedi. Kalıcı coworker’a çağrı ile rutin ve webhook koşuları, kimlikleri ve `starterKind` alanlarıyla ayrı görünüyordu. Bu yüzden kullanım panosunda görülen parent satırı ile child model isteklerinin toplamını eşit saymak yanlış sonuç verir. Cache, ücret veya abonelik tüketimi bu fixture’dan hesaplanamaz. [Kullanım sorgusu](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/db/repos/usage-runs.ts) · [Ölçüm](kanit/engine-observations.json)

## Deney matrisi

| Deney | Sonuç ve sınır |
|---|---|
| RRN-01 | `live` yerel engine, `mock` model. Tek çocuk ve beşli batch. Dört örtüşen istek, beşinci sonraki uygun işçiyle, sonuçlar giriş sırasıyla. |
| RRN-02 | `live` iki `call_agent` yürütmesi. Ayrı hedef oturumları. Dispatch kolunda parent sonraki isteğini child bitmeden gönderdi. Beklemeli kolda child yanıtını aldıktan sonra devam etti. |
| RRN-03 | `live` gerçek dosya aracı, parent workspace. Ajan index kaydı temizlendi, dosya kaldı. Windows `EBUSY` geçici dizin temizliğini engelledi. |
| RRN-04 | `mock` başlatma arızası, model/effort kalıtımı, workspace ödüncünün kapanması. `live` çocuk wire şemasında tekrar delegasyon ve başka coworker çağrısı yok. |
| RRN-05 | `live` engine iptali, biten çocuğun kalıcı kısmi çıktısı, bekleyen sonucun yokluğu. Child bekleme ve çağrı içi durdurma yolları hedefli testlerde kapsandı. |
| RRN-06 | `live` cron ve tek seferlik konfigürasyonun manuel çalıştırılması, webhook ve tekrar webhook. Busy ve due senaryoları `mock` saatle. |
| RRN-07 | `live` yerel engine’de rutinden gelen onay ve aynı thread’de ayrı istemciyle devam. Ürün arayüzü ve harici bildirim `not_run`. |
| RRN-08 | `live` engine run kayıtları ve `mock` sağlayıcı sayıları. Rutin ve kalıcı coworker satırları ayrı, geçici çocukların kalıcı toplamı açıkta. Gerçek tüketim `blocked`. |

## Kapanış

On dört hedefli test dosyasında **256 geçti, 2 hata**. İki hata geçici dizinin Windows’ta silinmesiyle ilgili. İlgili dosyanın tekrarında **22 geçti, aynı 2 hata**. Yerel engine; paralel transient iş, bağımsız kalıcı çağrı, kısmi sonuç ve rutin tetikleme için kullanılabilir kanıt verdi. Tam Hub/UI kurulumu ve gerçek model hesabı kapsam dışı kaldı. Sıradaki aday Herdr. [Test özeti](kanit/targeted-tests.json) · [Engine kanıtı](kanit/engine-observations.json)

## AGWF için ikinci denetim

- **RRN-08 · Parent kullanım satırındaki boşluk yalnız geçici child’larla sınırlı değil.** Başarıyla sonuçlanan tur kendi `settlement.usage` kaydını yazıyor. İptal yolu kısmi sonucu konuşmaya ekliyor ve run’ı iptal durumuna geçiriyor. Fixture’da iptal edilen satırın yerel `inputTokens` ve `outputTokens` alanları `null`, workspace kullanım API’sinde `0`. İptalden önce parent ve çocuk model istekleri gözlendi. Bu sıfırı ölçülmüş sıfır diye sunmak yanlış. Ayrıca önceki `20/10` parent ve `50/25` child toplamları beşli görev çağrısına ait. Trace, başlık veya curator gibi bütün yardımcı istekleri kapsayan fatura defteri oluşturmadı. [Run settlement](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/runtime/loop.ts#L409) · [Kullanım API’sinde null dönüşümü](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/db/repos/usage-runs.ts#L67) · [İptal ve kullanım kaydı](kanit/engine-observations.json)
- **RRN-01 ve RRN-05 · Dört tavanı çağrıya ait.** `delegate_tasks` kendi çağrısı içinde dört işçi çalıştırıyor. Kaynaktaki `MAX_CONCURRENCY` bütün süreç için ortak semafor değil. Parent iptalinde yalnız başarılı bitmiş çocukların sonucu `partialResults` koleksiyonuna geçmiş olabilir. Bekleyen veya duran çocukların workspace’te daha önce bıraktığı etki bundan ayrı. AGWF için kısmi sonuç günlüğü, çalışan sahipliği ve dosya/test kabulü ayrı kalmalı. [İşçi havuzu ve kısmi çıktı](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/delegate.ts#L94) · [Durdurma izleği](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/sub-run-watch.ts#L159)

## İki turlu şüpheci denetim

### Tur 1 — Kaynak ve çağrı zinciri

Geçici sub-coworker yeni oturum ve seçilmiş görev metni alıyor, fakat workspace'i parent ile ortak. Paralel çocukların aynı dosyaya yazmaması araç açıklamasında talimat. Scheduler bu dosya çakışmasını önceden test etmiyor. Child fiili parent model ve effort'unu bu turdan alıyor, alt delegasyon ve kullanıcıyla etkileşim araçları daraltılıyor. Sonuçlar giriş sırasıyla tek metinde birleştiriliyor. `preview` kesilse bile terminal `text` bütçelenmiyor. Ayrıca provider akışının sonunda `error` ile birlikte metin varsa son dal metni `stopReason` olmadan döndürebiliyor. Dolayısıyla bu dar akış koşulunda kısmi metnin `done` olarak ele alınması mümkün. [Dispatch ve ortak workspace](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/delegate.ts#L54-L113) · [Birleşen çıktı](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/delegate.ts#L131-L146) · [Akış sonucu](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/sub-run-watch.ts#L215-L238)

### Tur 2 — Yeniden koşum ve eksik kontrol

`src/tools/builtin/delegate.test.ts` yeniden koşumunda 22 geçti, 2 başarısız. İki kırmızı assertion child dizininin kaldırılmasını bekliyordu. Aynı workspace'i kullanma, görev metni, fiili effort, havuz sınırı ve hata/veri teslimi fixture kontrolleri geçti. Önceki gerçek engine kaydında dosya parent workspace'inde kaldı ve child indeksten çıktı, fakat fazladan fiziksel child dizini kaldı. Stream testindeki hata örneği metinsiz hatayı kapsıyor. Metin ve hata birlikte geldiğinde tüm ürün davranışı bu test grubunda doğrulanmadı. Ayrı tamamlanma sinyali ve dosyaya bağlı kabul, kısa child bağlamının yanında en önemli güvence. [Test senaryoları](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/delegate.test.ts#L106-L150) · [Metinsiz hata](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/delegate.test.ts#L223-L235) · [Engine kaydı](kanit/engine-observations.json)


## 5 Aralık 2026 yeniden doğrulama

İki Windows child dizini temizliği hatası Node 26'da da tekrarlandı. Gerçek motorun çakışma ve kısmi akış hatası sonuçları kontrollü sağlayıcıyla tekrar doğrulandı. Native Codex bağlantısı izole üründe bağlı değildi. [Hata ve sağlayıcı tekrarı](CANLI-INCELEME-2026-12-03.md#5-aralık-2026-motor-ve-windows-temizliği-tekrarı)

### Windows SQLite bağlantısının kapanışı

Rerun dışındaki Windows deneyinde `@libsql/client` 0.17.3 ile `close()` sonrasında dosya kilidi tekrar oluştu. Varsayılan kol, WAL checkpoint kolu ve hiç sorgu çalıştırmayan kol dörder denemede hemen ve 250 ms sonra `EBUSY` verdi. Çöp toplama tetiklenen dört deneme ile Node `node:sqlite` kullanan dört deneme ilk silmede başarılı oldu. Kilitli kalan 12 dizinin tamamı test süreci çıktıktan sonra silindi. Bağımlılık, Rerun delegasyonu olmadan aynı davranışı gösterdi. [Bağımsız kontrol ve ham ölçümler](kanit/tekrar-2026-12-05/libsql-close-control.json) · [Çalıştırıcı](kanit/tekrar-2026-12-05/libsql-close-control.mjs)

İki kırmızı upstream delegasyon testi, geçici bir dosya sistemi gözlemcisiyle yeniden sınandı. Ürün temizlik yolunda üç geçici alt ajan dizininin ilk silmesi `EBUSY` verdi. Çöp toplama deneyinde üçü de ikinci denemede silindi ve iki test geçti. Bu tekrar için Vitest işçi sürecine `--expose-gc` verildi. Ürünün varsayılan temizlik yolunda hata gözlemi geçerli. Ürün kodu değişmedi. [Hedefli test](kanit/tekrar-2026-12-05/delegate-windows-gc-fork-retest.json) · [İlk hata ve sonraki silme](kanit/tekrar-2026-12-05/delegate-windows-gc-fork-retest.log)

### Rerun ve Codex reasoning effort sınırı

Ürünün API sözleşmesi `low`, `medium` ve `high` kabul ediyor. Açık `xhigh` yerel `/agents` isteğinde reddedildi. Rerun değeri boşken bağlantı kapsamındaki Codex varsayılanı adaptör üzerinden `xhigh` isteği oluşturdu. Windows geçici ajanına `SystemRoot` verildiğinde tam motorun yerel koşumu, ana ve iki alt tura ait dört `xhigh` sağlayıcı isteğini ve iki ürün teslimini doğruladı. Gerçek OpenAI bağlantısı için cihaz onayı gerekiyor. [API deneyleri](CANLI-INCELEME-2026-12-03.md#rerun-api-ve-codex-effort-seçimi) · [Windows tam motor kabulü](CANLI-INCELEME-2026-12-03.md#windows-süreç-ortamı-ve-tam-motor-kabulü)
