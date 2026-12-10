# T3 Code — Kaynak ve çalışma röntgeni

3 Aralık 2026 · [Deney planı](INCELEME-ARASTIRMA-RAPORLAMA-PLANI.md) · [İlk röntgen](RONTGEN-2026-12-02.md) · [Kanıt manifesti](kanit/manifest.json)

T3 Code, sağlayıcı CLI’larını ve ajanlarını ortak bir sunucuyla web, masaüstü, mobil ve CLI yüzeylerine açıyor. Yerel ve bağlı makinelerdeki projeleri, thread’leri ve çalışma alanlarını yönetiyor. Native sağlayıcı alt ajanı, T3 tarafından yönetilen alt görev, yeni üst seviye sohbet ve mevcut thread’i başka ortama taşıma ayrı işlemler. Bunlara ek olarak kendine ait kalıcı workflow çalıştırıcısı var. İncelenen model talimatı workflow’u ancak kullanıcı istediğinde öneriyor. [Kaynak](https://github.com/pingdotgg/t3code/tree/6fce38c9423b9cf0c69c70a7def06ba1e747d608) · [Model talimatı](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/packages/provider-core/src/server/orchestrationInstructions.ts)

## Sürüm ve ortam

Kaynak deneyleri plan revizyonu `6fce38c9423b9cf0c69c70a7def06ba1e747d608`, Windows x64, Node `26.13.1` ve pnpm `12.14.0` ile yapıldı. GitHub’da `main` ucu `ea96d22eeb340003703902f044aab2b32c633f9e`, kararlı `v0.1.13` etiketi `bc0f04da94f64b5e487c598761a43b4cf06b2ac9`. İncelenen MCP, orkestrasyon, peer ve provider-core yollarında plan ile `main` arasında 50 dosya, etiket ile plan arasında 258 dosya farklıydı. Kaynak testleri plan commit’ine ait. İki gerçek headless sunucu ayrı geçici kopyaların dağıtım paketiyle çalıştı. Bu paketler ve kaynak testleri ayrı kaydedildi. [Kararlı sürüm](https://github.com/pingdotgg/t3code/releases/tag/v0.1.13) · [Kaynak farkı](https://github.com/pingdotgg/t3code/compare/6fce38c9423b9cf0c69c70a7def06ba1e747d608...ea96d22eeb340003703902f044aab2b32c633f9e) · [Depo test kılavuzu](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/docs/internals/15_testing.md)

## Rota ve kimlikler

```mermaid
flowchart TD
    A[Model veya kullanıcı isteği] --> B{İstenen işlem}
    B -->|Mevcut sağlayıcı ve ek ayar yok| C[Native alt ajan ve sağlayıcı kimliği]
    B -->|Ayrı rota, ayar, worktree veya arka plan| D[delegate_task ve model ön kontrolü]
    D --> E[Yerel childThreadId veya remote child]
    E --> F[Run ve attempt, adapter oturumu, sonuç teslimi]
    B -->|Yeni sohbet talebi| G[Üst seviye thread ve workspaceStrategy]
    B -->|Mevcut thread'i taşı| H[Handoff, repo eşleştirme ve konuşma aktarımı]
```

| Yol | Seçim ve bağlam | Kimlik ve sahiplik |
|---|---|---|
| Native alt ajan | Aynı sağlayıcı, model sağlayıcıda var, özel ayar yok ve native araç erişilebilir. Talimat Codex için `spawn_agent` ve bekleme, Claude için ön planda `Agent` der. Codex subscription-sharing için kaynak testinde T3 delegasyonu seçilir. | Sağlayıcı child thread/task kimliği. Adapter olayından T3 `subagent.updated` projeksiyonu. |
| Yönetilen `delegate_task` | Başka sağlayıcı, özel ayar, worktree veya arka plan. `orchestrator_capabilities` ile sağlayıcı/model keşfi. `target.options` aracılığıyla effort gibi ayarlar ve ayrı mode ön kontrolü. | T3 task, parent run/thread, yerel `childThreadId` ve ayrı run/attempt. Remote child için hedef `environmentId` ve uzak kimlik. |
| Yeni üst seviye thread | `t3_thread_launch` ve `create_threads`, model talimatında kullanıcı yeni konuşma isteyince kullanılıyor. | Bağımsız thread. Checkout `workspaceStrategy` ile, aksi halde proje kökü. |
| Remote handoff | Mevcut thread’i konuşma ve uygun Git işiyle hedefte sürdürür. Linked ortamı ve repo eşini seçer. | Kaynak thread’de hareket durumu, hedefte yeni thread ve aktarılmış bağlam. Hedefe özgü oturum kimliği. |

Talimatları üreten gerçek fonksiyonda 17 koşul doğrulandı. Aynı sağlayıcıda native yönlendirme, çapraz sağlayıcı ve worktree rotası, arka plan kuralı, yanlış sağlayıcıya kendiliğinden geçmeme ve talimatın gereksiz tekrar edilmemesi bunların içinde. Bunlar modelin hangi yolu fiilen seçeceğine dair deterministik çağrılar yerine modele sunulan talimatlar. Hedefli MCP testleri, ilan edilmeyen model, adapter yokluğu ve izin yükseltme isteklerinin kabul edilmediğini ayrıca gösterdi. [Model talimatı deneyi](kanit/instructions-observations.json) · [MCP servisi](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/OrchestratorMcpService.ts) · [Yetki çözümleme](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/delegatedTaskModes.ts)

## Yönetilen iş, bekleme ve iptal

MCP servisi çağıran scope’un izinlerini, proje seçimini, model/instance varlığını ve seçenekleri kontrol ediyor. `runtimeMode` ve `interactionMode` çocukta ebeveyninkinden geniş olamaz. Hedef, miras alınan runtime modunu sunmuyorsa daha dar desteklenen mod seçilebiliyor. Açıkça istenmiş desteklenmeyen mod hata veriyor. Hedef model reddi, yeni model id’si veya izin seçiminin gerekliliğini gösteren anlaşılır tool hatası dönüyor. [MCP servisi](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/OrchestratorMcpService.ts) · [Kontrat testleri](kanit/targeted-tests.json)

Yerel thread üzerinde `clientRequestId` ile kabul edilmiş dispatch, aynı kimlik tekrar gelirse ilk task’a bağlanıyor. Yeni istek child hazırlığını başlatıyor. Async çağrı, bekleme talimatını `next` ile taşıyabiliyor. Model talimatı `task_status` ve ayrı watcher döngüsüyle sürekli sorgulama yerine bu dönüşü izlemeyi söylüyor. Çocuk sonucu hazırken ebeveyn tarafında aynı anda biriken sibling teslimleri tek wake kabulünde gruplanabiliyor. Ebeveynin bağlantısı koptuğunda kabul edilmiş child’ın hazırlanması testte devam etti. Beklemeli çağrı kesilince sonraki tamamlanmayı ana tarafa açabilecek wake politikası gözlendi. [MCP kontratı](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/packages/contracts/src/orchestratorMcp.ts) · [Tamamlanma testleri](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/orchestration-v2/DelegatedCompletionDelivery.test.ts)

`task_cancel`, task kimliğini çözüp durdurma yoluna bağlanıyor. Kota sonrasında tekrar açılmayı bekleyen çocukta iptal edildikten sonra reset gelince çalışma yeniden başlamadı. Child’da ebeveynin önceden sıraya aldığı sonraki mesaj da iptal edildi. Native Codex replay’de rollback, parent turu sonlandıktan sonra hâlâ çalışan alt ajanı da kesebildi. Yönetilen ve native yolların testleri ayrı adapter sınırında çalıştırıldı. [Kota ve iptal testleri](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/TaskCancelUsageLimit.integration.test.ts) · [Codex adapter testleri](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/orchestration-v2/Adapters/CodexAdapterV2.test.ts)

## Checkout, checkpoint ve uzak ortam

Yerel `isolation:"worktree"` child’a checkout hazırlayıp thread’e bağlanıyor. `shared`, uygun parent checkout’ını kullanabiliyor. Workspace stratejisi proje kökü, parent worktree ve hedef projeyi farklı yerleşimler olarak tutuyor. Checkpoint testlerinde gerçek yerel Git dosyaları kullanıldı. Çok depolu task klasörünün checkpoint’i, atılan turun değiştirdiği depoları geri aldı. Eksik baz veya sonradan patlayan restore etkileri ayrı hata vakalarıyla ölçüldü. Windows thread launch suite’inde bazı Git yol ve layout beklentileri başarısız kaldı. [Checkpoint ve rollback testleri](kanit/targeted-tests.json) · [Worktree hazırlığı](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/orchestration-v2/ThreadLaunchService.ts)

Kararlı iki sunucuda aynı ACP `showcase` replay’i, bir üst seviye thread’de proje kökünde ve diğerinde gerçek Git worktree’de başlattım. Gerçek adapter ayrı iki ACP süreci ve iki ayrı provider session oluşturdu. `session/prompt` ile `end_turn` arasındaki aralıklar **3,95 saniye** örtüştü. İzleyicinin yazdığı aynı adlı dosya ilk kolda proje kökünde, ikinci kolda yalnız ayrı checkout’ta bulundu. T3 `threadId` ve `runId`, ACP `sessionId` ve PID ile kanıt dosyasında eşleştirildi. Replay metnindeki kod yazımı iddiasından yalnızca bağımsız kontrol dosyası deney kabulü olarak kullanıldı. [Gerçek CLI ve ACP izi](kanit/portable-observations.json)

Kararlı paket iki `127.0.0.1` sunucusunu iki ayrı profil ve ortam kimliğiyle açtı. İlk bağlantı girişimi ayar kapalı olduğu için açıkça reddedildi. Her iki geçici profilde `linkedEnvironmentsEnabled` açılınca bir sunucu öbürünü `read-only` olarak bağladı ve doğru ortam kimliğini döndürdü. Taşıma ve uzak görev ayrı kaynak deneylerinde yerel testkit ile çalıştırıldı. Remote delegation, yerelde child thread açmadan uzak hedefi parent task’a bağladı ve sonucu döndürdü. Handoff testleri gerçek fixture Git depolarında konuşma ve uncommitted işin aktarımını, ayrıca kayıp import cevabıyla tekrarını kontrol etti. Uzak delegasyonun kendi alanında worktree isteği reddediliyor. İki paket sunucusundaki `read-only` bağlantı yalnız gerçek bağlantıyı doğruladı. Canlı peer model çalışması model kullanılabilirliği ve uygun çalıştırma scope’u gerektiriyor. [Paket kanıtı](kanit/portable-observations.json) · [Remote delegation](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/peer/RemoteDelegation.ts) · [Handoff](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/peer/handoff/ThreadHandoff.ts)

## Olay ve token hesabı

Codex adapter, sağlayıcının native thread ve turn kimliklerini T3 projeksiyonuna bağlıyor. Kullanımda iki ayrı şekil var. Aktif bağlam göstergesi, `thread/tokenUsage/updated` içindeki son bağlamın `last` değerini kullanıyor. Exit olayı, ilgili turun mevcut sağlayıcı kullanımını `provider_turn.updated` içinde taşıyabiliyor. `usageScope` ve `hasSubagents`, sayıların hangi çalışmalara ait olduğunu okumak için gerekli. [Adapter](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/orchestration-v2/Adapters/CodexAdapterV2.ts) · [Testler](kanit/targeted-tests.json)

| Replay kanıtı | Girdi | Cache isabetli girdi | Çıktı | Reasoning |
|---|---:|---:|---:|---:|
| Aktif bağlam `last`, `usedTokens=50.000` | 45.000 | 10.000 | 5.000 | 1.000 |
| Terminal `main_agent`, `hasSubagents=false` | 10 | 2 | 5 | 1 |

Satırlar iki ayrı sentetik replay’e ait. `cache` girdinin, `reasoning` çıktının alt kümesi. Aynı parent/child zincirindeki gerçek model çağrılı A/B için ödeme veya kota sayacı çıkarılamadı. Ayrı kimlik ve tekil alanların adapter’a girdiği doğrulandı. Gerçek model yanıtı ya da provider hesabıyla mutabakat açık. [Sayaç testleri](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/orchestration-v2/Adapters/CodexAdapterV2.test.ts)

## Deney matrisi

| Deney | Sonuç ve sınır |
|---|---|
| T3C-01 | `live` yerel talimat fonksiyonu ve `mock` kayıtlı MCP yetki/rota testleri. Seçenek kalıtımı, başka hedef ve worktree ayrımı. Modelin serbest rota tercihi `not_run`. |
| T3C-02 | `mock` native Codex replay ve yönetilen MCP çocuk. `live` bağımsız T3 CLI thread’leri, ayrı ACP session ve PID’ler, bağımsız dosya kabulü. Üç kolda aynı canlı model görevi `blocked`. |
| T3C-03 | `mock` running `next`, sibling teslim grubu, peer completion wake. Fiziksel iki provider işlemi için örtüşme ölçümü `not_run`. |
| T3C-04 | `mock` iptal, kullanım limiti reset’i, queued followup, kopmuş istemci ve tekrar kabul. Gerçek süreç çoğalmaması doğrudan ölçülmedi. |
| T3C-05 | `mock` adapter yokluğu, ilan dışı model, erişim ve kota eşikleri ayrı testlerden geçti. Sessiz model değiştirme bu kontrollerde görülmedi. |
| T3C-06 | `live` proje kökü ve Git worktree ayırma, ayrı fiziksel cwd ve iki dosya işareti. Yerel multi-repo rollback fixture’ları geçti. Windows launch ve sınır testlerinde dört hata var. |
| T3C-07 | `live` iki paket sunucusu ve doğru kimlikli read-only bağlantı. `mock` peer protocol/handoff, gerçek geçici Git verisi. Handoff hata vakası Windows’ta kırıldı. Canlı uzak sağlayıcı oturumu ve devamı `blocked`. |
| T3C-08 | `mock` adapter replay ile active-context ve terminal token alanları. Gerçek hesap/token/kota mutabakatı `blocked`. |

## Kapanış

**690 hedefli test geçti, 5 hata, 1 atlandı.** Aynı beş hata ayrı tekrar koşumunda görüldü. İki vaka `/` ve `\` ayracını birebir karşılaştırıyor. İki layout vakası `starting` beklerken `failed` döndü. Bir handoff vakası beklenen ayrıntılı mesaj yerine genel `git worktree failed.` döndürdü ve test kaynak thread’in tekrar kullanılabilirliğini sınayan sonraki satıra ulaşamadı. MCP rota, iptal, completion delivery, checkpoint ve Codex replay grupları geçti. Sıradaki aday Superpowers. [Hedefli test sonuçları](kanit/targeted-tests.json)

## AGWF için ikinci denetim

- **T3C-03 ve T3C-06.** Ölçülen 3,95 saniyelik sağlayıcı örtüşmesi iki bağımsız üst seviye thread'e ait. Yönetilen kardeş görevlerde teslim gruplama ve parent'ı uyandırma testlerde doğrulandı. Kardeş child'ların gerçek sağlayıcı süreçlerinde örtüşmesi açık. [ACP izi](kanit/portable-observations.json) · [MCP testleri](kanit/targeted-tests.json)
- **T3C-04.** `clientRequestId` verilirse komut kimliği çağrı kapsamı, işlem, istek anahtarı ve gerektiğinde dizi indeksiyle üretiliyor. Alan atlanırsa her çağrı yeni UUID alıyor. Kaynak testleri, run kaydı işlendikten sonra çağıran koparsa child hazırlığının ilerlediğini ve aynı kimlikle kabul edilmiş isteğin rota sonradan devre dışı kalsa da mevcut sonucu döndürdüğünü doğruluyor. Ağ tekrarı sonrası fiziksel sağlayıcı oturumunun tek örnek kalması deneyde sayılmadı. [Kimlik üretimi](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/OrchestratorMcpService.ts#L849-L864) · [İstek anahtarı](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/OrchestratorMcpService.ts#L1911-L1912) · [Tekrar ve kopma testleri](kanit/targeted-tests.json)
- **T3C-08.** Codex terminal sayacı `main_agent` kapsamını `hasSubagents=true` olduğunda da koruyor. `complete` bağlı turun durumunu, `partial` kullanımı gözlenmiş ancak tamamlanmamış bir turu, `unavailable` gözlem eksikliğini belirtiyor. Testler aynı kümülatif güncellemenin yeniden sayılmamasını, geçmişten devreden sayaçların ayıklanmasını ve sıkıştırma sırasında sayaç sıfırlanınca önceki yanıtların korunmasını gösteriyor. Takım toplamı için alt ajanların ayrı kullanım kayıtlarını kendi thread ve turn kimlikleriyle eşlemek gerekiyor. [Adapter kayıt anahtarları](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/orchestration-v2/Adapters/CodexAdapterV2.ts#L2476-L2502) · [Terminal kullanım kapsamı](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/provider/CodexTurnTokenUsage.ts#L137-L169) · [Sayaç testleri](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/provider/TurnTokenUsage.test.ts#L27-L79)

## İki turlu şüpheci denetim

### Tur 1 — Kaynak ve çağrı zinciri

Yönetilen MCP `task_status`, salt okunur bir sorgu gibi görünse de terminal sonucu görünce completion delivery için acknowledge komutu yazabiliyor. Sadece terminal durum ve henüz acknowledge/dispose edilmemiş teslim için işlem yapıyor. `observedByRunId` parent'ın aynı provider instance üzerindeki aktif run'ından türetiliyor ve yoksa null. Bu alan, modelin sonucu işleyip doğru karar verdiğini ispatlamıyor. Blocking wait terminal sonuç teslim edemeden çıkarsa finalizer wake politikasını yükseltiyor. Başarılı terminal sonuçta bu yükseltme gerekmiyor. Dolayısıyla `status` okuyucusu ile sonuç tüketen istemci arasındaki ayrım, hem kayıp teslim hem ek wake riski için önemli. [Terminal acknowledgement](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/OrchestratorMcpService.ts#L2139-L2169) · [Wait finalizer](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/OrchestratorMcpService.ts#L2223-L2235) · [task_status girişi](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/OrchestratorMcpService.ts#L3196-L3199)

### Tur 2 — Karşı kontroller

`OrchestratorMcpService.test.ts` içinde acknowledgement, wait dönüşleri ve yarıda kesilen blocking delegation seçkisini yeniden çalıştırdım. 9 geçti, filtre dışında 101 atlandı. Bekleyen alt iş varken status hiçbir acknowledge yazmadı. İlk terminal acknowledge hatası çağrıya döndü. Sonraki status yeni komut kimliğiyle terminal özeti aldı. Buradaki yeni kimlik acknowledgement denemesine ait. Task dispatch'in aynı intent kimliğiyle replay edilmesiyle karıştırılmamalı. Yarıda kesilen blocking local ve remote wait, fikstürde sonradan async gibi uyandırabiliyor. Bunlar adapter kontratları. Kaç gerçek parent model isteği açıldığını test sayısından çıkaramayız. [Acknowledge ve yarış kontrolü](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/OrchestratorMcpService.test.ts#L235-L258) · [Blocking iptal kontratı](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/OrchestratorMcpService.test.ts#L3889) · [Önceki test çıktıları](kanit/targeted-tests.json)

## 5 Aralık 2026 Windows fikstürü tekrarı

Beş başarısız kontrol, kaynak ürüne dokunmadan iki geçici test kopyasında tekrarlandı. Yerel yol biçimi normalize edilince iki worktree vakası geçti. Handoff kontrolü Windows'un genel Git hata metnini de kabul ettiğinde sonraki adımlara ulaştı. Kaynak konuşma yeni mesaj aldı ve hedefte yarım konuşma kalmadı. İki layout vakası Windows komut sözdizimine uyarlanan kontrolde de failed döndü. [Test sonucu](kanit/windows-tekrar-2026-12-05/fixture-test.json) · [Fikstür farkı](kanit/windows-tekrar-2026-12-05/fixture-changes.diff)

### Windows layout komutunun ayrıştırma kontrolü

Ürün Windows’ta layout metnini `cmd.exe /d /s /c` ile çalıştırıyor ve `T3_WORKTREE_*` değişkenlerini ortamına veriyor. Windows değişken sözdizimi kullanılan iki fikstürde dört beklenti doğrulandı. Tırnaklı komutun iki vakası `failed` döndü, çalışma yolu ve komut işareti oluşmadı. Tırnaksız ve boşluksuz yolları kullanan iki vaka `starting` durumuna geçti, işaret dosyasını yazdı ve worktree yolu aldı. Ayrı Node kontrolünde boşluklu yolu koruyan tırnaklı komut, varsayılan argv ile sözdizimi hatası ve `exit 1` verdi. Aynı komut `windowsVerbatimArguments` ve dış sarmalayıcı tırnakla `exit 0` verdi. Böylece özgün fikstürün POSIX sözdizimi sorunu ve ürünün Windows komut çağrısındaki tırnak işleme davranışı ayrı ayrı gözlendi. Ürün kaynak dosyası değiştirilmedi. [Dört beklentinin sonucu](kanit/windows-layout-2026-12-05/test-report.json) · [Durum ve komut çıktıları](kanit/windows-layout-2026-12-05/test-run.log) · [Komut ayrıştırma kontrolü](kanit/windows-layout-2026-12-05/cmd-layout-control.json) · [Fikstür](kanit/windows-layout-2026-12-05/t3_layout_retest.py) · [Ürün Windows çalıştırma yolu](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/workspace/TaskFolders.ts#L520-L546)
