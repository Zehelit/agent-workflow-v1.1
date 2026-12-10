# Birinci tur · Çalışma zamanı, kota ve otomatik devam

29 Kasım 2026. İncelenen kurulumun manifest SHA-256 değeri `59b2ef20b460992b412ba6c06257feb5624a0ec8db0806ec1d11db47a4bcbc25`. Aşağıdaki satırlar bu [kurulu pakete](C:/Users/Doruk/.codex/workflow-releases/agent-workflow-v1-1/packages/59b2ef20b460992b412ba6c06257feb5624a0ec8db0806ec1d11db47a4bcbc25/agent-workflow-v1-1) aittir.

## Kaynak ve yöntem

Üç yürütülebilir betiğin, özel rolün beş metin/ayar dosyasının, iki kullanım referansının, ayrıca çapraz kontrol için kullanılan `scripts/workflow.py`, `scripts/coordination.py` ve `references/operations.md` dosyalarının SHA-256 değerleri kurulu manifest ile eşleşti. Gerçek `Runtime.verify_files()` 44 bağımlılık ve toplam 467.279 bayt üzerinde başarılı oldu. Üç ana işlev dosyasının özetleri şöyledir.

| Dosya | SHA-256 | Python AST sayımı |
|---|---|---|
| `scripts/candidate.py` | `1f2b3595f6c30979f4edb52451356a426030d89c7c6e63a16209372023cc9c12` | 2 sınıf, iç tanımlar dahil 38 işlev |
| `private/limit-watcher/scripts/monitor.py` | `7743afd9ef7fda942b88a3b9d4e02c86e1ee2d43587f0c0f0b840897da6471eb` | Yerel Windows yapı sınıfları dahil 7 sınıf, 46 işlev |
| `scripts/account_wake.py` | `df1a936f49478f57da7ef6aebd445dd5e60f5cbfc52be47d60aacf6bc46f4a12` | 3 sınıf, 41 işlev |

Bellek içi kontroller kurulu işlevleri `python -I -B` ile çağırdı. Dosya yazımı, saat, RPC ve süreç bağımlılıkları gerektikçe bellek içi karşılıklarla değiştirildi. Veri noktaları sentetiktir. Canlı watcher, hesap geçişi, otomatik tur, Goal değişikliği veya gerçek çocuk ajan sevki bu çalışmada denenmedi.

## İşlevlerin sorumlulukları

| Kaynak ve satırlar | Fiilî iş |
|---|---|
| `candidate.py:22–164` | JSON anahtar tekrarlarını ve yol bağlarını denetler, dış manifest özetini doğrular, paket dosyalarının envanterini ve içeriklerini karşılaştırır. Proje, paket ve run kimliklerini bağlar. Çekirdeğe rol kataloğunu ve kota istisnası sağlayıcısını geçirir. |
| `candidate.py:165–240` | Kurulu dosyaları tanımlar, Windows izinlerini aşama dizininde hazırlar, kopyaları doğrular, eski ve yeni dizinleri yeniden adlandırarak değiştirir. Geri yükleme de başarısız olursa eski kopyayı korur. |
| `candidate.py:243–406` | Özel izleyiciyi entegre yürütür, başlatılan örneğin sağlığını ve kapanış kimliğini kontrol eder. İş/kurtarma ayrımını, yenileme zamanını, etkin kota istisnasını ve kayıtlı duruş nedenini hesaplar. |
| `candidate.py:408–569` | Duruş nedeni, kontrol noktası, gözlenen işçi ve sonraki kontrolü raporlar. Yaşam döngüsünü kilitler. İlk başlatma niyetini kaydeder, önceki başarısız girişimin harici özetiyle tekrar denetimi ve koşullu geri alma gerçekleştirir. |
| `candidate.py:571–758` | Doğrudan komutlar, aktivasyon, devam, koordinasyon topluları, kurulum ve tanı girişlerini yönlendirir. Yetki, izleyici ve çekirdek durumu arasındaki çağrı sırası bu katmanda belirlenir. |
| `monitor.py:17–219` | Sonlu sayı ve şema denetimleri, Windows paylaşım izinleriyle okuma, değiştirme sırasında ACL koruma, sınırlı yeniden deneme, PID ve başlangıç kimliği, iki kota penceresinin alan seçimi. |
| `monitor.py:222–325` | Windows'ta askıda başlattığı süreci Job Object'e bağlayıp devam ettirir. Başarılı ilk gözlemden sonra işi ayırır, başlatma hatasında sahip olunan süreci kapatır. Linux'ta süreç grubu kullanır. |
| `monitor.py:328–505` | Makbuz kaynağı, zaman, kota sepeti, pencere süresi, run ve epoch denetimleri. Aynı son makbuzun eşdeğer yayını etkisizdir. Sınırlı politika istisnasını ve süreli kontrol kaydını doğrular. Çizelge işlevini özeti doğrulanan çekirdekten yükler. |
| `monitor.py:508–684` | Uyarlanabilir süre, tekrar okuma, en fazla iki yerel ölçüm girişimi, kalıcı SAVE kararı, son 20 yapılandırılmış hata, kaynak değişikliği takibi, gerçekten engelleyen pencereler ve epoch geçişindeki kurtarma dayanağı. |
| `monitor.py:685–905` | Sağlık dosyası, son yaşam işareti, PID'nin yeniden kullanımı, epoch, süreli çalışma izni ve örnek tazeliğini birleştirir. İşçi yaşam işareti ve ölçüm döngülerini yürütür, kapanış nedenini yazar, kendi işaretini kaldırır. |
| `monitor.py:907–1161` | Yeni epoch/yenileme/istisna politikası, reset ve kaynak ön kontrolü. `start`, `stop`, `renew`, `status`, `ingest`, `once`, iç `run` dalları ile başlatıcı kilidi, OS süreç sahipliği ve hata raporlaması. |
| `account_wake.py:23–155` | Mevcut App Server soketine bağlanan proxy ile JSON RPC taşır, bildirimleri ve çağrı yanıtlarını ayırır. ChatGPT hesabının yerel özetini ve iki kota penceresini okur, belirli duruş bildirimlerini ayırt eder. |
| `account_wake.py:158–320` | Seçimi thread, Goal, oluşturma zamanı, amaç özeti, run ve paketle ilişkilendirir. Açma/kapatma, dinleyici kimliği ve tazeliği, yerel hook, kayıtlı duruş anahtarı, hesap ve kota politikasını denetler. |
| `account_wake.py:322–497` | Kontrol noktası doğrulanmış duruşu ve ilk hesabı gözleyerek beklemeyi kurar. Kota yenilenince veya uygun hesap değişince aynı sohbet için tek uyandırma turu talep eder. Devam anında Goal, hesap, tur, kota ve kontrol noktası tekrar doğrulanır. |
| `account_wake.py:500–656` | Dinleyiciyi seçime bağlar, 15 saniyelik bağlantı ve değerlendirme denetimleri yapar, önceki bağlantı başarıyla kurulmuşsa belirli kopmalarda aynı sokete yeniden bağlanır. CLI, hook yapılandırması ve isteğe bağlı arka plan başlatmayı sunar. |

Özel rolün `role.json:4–14` ayarı `gpt-6.1-terra/medium` ve izin verilen tek efor `medium` olarak doğrulandı. `workflow.py:516–528` bu koşulu zorunlu tutuyor, rol yönergesini, beceriyi ve hafızayı birlikte yüklüyor. `private/limit-watcher/agents/openai.yaml:1–5` örtük çağrıyı kapatıyor. `limit_watcher.md:1–3`, `MEMORY.md:1–5` ve `SKILL.md:6–14` yalnız hazırlanmış görevdeki belirsiz kanıtın incelenmesini, kurtarma kararının ana ajanda kalmasını istiyor. `role.json:16–50` iki pencereyi, %20 duruşu, %25 kontrol noktasını, 120 saniye kurtarma payını, 300 saniye azami makbuz yaşını ve 600 saniye çalışma iznini tarif ediyor. Hesabı değiştirip native Goal durumunu değiştiren bir çağrı incelenen otomatik devam betiğinde görülmedi.

## Bulgular

### 1. İş çağrısı, son yenileme sonucundaki duruşu uygulamadan ilerleyebiliyor

**Öncelik yüksek · İşlev davranışı bellek içinde doğrulandı.** `candidate.py:334–341` ilk `status` sağlıklıysa `renew` çağırıyor ve ikinci çağrının sonucunu kontrol etmeden döndürüyor. `execute_workflow_command` ardından çekirdeği çağırıyor (`586–590`). Koordinasyon için aynı karar toplunun başında bir kez alınıyor (`727–734`). Arada kota eşiğinin aşılması veya makbuzun zamanının dolması mümkün. Bellekte sırasıyla sağlıklı `CONTINUE` ve `SAVE_AND_STOP` veren iki izleyici cevabıyla gerçek `renew_for_work(...,'prepare')` istisna vermeden `SAVE_AND_STOP` döndürdü.

Ayrıca yeni makbuz yayımlanması ile değerlendirilmesi farklı olaylar. `monitor.py:751–779` sağlık için son değerlendirmeyi kullanıyor, en son yayımlanmış makbuzun zamanıyla eşleşme aramıyor. `monitor.py:874–882` işçi döngüsünde yayını sonradan görüyor. `--usage-input` içeren iş/koordinasyon çağrısında önceki, henüz süresi dolmamış sağlıklı örnek yeterli olabiliyor. Aktivasyonda `candidate.py:265–266,289–296` beklenen zamanı karşılaştırıyor. `references/operations.md:40` ana ajana aynı zaman kontrolünü öneriyor. Çekirdeğin ayrı `usage` kapısı geçerli kaldığında ikinci savunma sağlar (`workflow.py:1519–1546`). Gerçek bir ajan sevki gözlenmedi. Düzeltme ölçütü, iş komutundan hemen önce dönen kararın ve o çağrıda sağlanan makbuzun değerlendirme zamanının doğrulanmasıdır.

### 2. Açıkça reddedilen uyandırma isteği de süresiz gönderilmiş sayılıyor

**Öncelik yüksek · Bellek içi RPC ile doğrulandı.** `account_wake.py:415–433` istekten önce claim yazar, `turn_id` alanını yalnız başarılı cevapta ekler. Açık RPC reddi `103–106` ve `539–544` üzerinden rapora çevrilir. Sonraki `evaluate` herhangi bir `dispatch` kaydı bulunca erken döner (`356–357`), `recover` ise `turn_id` ve 300 saniyeden genç claim ister (`439–444`). Sahte sunucunun geçersiz parametre cevabı `-32602` sonrasında kayıtta yalnız `account, claim, claimed_at` kaldı. Aynı beklemeyi değerlendiren gerçek işlev `held_or_already_dispatched` döndürdü.

Yanıt kaybında ikinci bir tur açmamak açık bir tasarım kararıdır (`554–555`, `references/operations.md:72`). Açık ret, durumu bilinmeyen gönderim ve doğrulanmış tur için ayrı kayıt gerekir. Ret çözülünce aynı bekleme için güvenli yeniden deneme veya kullanıcıya uygulanabilir bir uzlaştırma adımı bildirilmelidir.

### 3. Kısa süreli kilit çakışması seçili dinleyiciyi sonlandırabiliyor

**Öncelik yüksek · Kaynak dallarından doğrulandı.** Dinleyici asıl hesabı kaydetme, yetki iptali, kaydı kurma ve gönderimde aynı yaşam döngüsü kilidini kullanır (`account_wake.py:330,352,378,397`). Kilit doluysa `candidate.py:485–499` beklemeden `CandidateError` üretir. Dinleyici değerlendirmede sadece `RpcRefused`, dış döngüde bağlantı ve zaman aşımı hatalarını yakalar (`account_wake.py:538–556`). Örneğin yönetim `status` işlemi de aynı kilidi tutar (`238–245`). Çakışma CLI seviyesine ulaşır, süreç kod 2 ile çıkar (`650–652`). Yönetim üzerinden başlatılmış dinleyicinin stdout ve stderr'i kapalıdır (`576–580`).

Seçim dosyası korunur. Sonraki yönetim sorgusu dinleyicinin kapanmış olduğunu gösterebilir, kullanıcı `on` ile geri başlatabilir (`218–231,619–623`). Bağlantı kopmasındaki yeniden bağlanma dalı kilit çakışmasına uygulanmaz. Geçici meşguliyet ile dosya/kimlik hatasını farklı ele almak ve son çıkış nedenini göstermek bu durumu düzeltir.

### 4. Manuel izleyiciyi durdurduktan sonra aynı epoch yeniden etkinleşebiliyor

**Öncelik orta · Kontrol geçişi bellek içinde doğrulandı.** `monitor.py:1049–1055` manuel duruşta `active=False, expiresAt=0` yazar. Kayıtlı kota SAVE'i yoksa `configure` aynı run'ın önceki kontrolünü kabul eder ve `active=True, expiresAt=now+600` atar (`947–969`). Bellekte durmuş kontrol, açık devam veya yeni epoch olmadan aynı epoch ile 600 saniyelik izne geçti. Mevcut makbuz hâlâ geçerliyse `start` sonraki ölçüm ön kontrolünü de geçebilir (`1093–1100`). `references/operations.md:9` durmuş run için kabul edilmiş devam/yeni epoch tarif ediyor.

Kayıtlı SAVE bu basit yoldan kaldırılamaz (`monitor.py:656–681,953–954`). Bu davranış yalnız manuel izleyicinin yaşam döngüsüyle ilgilidir, bir workflow'u veya native Goal'u aktifleştirmez. Geçici bakım duruşu sonrasında aynı epoch'ta yeniden başlatma amaçlanıyorsa belge iki duruş türünü ayırmalı; kullanıcı duruşu için yeni yetki isteniyorsa kontrol kaydı bunu zorunlu tutmalıdır.

### 5. Hedef run kimliği ilk başlatmada süreç öncesi denetimden sonra karşılaştırılıyor

**Öncelik orta · Kaynak sırası doğrulandı.** `candidate.py:326–331,620` ön kontrolde `engine.apply` çalıştırıyor. `workflow.py:1414–1436,1441–1475` yükün kendi içindeki yetki/Goal/run tutarlılığını denetliyor. CLI ile seçilmiş run kimliği ile yükteki run kimliği arasındaki denetim ise `engine.execute` içinde (`workflow.py:1373–1378`). `candidate.py:648–658` önce izleyiciyi başlatıp sağlığa kavuşturur, sonra `engine.execute` çağırır. Kullanıcı yanlış run'a ait, kendi içinde tutarlı bir aktivasyon girdisi seçerse bu hata gereksiz işçi başlatma girişiminden sonra yakalanabilir.

Çekirdek aktivasyonu reddeder; hata yolu izleyiciyi doğrulayarak durdurmaya çalışır (`candidate.py:664–673`). Sorun, `references/native-usage.md:26` içindeki süreç öncesi yetki denetiminin bu karşılaştırmayı içermemesidir. Aynı kimlik kontrolünün ön kontrol ve commit tarafından paylaşılması ölçülebilir düzeltmedir.

### 6. Çekirdek commit'inden sonraki sağlık hatası aktif durum ve durmuş izleyici bırakabiliyor

**Öncelik orta · Kaynak sırası doğrulandı.** `workflow.py:1391–1401` çekirdek sonucunu diske yazar. Sonraki izleyici sağlık kontrolü başarısız olursa `candidate.py:655–672` izleyiciyi durdurur. İlk aktivasyonun geri alma işlevi eski durum özeti değişmişse geri döner (`556–568`). Yeniden deneme aynı eski durum özetini ister (`519–533`). Telemetri telafisi de yalnız mevcut durum `halted` ise uygulanır (`466–481`). Bunun sonucunda komut başarısız raporlanırken çalışma kaydı `active` kalabilir. İlk girişimde üretilen tekrar pini, başarılı bir çekirdek commit'ini geri almaz.

Eksik sağlık yeni işler için ayrıca denetlenir (`334–341`). `references/operations.md:27–38` belirsiz işlemde manuel uzlaştırmayı zaten istiyor. Beklenen iyileştirme, commit'ten önce ve sonra oluşan hataları ayıran kayıt, doğru sonraki komut ve gerektiğinde doğrulanmış bir yeniden bağlanma yoludur.

### 7. Geçmiş reset zamanı kabul edilen ölçüm, duruşu kurtarılabilir kota beklemesine çevirmeyebiliyor

**Öncelik orta · Karar ve bekleme sonucu bellek içinde doğrulandı.** `monitor.py:207–218` bir pencerenin reset zamanı için pozitif sonlu sayı arıyor. `workflow.py:532–555` eşik kararında bu tarihin gözlemden sonra olmasını gerektirmiyor. Buna karşılık `monitor.py:624–642` seçili pencerelerden herhangi birinde reset zamanı gözlemden sonraya düşmezse boş engel kümesi döndürüyor. Sentetik deneyde gözlem zamanı 100, beş saatlik pencerenin kullanımı %85 ve reset zamanı 80, haftalık pencerenin kullanımı %30 ve reset zamanı 180 idi. Gerçek işlevler sırayla `SAVE_AND_STOP`, `usage_threshold`, boş bekleme kümesi verdi. `candidate.py:394–405,615–618` bu durumda `resource_wait` üretmez.

Gerçek sağlayıcının böyle bir değer döndürdüğü gözlenmedi. Özellikle güncelleme sınırında bu veriyle karşılaşılırsa doğrulanmamış reseti kota bitişi olarak sunmamak koruyucudur. Sorun, zaman tutarsızlığının ilk ölçümde sınıflandırılmaması ve sonra açıklamasız kaybolmasıdır.

### 8. Dinleyici ve izleyici aynı kota sepetini farklı kabul ediyor

**Öncelik orta · İki doğrulayıcının farkı bellek içinde doğrulandı.** `account_wake.py:128–142` açık `limitId: null` değerini kabul ediyor, harita biçiminde olmayan bir `rateLimitsByLimitId` için de düz `rateLimits` alanına geçebiliyor. `monitor.py:353–362` açık null sepet kimliğini reddediyor ve null olmayan hatalı çoklu sepet yapısından geri düşmüyor. İki geçerli süreli sentetik örnekte, açık null sepet kimliğini `usage_windows` kabul etti; aynı veriyi `normalize_usage` `usage_bucket_missing` ile reddetti. Dinleyicinin politika kontrolü önceden ayrılmış pencereleri doğrudan kullanıyor (`account_wake.py:310–320`).

App Server ve host aracının fiilî yanıtlarının aynı şekli taşıması garanti edilmediğinden saha sıklığı bilinmiyor. Ortak doğrulayıcı veya açıkça ayrılmış kaynak şemaları, geçersiz girdinin uyandırma talebine kadar gitmesini engeller.

### 9. Bozuk son ölçüm, iş durdurma komutunun çekirdeğe ulaşmasını engelleyebiliyor

**Öncelik orta · Kaynak dallarından doğrulandı.** Aktif durumdaki `workflow stop` da `renew_for_work` üzerinden önce izleyici durumunu okur (`candidate.py:316–341,584–590`). Bozuk `health.json` için `monitor.py:717–738,780–787` tanımlı bir `unknown/HOLD` sonucuna geçer. Buna karşılık okunamayan `latest.json` veya geçersiz SAVE kaydı `656–675,751–758` aşamasında hata üretebilir. `monitor.py:1140–1157` hata koduyla döner, `candidate.py:255–262` istisna üretir. Böylece kurtarma komutları listesinde bulunan yerel `stop`, `engine.execute` aşamasına ulaşmayabilir. `references/operations.md:140` sağlıksız izleyicide duruşu kullanılabilir olarak anlatıyor.

Normal atomik yayın (`monitor.py:60–104`) parçalı dosya ihtimalini azaltır. Bu bulgu genel bir yerel dosya bozulması durumunda kullanıcı duruşunun kalıcı çalışma durumuna işlenmesiyle ilgilidir. Kota kanıtı okunamıyorsa yeni işi reddederken duruş niyetini ayrı kaydedebilmek düzeltme ölçütüdür.

## Doğrulanan korumalar ve işletim sınırları

- **Taze ölçüm yeni bir host çağrısı gerektirir.** `references/native-usage.md:5,24–36` ile `monitor.py:334–421,508–565` uyumludur. İşçi mevcut makbuzu yeniden okuyabilir. Bu işlem sağlayıcı verisinin zamanını ileri taşımaz. İki deneme de yerel doğrulama/okumadır. Süresi dolmuş veya gelecek tarihli makbuz reddedilir, süre sonu teknik kurtarma ile gerçek kota duruşu farklı dayanaklar ister.
- **Kaynak kimliği beyana dayanır.** `references/native-usage.md:32` bunu açıklar. `monitor.py:376–389` yalnız son saklanan yayına karşı tam eşitlik, kaynak kimliğinin farklılığı ve ileri zaman kontrolü yapar. Kod tüm tarihsel kaynak kimliklerini tutan bir defter sunmuyor. Harici sağlayıcı imzası veya sınırsız tekrar önleme garantisi çıkarılamaz.
- **Kimlik ve duruş kararı ayrı doğrulanıyor.** `monitor.py:165–204,717–779` PID başlangıç kimliği, worker token, run, epoch, yaşam işareti ve çalışma iznini denetliyor. `candidate.py:301–313` eşleşen veya belirsiz işçi varken doğrulanmış kapanış bildirmiyor. `monitor.py:612–682` kaydedilmiş SAVE'i sonraki epoch'ta tarih ve kurtarma dayanağıyla ilişkilendiriyor. Kapanış rutinindeki işaret kaldırma kendi token'ına bağlı (`891–894`).
- **Otomatik devam sınırlı.** `references/account-wake-controls.md:3–13`, `references/operations.md:68–73` ve `account_wake.py:238–268,322–393,436–496` birlikte okunduğunda özgün hesabın, duruş beklemesinin ve artık aktif/boşta bulunan sohbetin doğrulanması gerekiyor. Dinleyici ilk kez **resetten veya hesap değişiminden sonra** geçerli bir duruş kaydı kurmaya çalışırsa `367–387` eski pencere değerleriyle eşleşme isteyerek bekleyebilir. Bu davranış bilerek temkinlidir. Etkin seçim tek başına, otomatik kurtarmanın kurulduğunu göstermez.
- **İşçi ve isteğe bağlı dinleyicinin süreç sözleşmeleri farklı.** `monitor.py:222–325,1093–1135` başlatıcı sahipliği ve ilk yaşam işaretini denetliyor. `account_wake.py:41–65,560–589` ayrı bir proxy istemcisi ve dinleyici süreci açıyor. Dinleyici kapanırken proxy sonlandırılıyor. Paket kodu yeni bir model oturumu açmadan var olan App Server soketine bağlanmak üzere yazılmıştır.
- **Bütünlük denetiminin bir maliyeti var.** `candidate.py:78–101,103–118,140–156` ve `monitor.py:568–574,597–601,987–994` aynı komut içinde birden fazla tam doğrulama yapabilir. Bu makinede beş ardışık salt okunur tam tarama 24,6 / 23,8 / 23,9 / 24,6 / 24,7 ms sürdü. Bu yalnız 44 paket dosyasının ısınmış yerel taramasıdır. Uçtan uca iş başlatma süresini, ağ süresini veya başka makineleri ölçmez. Bir saniyelik yaşam işareti her defasında tüm paketi taramıyor.
- **Gerçek ortamda kalan doğrulama.** Windows PID/Job Object sahipliği, gerçek native kota makbuzu, gönderilen recovery turunun host tarafından kabulü ve hesap değişiminden sonra aynı çalışmanın başarılı devamı bu birinci turda uçtan uca ölçülmedi. Yukarıdaki bulgularda kaynak gözlemleri, bellek içi sonuçlar ve bunlardan çıkarılan koşullu etkiler ayrı belirtilmiştir.
