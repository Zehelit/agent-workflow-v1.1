# Hermes Agent — Kaynak ve çalışma röntgeni

3 Aralık 2026 · [Deney planı](INCELEME-ARASTIRMA-RAPORLAMA-PLANI.md) · [İlk kaynak röntgeni](RONTGEN-2026-12-02.md) · [Kanıt manifesti](kanit/manifest.json)

Hermes Agent bir ajan uygulaması ve birden fazla istemcinin kullanabildiği çalışma ortamı. `delegate_task`, aynı çekirdek içinde bağımsız model konuşmaları oluşturuyor, isteğe bağlı Git worktree ayırıyor ve tamamlanmaları arka planda veya çağrı içinde geri veriyor. İşler ana modelin verdiği hedeflere göre dağıtılıyor. Görev grubu, hangi sonuçların birlikte teslim edileceğini belirliyor. Bir iş diğerinin çıktısına ihtiyaç duyuyorsa çağıran ajan ikinci işi ilk sonuç geldikten sonra açıyor. [Delegasyon kılavuzu](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/website/docs/user-guide/features/delegation.md) · [Batch yürütücüsü](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/batch.py)

## Sürüm ve ortam

Deneyler planın `d29f66638e99036b51c6f0fd566b9e443ce0201f` revizyonunda, Windows x64 ve Python `3.14.8` ile yapıldı. `v0.23.6` etiketi `a6d60eda2aa6d0bf59189a79647ca8e35600a141`. Etiket ile deney revizyonu arasında delegasyon ve gateway dosyalarında Git farkı bulunmadı. Güncel `main` kontrolde `1b3d9a729a3cc4eff6efa50ce3f882edb69d2a85` idi. Delegasyon ayar okuyucusu ve gateway giriş/oturum yaşam döngüsü dahil 21 dosya ayrışıyordu. Örneğin güncel `config.py`, `delegation` ayarlarını doğrudan `load_config_readonly()` ile okuyor. Ölçümler sabit plan revizyonuna ait. Bağımlılıklar `uv.lock` ile geçici sanal ortamda `dev` ve `test` gruplarından kuruldu. Profil, çalışma dizinleri ve kayıtlar geçiciydi. CLI dört deneyde yerel 127.0.0.1 sahte sağlayıcıya bağlandı. [Kararlı sürüm](https://github.com/NousResearch/hermes-agent/releases/tag/v0.23.6) · [Kaynak farkı](https://github.com/NousResearch/hermes-agent/compare/d29f66638e99036b51c6f0fd566b9e443ce0201f...1b3d9a729a3cc4eff6efa50ce3f882edb69d2a85) · [Geliştirme ve OS testleri](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/.github/workflows/tests-os.yml)

## Akış ve iş dağılımı

```mermaid
flowchart TD
    A[Model delegate_task çağırır] --> B[Normalize et ve sınırları uygula]
    B --> C[Görev başına sağlayıcı rotasını çöz]
    C --> D[Çocuk konuşması ve terminali hazırla]
    D --> E{Oturum sonradan sonuç alabilir mi?}
    E -->|Hayır veya inline| F[Mevcut çağrıda bekle]
    E -->|Evet ve arka plan uygun| G[Handle ve teslim birimleri]
    F --> H[Çocukları sıradan bağımsız çalıştır, sonucu giriş sırasına koy]
    G --> I[Çocuklar yürür, sonuçlar birim satırlarına yazılır]
    I --> J[Kalıcı olay, kuyruğa teklif, sahiplik ve teslim makbuzu]
    J --> K[Oturum geçmişi veya hostun yeni turu]
```

- Varsayılan derinlik `1`, en fazla eşzamanlı çocuk `10`. Daha derin ağaç izinliyse çocuk rolü kalan derinlikten türetiliyor. Tek seferlik oturumlar için bunun üzerinde ayrı bir toplam başlatma bütçesi var, varsayılan `2`. Kontrollü CLI deneyinde üç işi sırf çocuk havuzu yönünden test etmek için bu toplam bütçe kapatıldı. `max_concurrent_children=2` ve üç elemanlı çağrı beyanı, üç çocuktan hiçbirini başlatmadan reddedildi. Ayrı arka plan çağrılarında dolu async havuzun inline’a düşme davranışı başka bir yol. Hedefli testler o yolu ve iptal etkisini doğruladı. [Ayarlar](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/config.py) · [Başlatma](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/spawn.py) · [Wire kayıtları](kanit/loopback-results.json)
- Çocuk, kendisine verilen hedef ve açık bağlamla yeni bir konuşma alıyor. YAML profilinin etkin model/sağlayıcı rotası, araç kapsamı ve çalışma ortamı başlangıçta çözülüyor. Yetkiler ana ajanın araç setinden türetiliyor, derinlik tavanındaki çocuğun `delegate_task` aracı kaldırılıyor. Ana mesajdaki kontrol metni hiçbir gerçek çocuk API isteğine geçmedi. `fixture-parent` modeli varsayılan çocuk isteğinde görüldü. Explicit rota kurgusunda aynı iş `fixture-routed-child` modeline gitti. Geçersiz tier ve effort yönlendirmelerinin reddi hedefli testlerde gözlendi. [Çocuk oluşturma](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/spawn.py) · [Rota kodu](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/routes.py) · [Deneyler](kanit/loopback-results.json) · [Rota testleri](kanit/targeted-results.json)
- Çocuk başına `max_iterations` varsayılan `250`. Hassas süre ayrımı, `child_timeout_seconds` etkinleştirildiğinde bunun ilerlemesiz süreyi ölçmesi. Yapılandırılmasa bile heartbeat tıkanmayı izliyor. `max_iterations` ile kesilen çocuk işaretleniyor. İptal edilen çocuğun kısmi asistan çıktısı kullanılabilir olduğunda teslim kaydına geçiyor. Timeout cleanup testi hâlâ kapanmakta olan worker’ın erken serbest bırakılmadığını doğruladı. [Çocuk yaşam döngüsü](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/child_run.py) · [Testler](kanit/targeted-results.json)

## Host ve teslim biçimi

| Host veya bağlam | Çalıştırma ve sonuç | Kanıt |
|---|---|---|
| `hermes -z`, finite chat | Kısa ömürlü istemci gateway üzerinden konuşabilir. Çocuklar tool çağrısı içinde beklenir. Demo iki ayrı parent isteği arasında çocuk sonucu taşıdı. | `live` Hermes ve `mock` yerel sağlayıcı. [İstek kaydı](kanit/loopback-results.json) |
| Uzun ömürlü CLI/TUI ya da doğrudan devam edebilir üst oturum | `dispatched` handle erken çıkar. Sonuç üst oturum kimliğiyle kuyruğa yazılır. Testte, çocuk fiziksel kapıdan geçmeden handle döndü ve kuyruk boştu. | `mock` çocuk ve gerçek teslim kodu. [Testler](kanit/targeted-results.json) |
| İleti alan Gateway | Yapılandırmaya göre inline veya arka plan. `auto`, ara mesajların kapalı olduğu mesajlaşma sohbetlerinde inline yolu seçebiliyor. Başarılı admission, bir model cevabının üretildiği anlamına gelmiyor. | `source` ve Gateway kontratı. [Gateway seçimi](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/config.py) |
| API, geçici istemci geçmişi veya adreslenebilir oturum | Açık geçmiş tüketicisi olmayan çağrıda detached sonuç rotası yok. Bildirimi kabul eden oturumda kalıcı geçmiş satırı oluşabiliyor, sonraki model turunu istemci başlatıyor. Yerel HTTP kontratında istenmeden açılan model turu `0`. | `mock` runtime ve gerçek HTTP/SQLite kontratı. [API testi](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/tests/gateway/test_api_delegation_delivery_contract.py) · [Sonuç](kanit/targeted-results.json) |
| Orkestratör rolündeki çocuk, cron ve Kanban | Çocuk orkestratör kendi alt işlerini inline birleştiriyor. Sonradan teslim alacak bir oturumun olmadığı finite yollar da inline çalışıyor. | `source` ve derinlik/finite kontrat testleri. [Kılavuz](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/website/docs/user-guide/features/delegation.md) |

Gözlenen paralel koşumda A, B ve C sağlayıcı istekleri aynı anda açıktı. İlk üçü `21,01`, `21,05` ve `21,06` saniyelerde başladı ve yaklaşık **0,49 saniye** boyunca üçü birden bekledi. Sonuç B, A ve C’nin istek açılış sırasına göre değil, giriş listesindeki A/B/C sırasıyla döndü. Arka plan koşumları aynı işleri A, C, B bitiş sırasına zorladı. [Wire zamanları](kanit/loopback-results.json) · [Teslim zamanları](kanit/background-results.json)

| Aynı üç arka plan işi | Tamamlanma olayları | Olay başına işler | Yeni model isteği ölçümü |
|---|---:|---|---|
| Varsayılan toplu | 1 | A, B, C | Çocuklar sentetik, model isteği yok. |
| Üç bağımsız grup | 3 | A → C → B | Çocuklar sentetik, model isteği yok. |
| İki grup | 2 | C → A ve B | Çocuklar sentetik, model isteği yok. |

## Tekrar teslim, süreç sahipliği ve iptal

Arka plan birimi yerel `state.db` içinde tamamlanma satırı üretiyor. Yeniden açılınca pending kayıt yeniden teklif edilebiliyor. Gerçek süreç testinde üretici çıktıktan sonra yeni interpreter aynı kimliği ve sonucu aldı. Teslim claim’i ve makbuzu işlendiğinde üçüncü kontrol artık yeni olay görmedi. Çalışan Gateway’i tekrar açıp gerçek bir kullanıcı model turu üretmek bu gözlemin dışında. API kontratı aynı kalıcı teslimin iki tüketiciyle yarışmasında, kompaksiyon soyunda ve parent lease meşgulken çift yazımı test etti. [Kalıcı teslim kodu](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/background.py) · [Testler](kanit/targeted-results.json)

| Durum | Sahiplik ve sonuç | Kanıt |
|---|---|---|
| Çocuk terminalde arka plan işlem başlatır | İşlem çocuk task ID’sini taşır. Açık ve doğrulanmış handoff, ID’yi parent’a geçirir ve tamamlanma bildirimi parent drain’ine ulaşır. | `live` yerel terminal işlemi ve registry testi. |
| Çocuk biter veya durdurulur | Kalan süreçler çocuk sahipliğine göre ele alınır. Sibling/parent süreçleri ayrı. `persist_on_release` ve handoff istisnaları var. Dolu havuz sonrası inline çocuk parent iptalini alıyor. | `source` ve hedefli teardown testleri. |
| Çocuk onay ister | Destekleyen mesajlaşma rotasında parent sohbetine bağlanır. Finite `-z` test kontratında onay istemi açılmadı. Canlı mesajlaşma kartı ve gerçek kullanıcı onayı `blocked`. | `source` ve `mock` prompt testleri, gerçek onay verilmedi. |
| Worktree’de çocuk veya devam eden çocuk | Ayağa kaldırılan terminal iki ayrı worktree yolu verdi. Upstream sonuçları `/c/...` Git Bash biçimini Windows `realpath` ile karşılaştığı için iki test kırmızıydı. Sadece gözlem komutu `pwd -W` yapıldığında aynı iki vaka geçti. | `live` yerel Git/terminal, `mock` model. [Windows kontrolü](kanit/windows-cwd-control.json) |

[Terminal ve onay sözleşmesi](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/website/docs/user-guide/features/delegation.md) · [Test kayıtları](kanit/targeted-results.json)

## Tüketim

İzole gerçek CLI çalıştırmasının birleştirilmiş üç çocuk koşumunda parent `--usage-file` **227 input ve 19 output**, `delegate_task.results` içindeki üç çocuk toplamı **309 input ve 21 output** taşıdı. Birleşik sentetik muhasebe **536 input ve 40 output**. Sibling’lerin her biri bir API isteği yaptı. Tüm değerler loopback fixture’ın programladığı kullanım sayıları. Bu deney, Hermes’in parent ve çocuk kullanımını nerede kaydettiğini gösteriyor. Cache, gerçek model hesabı ve kullanıcı kotası ölçülmedi. Gruplama deneyi teslim sayısını ölçtü. Gerçek model turu maliyeti ölçmek için aynı işleri toplu ve ayrı teslim eden devam edebilir hostta karşılıklı koşum gerekli. [Wire ve kullanım dosyaları](kanit/loopback-results.json)

## Deney matrisi

| Deney | Bulgular ve ölçüm sınırı |
|---|---|
| HER-01 | `live` CLI one-shot aynı çağrı sonucunu aldı. `mock` devam edebilir kontratta çocuk bitmeden handle döndü. [Wire](kanit/loopback-results.json) · [Kontrat](kanit/targeted-results.json) |
| HER-02 | `live` üç gerçek loopback isteği örtüştü. Tavan `2` iken `0` çocuk başladı. Derinlik `1` ile çocuk wire şemasında devir aracı yok. Derinlik varyantları `mock` kontratla doğrulandı. [Wire](kanit/loopback-results.json) · [Kontrat](kanit/targeted-results.json) |
| HER-03 | `mock` üç aynı iş için gerçek tamamlanma kuyruğunda 1/3/2 olay. Uyanan gerçek model turn ID’leri `not_run`. [Zaman çizelgesi](kanit/background-results.json) |
| HER-04 | `live` ayrı süreçler arası SQLite replay, aynı tamamlanma kimliği ve makbuz sonrası boş kuyruk. `mock` HTTP ve lease testinde çift kayıt yok. Gerçek model uyanışı ayrı açık. [Testler](kanit/targeted-results.json) |
| HER-05 | `mock` iteration banner, timeout cleanup, stalled worker ve iptalde kısmi sonuç. Gerçek sağlayıcıyla bütçe yakma `not_run`. [Testler](kanit/targeted-results.json) |
| HER-06 | `live` süreç handoff’u parent’a ulaştı. `mock` iptal, sahiplik ve finite onay kontratları geçti. Gerçek mesajlaşma onay kartı için test hesabı yok. [Testler](kanit/targeted-results.json) |
| HER-07 | `live` loopback’te varsayılan ve açık model rotası wire üzerinden gözlendi. Geçersiz route tier/effort kontrolü `mock` testte görevi reddetti. [Wire](kanit/loopback-results.json) · [Testler](kanit/targeted-results.json) |
| HER-08 | `mock` 1/3/2 teslim olayı. `live` inline CLI kullanım yazımı sahte sayaçla doğrulandı. Devam edebilir gerçek model A/B, cache ve kota açık. [Olaylar](kanit/background-results.json) · [Kullanım](kanit/loopback-results.json) |

## Kapanış

Hermes aynı görev listesini gerçek çocuk model çağrılarına açabildi, sınır üstü çağrıyı çocuk başlatmadan reddetti ve isteğe göre çocuk sonuçlarını ayrı teslim birimlerine böldü. En görünür maliyet farkı, yüksek eşzamanlılıkla açılan ayrı çocuk istekleri ve bağımsız tamamlanmaların devam eden hostta açabileceği ek parent turları. Ölçülen olay ve sahte sayaçlar gerçek abonelik harcaması hakkında hüküm vermeye yetmiyor. Hedefli upstream suite toplamı **170 geçti, 2 hata, 2 atlandı**. Windows biçim kontrolü ek iki tekrarda geçti. Dört izole CLI gateway süreci deney sonunda profilleri doğrulanarak kapatıldı. Sıradaki aday Rerun. [Ham test dökümü](kanit/targeted-results.json) · [Windows yolu kontrolü](kanit/windows-cwd-control.json)

## AGWF için ikinci denetim

- **HER-02 ve HER-03 · Hangi tavanın neyi saydığı.** `max_concurrent_children` bir çağrıdaki görev dizisini sınırlar. Arka plan havuzunda bir çağrının birden fazla teslim grubu aynı `slot_key` altında bir tane kapasite slotu tüketir. Ayrı çağrılar farklı slotlar alabilir. Dolu arka plan havuzunda normal dispatch inline’a düşebilir. Bu yüzden değer, bütün hostta aynı anda açılan fiziksel çocuk isteklerinin mutlak tavanı olarak kullanılamaz. `1/3/2` sayısı da detector, olay ve teslim politikasına aittir. API rotasında kalıcı teslim satırından sonraki model turunun sahibi istemcidir. [Arka plan kabulü](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/background.py#L810) · [Inline fallback](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/batch.py#L478) · [Teslim ölçümü](kanit/background-results.json)
- **HER-08 · Cache için unutulan mekanizma.** `prefix_stagger_seconds` varsayılan kapalı. Açıldığında batch içindeki ilk çocuk lider olur. Aynı provider, endpoint, model ve API kipini kullanan cache destekli sibling, liderin ilk yanıtı başlayana, lider bitene veya süre tavanına kadar bekler. İlk çocuk cache yolu kullanmıyorsa daha sonraki iki uyumlu çocuk için kendiliğinden ayrı bir lider seçilmez. Çocuk oluşturma yolu, desteklenen `1h` cache isteğini `5m` değerine çeker. Bu mekanizmalar çağrı sayısını azaltmaz. AGWF’de iki eşdeğer çocuğun aynı anda soğuk prefix yazıp yazmadığını sınamak için bir A/B koluna karşılık gelir. [Prefix gate](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/prefix_gate.py) · [Çocuk cache süresi](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/spawn.py#L157) · [Cache ve maliyet kontratları](kanit/cache-audit-tests.json)
- **HER-08 · Toplam maliyete ikinci kez ekleme riski.** Çocuk JSON’undaki `tokens` alanı `input` ve `output` taşır. Kaynak parent oturumunun USD tahminine pozitif child tahminini ekleyebilir. Parent maliyet tahmini ile child maliyetlerinin yeniden toplanması çift sayım üretebilir. Önceki `536 input / 40 output` hesabı USD’den türetilmedi, fixture’ın ayrı parent ve child token alanlarının toplamı. [Child token alanları](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/child_run.py#L698) · [Child maliyetini parent’a ekleme](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/results.py#L394)

## İki turlu şüpheci denetim

### Tur 1 — Kaynak ve çağrı zinciri

Önceki mekanizma listesinde eksik kalan parça ana ajana geri dönen child özetinin bütçesi. Hermes son gerçek ana prompt boyutunu kullanıyor. Kümülatif oturum girdisini ve varsa çoklu model danışmanlarının toplama katılan kullanımını bu pencereye yazmıyor. Kalan alanın yarısını özetlere bölüp karakter cinsinden tahmin ediyor. Dinamik sınırda 2.000 karakter taban, ayrıca varsayılan 24.000 karakter üst sınır var. Üst sınırı sıfırlamak dinamik sınırlamayı tek başına kaldırmıyor. Taban nedeniyle bütün özetlerin gerçekten pencereye sığacağı garanti edilemiyor. Büyük özetin başı ve sonu ana ajana dönüyor, ortası için bir okuma adresi eklenebiliyor. Disk kaydı yapısal olarak korunmuş ve temizlenmiş metin. Yazma hatasında kısaltılmış metin adres olmadan dönebiliyor. [Özet ve dosyaya taşıma](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/results.py#L164-L210) · [Sayaç ve bütçe](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/results.py#L242-L305)

### Tur 2 — Karşı kontroller

Özet bütçesi, tek seferlik görev ayak izi ve child teslim temizliği için üç hedefli pytest dosyasını izole Hermes profiliyle yeniden çalıştırdım. 23 test geçti. 25 milyon kümülatif token, aynı son prompt boyutuna sahip yeni oturumdan farklı özet sınırı üretmedi. Beş uzun özette baş ve son işaretleri model metninde kaldı ve tam sentetik içerik dosyadan okundu. Kullanım bilinmiyorsa dinamik hesap kapandı. Diğer testler temizlenmiş yapılandırılmış çıktı kendi JSON sözleşmesini koruyabildiğini, ancak büyük sonucun kırpılan sunumunun ayrı değerlendirilmesi gerektiğini gösteriyor. Ana ajan girdisini küçültmek için önemli bir aday. Gerçek modelde ortadaki kritik bilgi, ek okuma sayısı, tekrar işleme ve toplam tüketim birlikte ölçülmeli. Çocuk tarafında zaten harcanmış token bu teslim işlemiyle geri alınmaz. [Özet testleri](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/tests/agent/subagents/test_delegate_summary_budget.py) · [Teslim temizleme kontrolleri](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/tests/tools/test_delegated_output_redaction.py)


## 5 Aralık 2026 yeniden doğrulama

Dört canlı özet tüketimi kontrolü tekrar geçti. Daha sonraki yetkilendirmeden sonra Hermes native sağlayıcı zinciri iki gerçek alt ajan ve bir ana ajanla sınandı. Ana ve alt oturum toplamında dört sağlayıcı yanıtı ve 8.791 ham token kaydedildi. İlk erişim kontrolü ve sonraki canlı ölçüm ayrı kanıtlara dayanıyor. [Özet tüketici deneyi](CANLI-INCELEME-2026-12-03.md#5-aralık-2026-sağlayıcı-ve-canlı-tüketici-tekrarı) · [Gerçek sağlayıcı koşumu](CANLI-INCELEME-2026-12-03.md#hermes-ana-ajanı-ve-iki-alt-ajanla-gerçek-sağlayıcı-koşumu)
