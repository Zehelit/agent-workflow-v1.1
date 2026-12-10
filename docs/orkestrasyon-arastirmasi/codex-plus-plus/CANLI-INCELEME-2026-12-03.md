# Codex++ canlı profil kuyruğu ve teslim

> **5 Aralık 2026 kapsam kararı.** Bu belgedeki `gpt-6.1-sol` koşumları tarihsel kayıt olarak tutuluyor. Bunlardan çıkarılan görev kabulü, süre, token ve model davranışı sonuçları değerlendirme kapsamı dışında. Yeni model koşumları kendi ayar ve kanıtlarıyla belgelenir.

## GPT-6.2 Sol / xhigh tekrarı

Taşınabilir Codex++ `v2.9.3` ve bağımsız Codex `0.174.0` ile üç koşumun **6/6** görevi ürün kaydı, doğru çıktı ve native oturum kimliğiyle doğrulandı. Her işçi turunun modeli `gpt-6.2-sol` ve effort'u `xhigh`.

| Koşum | Süre | Native tur örtüşmesi | Validation ve pricing teslim gecikmeleri |
|---|---:|---:|---:|
| Normal CLI, tek slot | 160,875 sn | 0 sn | 67,113 / 73,996 sn |
| Eklentiler kapalı, tek slot | 13,703 sn | 0 sn | 0,577 / 0,678 sn |
| Eklentiler kapalı, iki slot | 5,265 sn | 1,737 sn | 0,432 / 0,653 sn |

Normal kolda altı Git HTTPS süreci gözlendi. İki eklentisiz kolda bu süreçler görünmedi. Yerel eklenti yapılandırmasının bu görevlerde teslim gecikmesine etkisi yeniden gözlendi. Tek örnekli slot karşılaştırması ve süreç örneklemesi genel hız ya da kesin boru kapanışı atfı için yetersiz. [Mutabakat](kanit/xhigh-2026-12-05/summary.json) · [Normal koşum](kanit/xhigh-2026-12-05/normal-audit.json) · [İki slot](kanit/xhigh-2026-12-05/two-audit.json)

## Tarihsel koşumlar

3 Aralık 2026 · Codex++ `v2.9.3`, `4e3bbd2` · Windows x64 · bağımsız Codex CLI `0.163.0` · `gpt-6.1-sol / high`

Taşınabilir paketin gerçek `stdio` MCP yüzeyi, var olan Codex oturum açma durumunu kullanarak iki ayrı CLI işi yürüttü. Codex++ durumu ve Git çalışma dizinleri geçici test klasöründeydi. Paket ZIP'i daha önce sabitlenen SHA-256 ile eşleşti. Ölçüm istemcisi `delegate_task` ve `get_task` çağrılarını doğrudan gönderdi. Ürün kullanan ayrı bir ana model çalıştırılmadığından aşağıdaki tüketim yalnızca delegasyon işçilerine ait. Tarihsel sentetik süreç kanıtı ve yayımlanan paket kaydı ayrıca erişilebilir. [Kaynak röntgeni](RONTGEN-SONUC-2026-12-03.md) · [Oluşan native koşum izi](kanit/live-cli-initial-2026-12-03.json) · [Koşum kodu](kanit/live_cli.py)

## Profil kapasitesi ve ürün kabulü

Validation için `2`, pricing için `65` beklendi. Kontrol değerleri modelden bağımsız hesaplandı. `completed` için ürünün task kaydı, doğru dönen değer ve eşleşen native oturum kimliği birlikte doğrulandı. İş sırası, model ve ortam iki kolda aynıydı. Etkili `high` effort, bağımsız CLI'nın mevcut ayarından geldi ve native turn kayıtlarında doğrulandı.

| Gözlem | Tek slot, ilk deneme | İki slot |
|---|---:|---:|
| Başlangıç durumu | Validation `running`, pricing `queued` | İkisi de `running` |
| Native tur örtüşmesi | 0 sn | 7,488 sn |
| Kayıtlı native yanıt | 2 | 2 |
| Girdi ve çıktı, cache hariç | 65.837 | 65.834 |
| Ürün kabulü | 1/2 | 2/2 |
| Koşum süresi | 100,359 sn; deadline | 76,703 sn |

Tek slotlu ilk denemede pricing model turu tamamlandı. Ölçüm istemcisi 100 saniyelik sınırına geldiğinde görev hâlâ `running` idi ve ürün `cancelled` kaydetti. Model yanıtı ve token kaydı mevcut olsa da ürün teslimi oluşmadığından ikinci görev dış kabul sayısına girmedi. Bu denemenin harcaması ilk kolonun toplamına dahildir. [Bağımsız doğrulayıcı](kanit/audit_live_cli.py) · [Terminal SQLite ve native yanıt mutabakatı](kanit/live-cli-initial-2026-12-03.json)

## Native bitiş ile ürün makbuzu arasındaki süre

İki slotta gerçek model turları 7,613 ve 8,748 saniye sürdü. Native `task_complete` ile ürün kaydının `completed` son güncellemesi arasında sırasıyla **65,175** ve **43,376 saniye** vardı. İlk tek slot validation görevinde fark **45,567 saniye**. Bunlar yalnızca bekleme veya sağlayıcı süresi olarak yorumlanamaz. Pinned yürütücü, normal çıkışta child işlem durumuyla stdout ve stderr kapanışını bekler. Gecikmenin hangi parçasının CLI sonrası işlemlerden, boru kapanışından veya başka bir yerel adımdan geldiği mevcut olaylarla ayrıştırılamıyor. [Yürütücü kaynak kodu](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/agent_collaboration/executor.rs) · [Koşum olayları](kanit/live-cli-initial-2026-12-03.json)

## İkinci tur ve kapanış

İkinci tek slot denemesinde yalnızca gözlem üst sınırı 100 saniyeden 155 saniyeye çıkarıldı. Validation tamamlandığında sıradaki pricing başladı. İkisi de bağımsız kabulü geçti ve native tur örtüşmesi 0 saniye kaldı. Toplam süre **129,719 saniye**. İlk iki slot örneği **76,703 saniye** sürmüştü. **53,016 saniyelik gözlenen fark**, bu iki örneğe ait. Model turundan ürün terminal kaydına gecikmeler tek slot tekrarında da **61,743 ve 46,273 saniye** olarak görüldü. [Tek slot tekrarının ölçümü](kanit/live-cli-serial-retry-2026-12-03.json)

Tek slot tekrarında **65.827 ham toplam**, **31.616 cache girdisi** ve **34.211 cache dışı girdi + çıktı** kaydedildi. İki slot örneğinde cache sıfırdı. Dolayısıyla iki koşum arasındaki tüketim farkı slot sayısının etkisini tek başına ölçmüyor. Gerçek CLI çalıştırma, profil sınırı, ayrı terminal session, iki sonuç ve iptal doğrulandı. **Güçlü taraf**, aynı profilin kapasitesini gerçek atamaya uygulama ve iki terminal işi ayrı session kimlikleriyle geri verme. **Gözlenen zayıflık**, model tamamlanınca ürün terminal kaydının hemen oluşmaması. Bu fark takip eden işi geciktirebildi ve sınırlı gözlem penceresinde tamamlanmış model yanıtının ürün teslimi iptal edildi. Canlı çalışan süreç sahibinin kaybı ve lease'i, daha önceki kontrollü EOF ve sentetik süreç testlerinin sınırında kalıyor. [Sahiplik karşı kontrolü](RONTGEN-SONUC-2026-12-03.md#iki-turlu-şüpheci-denetim)


## 5 Aralık 2026 teslim gecikmesi tekrarı

Aynı iki kısa görev `v2.9.3`, tek slot ve gerçek `gpt-6.1-sol / high` ile iki kez çalıştı. Dört görevin tamamında ürün sonucu, bağımsız hesap ve native oturum kimliği eşleşti. İkinci koşum Codex'i yalnızca `--disable plugins` ekleyen geçici bir başlatıcıyla açtı. Windows süreç ağacı yaklaşık 250 ms aralıkla örneklendi.

| Koşum | Toplam | Validation native bitişinden ürüne | Pricing native bitişinden ürüne |
|---|---:|---:|---:|
| Normal CLI profili | 76,640 sn | 32,645 sn | 24,807 sn |
| Bu koşuma özel eklentiler kapalı | 17,922 sn | 1,037 sn | 0,981 sn |

Normal profilde Codex CLI süreçleri native yanıt bitişinden yaklaşık iki saniye sonra kayboldu. Bunların başlattığı Git süreç zincirleri, `git-remote-https.exe` dahil, ürünün teslim kaydına yakın zamana kadar yaşadı. Eklentiler kapalıyken bu HTTPS Git süreçleri görülmedi. Gözlem bu makinede eklenti işlemlerinin teslim gecikmesine katıldığını gösteriyor. Hangi eklentinin ve hangi süreç veya boru kapanış olayının son beklemeyi belirlediği ölçülmedi. [Normal teslim](kanit/tekrar-2026-12-05/cxp-audit.json) · [Eklentiler kapalı teslim](kanit/tekrar-2026-12-05/cxp-no-plugins-audit.json) · [Normal süreç izi](kanit/tekrar-2026-12-05/cxp-process-trace.json) · [Kontrol süreç izi](kanit/tekrar-2026-12-05/cxp-no-plugins-process-trace.json) · [Çalıştırıcı](kanit/tekrar-2026-12-05/cxp_retest.py)

### Windows alt sürecinde çıktı borusu kontrolü

Sabit Codex++ Windows paketi, iki kontrollü CLI koşumunda da aynı terminal olaylarını ve `2` sonucunu aldı. Alt süreç `CreateProcess` ile handle devralmadan açılınca Codex++ ana CLI bitişinden **0,074 s** sonra teslim etti. Alt süreç terminal borularını devralınca teslim **4,347 s** sonra, alt süreç bittikten sonra geldi. Ürün executor’ü ana sürecin çıkışıyla birlikte hem stdout hem stderr sonunu bekliyor. İlk `.NET ProcessStartInfo` karşılaştırması handle devrini tek başına ayıramadı ve iki kolda da bekledi. `CreateProcess` kontrolü devri doğrudan ayırdı. Canlı eklenti koşumunda hangi eklentinin belirli boruyu tuttuğu ölçülmedi. [Handle devri kontrolü](kanit/tekrar-2026-12-05/cxp-pipe-inheritance.json) · [İlk karşılaştırma](kanit/tekrar-2026-12-05/cxp-pipe-control.json) · [Windows fikstürü](kanit/tekrar-2026-12-05/CodexPlusPipeInheritance.cs) · [Executor kapanış koşulu](https://github.com/BigPizzaV3/CodexPlusPlus/blob/4e3bbd207f9ab483e23d79f42876a99853daaac0/crates/codex-plus-core/src/agent_collaboration/executor.rs#L722-L746)

### Codex başlangıcındaki Git marketplace istekleri

Codex App Server `0.174.0`, aynı Windows profilinde varsayılan eklentilerle ve eklentiler kapalı olarak açıldı. İki kolda da native konuşma açıldı ve model turu gönderilmedi. Varsayılan kolda Git Trace2, `plugin/list` çağrısından önce `feder-cr` ile `rea` marketplace’lerine iki `ls-remote` ve `rea` için bir `clone` kaydetti. Eklentiler kapalı kolda iki marketplace’e ait ağ Git komutu oluşmadı. İlk varsayılan kolun test dizini temizliğinde `server.stderr` için `WinError 32` alındı. Git izi bu hatadan önce kayıtlandı ve ayrı kapalı kol tamamlandı. Bu kontrol ağ Git işinin model çağrısından önce başlayabildiğini ve iki marketplace’i tanımlıyor. Önceki canlı Codex++ görevinde hangi komutun hangi çıktı borusunu ne kadar tuttuğu ayrı bir kayıt gerektiriyor. [Normal Git izi](kanit/xhigh-2026-12-05/marketplace-trace.json) · [Eklentiler kapalı Git izi](kanit/xhigh-2026-12-05/marketplace-trace-disabled.json) · [İzleyici](kanit/xhigh-2026-12-05/cxp_marketplace_trace.py)
