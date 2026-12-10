# AGWF derin teknik incelemesi

1 Aralık 2026 · GitHub `main`, kurulu paket ve kontrollü tekrarlar

**Yayımlanan AGWF artık Goal’süz tam görev akışını destekliyor.** En belirgin açıklar, bununla aynı sürümdeki Goal’süz teknik toparlanma, operatöre gösterilen hazırlık durumunun gerçek atama kararıyla uyuşması ve standart Codex masaüstünde kullanıcı duruşunu koruyarak otomatik devam etme konularında. Model yükünün hangi kısmının AGWF’ye özgü olduğunu belirlemek için dört kollu J07 hâlâ gerekiyor. [1 Aralık röntgeni](RONTGEN-2026-12-01.md) · [Tekrarlanabilir deneyler](kanit/derin-deneyler-20261201.json)

## GitHub ve kurulumun kanıt zinciri

| Yüzey | Bu incelemede doğrulanan |
|---|---|
| GitHub | `Zehelit/agent-workflow-v1.1` deposu herkese açık. Tek uzak dal `main`, revizyon `3dfd957aea4a799e97eeb38fdc9d8365aac4d860`. PR #1, 1 Aralık 04.06 TSİ’de birleşti. PR 50 dosyada 5.160 ekleme ve 621 silme içeriyor. [Depo](https://github.com/Zehelit/agent-workflow-v1.1) · [PR #1](https://github.com/Zehelit/agent-workflow-v1.1/pull/1) |
| Kaynak ve seçici | Yerel `main` aynı commit’te. GitHub ağaç nesnesi 362 dosya gösterdi. 44 kurulu paket dosyası ile 4 seçici dosyasının özetleri yerel kaynakla eşleşti. [Sürüm karşılaştırması](RONTGEN-2026-12-01.md#hangi-sürüm-incelendi) |
| Yeniden derleme | Geçici dizinde çıkan manifest `d2eed106e91524d418d03ccef8ed8b0ddc697943b93a102288a3d4a6cf181917` ve ZIP `d4864868045e94098031cc786d996f9491a9c324f88aee905becedc128dca86e`, yürürlükteki yerel yayın makbuzuyla aynı. [Yeniden derleme kanıtı](kanit/derin-deneyler-20261201.json) |
| Yayın ve otomasyon | GitHub’da tag ve Release bulunmadı. `main` ağacında `.github/workflows` dosyası yok. API’de geçmiş `Agent Browser iOS Safari smoke` kaydı görünse de bu commit için check-run ve commit durum kaydı sayısı sıfır. Güncel 343 çekirdek ve 125 araç testi yerel kanıttır. PR metninde ayrıca 146 hedefli çekirdek testinden söz ediliyor. [Actions geçmişi](https://github.com/Zehelit/agent-workflow-v1.1/actions) · [Yerel doğrulama](RONTGEN-2026-12-01.md#bu-incelemedeki-doğrulamalar-ve-duruş) |
| Lisans ve dışarıdan izlenebilirlik | README, depoda lisans dosyası bulunmadığını açıkça belirtiyor ve GitHub lisans alanı boş. Yerel kontrollü ve native deneme raporlarının çoğu GitHub `main` ağacının parçası değil. Kamuya açık kapsam PR, README, kaynak ve test dosyalarından görülebiliyor. [Yayımlanan README](https://github.com/Zehelit/agent-workflow-v1.1/blob/3dfd957aea4a799e97eeb38fdc9d8365aac4d860/README.md) |

Diğer yerel iş ağacındaki `agwf/p1-5` değişiklikleri ayrı ele alındı. Kontrol anında dalın HEAD’i `3dfd957` olsa da üç dosyada çalışma dizini farkı vardı. Bu ağaçtan üretilmiş aday makbuzu `383ca049…`. GitHub ve kurulu seçici `d2eed106…` sürümünü gösteriyor. Taslakta görülen davranış yayımlanan sürüme mal edilmedi. [P1.5 aday raporu](<C:/Users/Doruk/.codex/worktrees/agwf-p1-5/agent-workflow/reports/p1-5-20261201/P1.5-SONUC.md>)

## Görev devrinde kuralların çalıştığı sınırlar

Ana sohbet görevleri seçer ve gerçek Codex çağrılarını yapar. `candidate.py` paket sınırını, watcher yaşam döngüsünü ve çekirdek erişimini koordine eder. `workflow.py` plan, girdi/pin, yazıcı, model, kapasite ve teslimi doğrular. `coordination.py` native sınırdan önce niyeti diske alır ve doğru makbuz gelene kadar belirsizliği korur. Native çalışma veya kabul hiçbir zaman yalnız bir slot sayısına indirgenemez. [Atama ve journal sözleşmesi](../../../skills/agent-workflow-v1-1/references/operations.md#mechanical-coordination-and-durable-dispatch-n05)

Günlüklü çağrıda `prepare → dispatch-start → native çağrı → envanter → reconcile` sırası var. `dispatch-start` sonrasında belirsiz iş varken yeni hazırlık kapalı. Bu, çağrı kabulünün sırasını belirler. İlk çağrı uzlaştırıldıktan sonra çocuk hâlâ çalışırken ikinci bağımsız çocuk çalışmaya başlayabilir. Paralel yürütme ile aynı anda birden fazla belirsiz atama açmak farklı durumlar. Kurulu rol effort varsayılanları ve `fork_turns=none` politikası 1 Aralık röntgenindeki gibi doğrulandı. [Hazırlık](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1903) · [Native sınır](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1963)

| Kontrollü vaka | Gözlenen sonuç | Pratik anlamı |
|---|---|---|
| Doğru Goal’süz yetki, `plan={}`, tek ajan teslimi | `accept-local → complete`, `delivery=accepted`. Yeni dizine restore edilen dosya özeti beklentiyle eşleşti. | Goal’süz küçük işte tam çekirdek kapanışı ve kabul ayrı ayrı mümkün. |
| Plan yokken `task` | Görev `ready` oldu. Plan mevcut olduğunda rol, öncüller ve inceleme bayrağı doğrulanıyor. | Skill’in `plan` istemesi ile düşük düzeyli komutun kabul sözleşmesi farklı. Sırf etkin durum görülmesi planın kaydedildiğini göstermiyor. |
| Planda var, görev hiç oluşturulmadı | `complete` başarıyla döndü. `delivery=pending` ve ilgili görev `not_created`. | Kapanış yönetimsel bir durum. Kullanıcı teslimi veya entegrasyon testini yalnız `complete` ile değerlendiren çağıran, eksik işi başarılı sanabilir. |
| Tek çocuk slotu, daha önce kaydedilmiş çocuk taze envanterde yok | `status` bir boş slot ve `ready_tasks` içinde ikinci görevi gösterdi. Aynı koşulda `prepare` `capacity exhausted` ile reddetti. | Hazırlık ekranı yanlış olumlu. Atama koruması çalışıyor. `readiness` ham envanterdeki çocukları sayarken `live` kayıtlı fakat envanterde görünmeyen çocuğu `unknown` olarak ekliyor. |
| `record` için farklı oturumun kimliği yazılmış makbuz | Seri yolda `running` kabul edildi. Günlüklü `reconcile` yolu aynı tür uyuşmazlığı reddetti. Eşleşen makbuz kabul edildi. | Eski yol yapısal kimlik tutarlılığında daha zayıf. Gerçek Codex aracının yanlış makbuz ürettiği gözlenmedi. |

Bu deneylerin görev, Goal ve makbuz girdileri kontrollü ve model çağrısız. Yapısal sonuçlar yayımlanan kaynakta tekrarlandı. [Deney kodu](kanit/derin-deneyler-20261201.py) · [Sonuç JSON’u](kanit/derin-deneyler-20261201.json) · [Hazırlık seçenekleri](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1263) · [Seri kayıt ve geç makbuz](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1946)

## Duruş ve toparlanmanın üç ayrı sınırı

**Goal’süz teknik toparlanma.** Gerçek 1 Aralık inceleme koşumunda taze kota makbuzu gecikince `usage_receipt_expired` oluştu. Watcher çıktı, rapor doğrulanmış checkpoint ile korundu. Kontrollü tekrar, taze kullanım ve envanter verilse bile `resume usage_recovery` dalının `separate app goal observation required` ile durduğunu doğruladı. Aynı checkpoint üzerinde duruş sonrası doğrudan kullanıcı devamı başarılı oldu ve sıradaki `ready` görev korundu. Aktif çalışmada kullanılan `recover-watcher` ise `SAVE` kaydı taşımayan süreç kaybı için ayrı. [Gerçek inceleme duruşu](RONTGEN-2026-12-01.md#bu-incelemedeki-doğrulamalar-ve-duruş) · [Kontrollü tekrar](kanit/derin-deneyler-20261201.json) · [Teknik devam dalı](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L2127)

**Native Goal’u bekletme ile uyanma.** Güvenli duruş başarılı olduğunda son aktif tur normal kapanabilir ve Goal `paused` kalır. Otomatik köprü ise kullanıcı `paused` durumunu korur ve doğrulanmış `usageLimited` için ayrı yol işletir. Günlük masaüstünde gerçek bir hesabın doğal yenilenmesi ve normal simgeden soğuk açılışla aynı Goal’un otomatik ilerlediği doğrulanmadı. Sahip kimliği ve uygun kontrol bağlantısı teknik önkoşul. Yönetilen Windows App Server deneylerinde aynı hesabın yenilenmesi, kontrollü hesap geçişi ve çift tetikte tek devam gözlendi. [Köprü sözleşmesi](../../../skills/agent-workflow-v1-1/references/account-wake-controls.md) · [Yönetilen ve standart konak karşılaştırması](../../../reports/agwf-sinama-20261129/p0-kurulum-kabul-20261130/P1-UYGULAMA-SONUCLARI.md)

**Kullanıcı duruşu ile son native yazma arasındaki yarış.** Yayımlanan köprü, Goal ve bildirimleri son kez okuyup sonra ayrı bir `thread/goal/set` çağrısı yapıyor. Kullanılan native şemada bu son yazmaya beklenen önceki durum veya revizyon koşulu eklenemiyor. Ayrı gerçek App Server ve loopback sağlayıcıya ait mevcut kontrollü kayıtta, son okuma `usageLimited`, kullanıcı yazması `paused`, ardından eski okumaya dayanarak gönderilen otomatik yazma `active` oldu ve bir model isteği çıktı. Bu deney, yerleşik RPC sınırının son okuma ile yazmayı atomik bağlamadığını gösteriyor. Günlük kullanıcı hesabında bu yarışın oluştuğuna dair kayıt yok. Bir duruş bildirimi yazmadan önce görülürse kaynak onu iptal ediyor. Sonradan görülürse yerel checkpoint kurtarmasını kesebilir, ancak başlamış native model isteğiyle aynı işlem değildir. [Yayımlanan aktivasyon kodu](../../../skills/agent-workflow-v1-1/scripts/account_wake.py#L755) · [Yalıtılmış native olay kaydı](<C:/Users/Doruk/.codex/worktrees/agwf-p1-5/agent-workflow/reports/p1-5-20261201/native-pause-race.json>)

### Yayımlanmamış kota kimliği düzeltmesi

Köprünün son kota okuması sırasında `account/read` aynı kullanıcıyı gösterdiği halde kota sonucunun `accountId` alanı eksik olabilir. Aynı kontrollü RPC girdisiyle yayımlanmış `current_quota` yardımcı işlevi `snapshot_account_id=null` içeren sonucu kabul etti. Yerel P1.5 düzeltmesi `native Codex quota snapshot account is unverified` ile reddetti. Bu, taslağın dar bir kimlik kontrolünü sıkılaştırdığını gösteriyor. Atomik native Goal yazımı ve standart masaüstü sahip erişimi ayrı kalıyor. [Yayımlanan yardımcı işlev](../../../skills/agent-workflow-v1-1/scripts/account_wake.py#L438) · [P1.5 taslak ve regresyon kanıtı](<C:/Users/Doruk/.codex/worktrees/agwf-p1-5/agent-workflow/reports/p1-5-20261201/P1.5-SONUC.md>)

## Bağlam, ölçüm ve gerçek rol örnekleri

- **Hazırlanan metnin gerçek boyutu.** Aynı dar amaç, kabul ölçütü ve temiz bağlamla beş normal rol için `prepare` argümanı oluşturuldu. Bu Windows örneğinde role göre 2.450–2.721 UTF-8 bayt üretildi. Bu, AGWF’nin teslim ettiği rol ve görev mesajının büyüklüğü. Codex sistem girdileri, görev kaynakları, araç yanıtları ve model tokenizasyonu için ayrı ölçüm gerekir. [Rol ölçümleri](kanit/derin-deneyler-20261201.json)
- **Seçmeli bağlam.** Bağımsız `render-active-run.py`, `--run-id` almadığı için kurulu koşum dizinindeki `state.json` yerine varsayılan yolu açıyor. Aktif kurulu koşum üzerinde önceki turda `CONTEXT_IO` ile doğrudan gözlendi. N06 çekirdek desteği ve `current_context` doğrulaması mevcut. Sorun bu bağımsız CLI’nin koşum çözümlemesinde. [Bağımsız yardımcı](../../../skills/agent-workflow-v1-1/tools/render-active-run.py) · [Doğrudan CLI gözlemi](RONTGEN-2026-12-01.md#önceki-bulguların-güncel-durumu)
- **N08 ölçüm kenarları.** Aynı native oturum ve göreve iki ayrı kaynak kimliği verildiğinde, iki örtüşen 10 saniyelik kayıt 10 saniye duvar süresi ve 20 saniye ajan aralığı olarak çıktı. `null` beklenen ve `null` gözlenen alanlarla `passed=true` raporu da elde edildi. Yanıt tokenları 22 olarak toplandı. J07’de bir native oturum için tek kaynak seçilmeli ve gerekli kontroller sayısal değer bulunmadan başarılı sayılmamalı. [Ölçüm tekrarları](kanit/derin-deneyler-20261201.json) · [N08 kaynak](../../../skills/agent-workflow-v1-1/tools/extract-usage.py#L383)

30 Kasım’ın önceki aday manifesti `0f7533d1…` ile yürütülen iki AGWF zincirindeki altı oturumu, bu incelemede native JSONL üzerinden yeniden okudum. Her birinde oturum başlığı, aynı native tur kimliği, `turn_context` model/effort ve benzersiz yanıt kullanım toplamı kabul dosyasıyla eşleşti. İki koşumun bağımsız verifier sonucu 13 kontroldür. [Asıl kabul dosyası](../../../reports/agwf-sinama-20261129/canli/orkestrasyon-kabul-20261130.json)

| Önceki AGWF örneği | Coordinator | Implementer | Verifier | Çocuk toplamı |
|---|---:|---:|---:|---:|
| Goal’süz · `xhigh / medium / xhigh` | 42.153 | 45.252 | 9.427 | 96.832 |
| Goal’lü · `xhigh / medium / xhigh` | 43.638 | 47.219 | 11.610 | 102.467 |

Birim önbellek dışı girdi ve çıktı tokenı. Bunlar yalnız alt oturumların değerleri. Ana oturumları, model etkinliği dışında kalan işleri ve aynı şartlarda bir tek ajan karşılığını içermiyor. Bu nedenle Goal açık veya kapalı olmanın, kullanılan effort’un ya da AGWF katmanının tek başına maliyetini bu tablodan çıkarmak mümkün değil.

## J07 ile ölçülebilecek ayrım

| Ölçü | Hesap |
|---|---|
| Tek ajan yönetim yükü | `AGWF tek ajan − Codex tek ajan` |
| Aynı ekipte AGWF farkı | `AGWF iki alt ajan − Codex iki alt ajan` |
| Delegasyonla birlikte büyüyen ek AGWF yükü | `(AGWF iki alt ajan − AGWF tek ajan) − (Codex iki alt ajan − Codex tek ajan)` |

Dört kol yeni, Goal’süz oturum, eşit başlangıç SHA-256, `gpt-6.2-sol / medium`, aynı iki ayrılabilir alt görev ve aynı harici kabul koşullarıyla kurulabilir. Normal akışta yapım işi için sınırlı implementer, ek `xhigh` planlayıcı veya verifier gerektirmeyecek kadar dar bir fixture seçilir. Daha kapsamlı bağımsız incelemenin etkisi ayrı deney olur. AGWF’de `plan`, `task`, `prepare`, `dispatch-start` ve native makbuzun gerçek kayıtlarının bulunduğu doğrulanır. Dosya yazma altyapısı engellenirse iki kontrol kolunda da önceki yapılandırılmış teslim yöntemi aynı uygulanır veya koşum başarısız olarak saklanır. Yeni çalışma sırasında yalnız ortak hesap penceresi değişiminden token harcaması çıkarılmaz. Önbellekli ham girdi ve önbellek dışı metrik ayrı raporlanır. Soğuk/sıcak başlangıca aşırı ağırlık vermemek için kol sırası tekrarlar arasında değiştirilir. [Önceki Codex referansları ve Windows engeli](j07/README.md) · [Yayımlanan ölçüm sözleşmesi](../../../skills/agent-workflow-v1-1/references/measurement.md)

29 Kasım doğrudan Codex referansları 23.256 ve 49.431 tokenla aynı 7 kabul kontrolünü geçti. Bu deneyde iki çocuğun ek yükü ölçüldü. **Güncel `d2eed106…` AGWF kolları için eşleştirilmiş canlı token sonucu bulunmuyor.** Kontrollü çekirdek kanıtı ve önceki native AGWF rol örnekleri bu dört kollu ölçümün yerine kullanılamaz.

## Tekrar ve kanıt sınırı

```powershell
python -X utf8 -B docs/orkestrasyon-arastirmasi/agwf/kanit/derin-deneyler-20261201.py
git ls-remote --symref origin HEAD refs/heads/main
gh pr view 1 --json url,state,mergeCommit,changedFiles
```

Deney dosyası yeni geçici projelerde, açıkça kontrollü girdilerle çalışır. Kullanımdaki Codex oturumu, watcher’ı, Goal’u veya kurulu seçici ayarını değiştirmez. Ürün kaynağında düzeltme yapılmadı. İncelemenin son durumunda önceki Goal’süz AGWF koşumu kendi checkpoint’i ve `halted` durumuyla saklıydı. Bu rapor, sonraki ayrı native araştırma hedefinin çıktısıdır.
