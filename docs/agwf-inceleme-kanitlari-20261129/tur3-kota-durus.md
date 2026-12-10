# Üçüncü tur · Kota, duruş ve dinleyici bulgularının bağımsız kontrolü

**Paket** `59b2ef20b460992b412ba6c06257feb5624a0ec8db0806ec1d11db47a4bcbc25`. Kaynak yolları bu pin ile kurulu `agent-workflow-v1-1` dizinine göredir. `candidate.py` ve `account_wake.py` dosyaları `scripts/`, `monitor.py` dosyası `private/limit-watcher/scripts/` altındadır. Üç betiğin baytları dış pindeki manifestle eşleşti.

İlk turun çalışma zamanı raporu, ikinci turun test betiği ve kaydedilmiş JSON sonucu ayrı olarak incelendi. İkinci turda gerçek Windows alt süreçleriyle çalışan denemeler bu turda yeniden başlatılmadı. Aşağıdaki ek kontroller Python ile bellek içinde veya geçici dizinde yapıldı. Hiçbir canlı proje, süreç, hesap, Goal, App Server ya da gerçek kota üzerinde işlem yapılmadı. Sentetik sağlık cevabı, gerçek işletim sistemi olayı ve kaynaktan çıkarılan sonuç ayrı belirtilmiştir.

## İddialara ilişkin kararlar

### 1. Yenileme kararı ve örneğin yayımlanma zamanı

**İki ayrı olayın kanıt düzeyi farklı.** `candidate.py:334–341` ilk durum sağlıksızsa normal işi reddediyor. İlk durum sağlıklıysa ikinci `renew` cevabını doğrudan döndürüyor. Doğrudan iş komutunda bunun ardından `engine.execute` geliyor. Koordinasyonda denetim toplu çağrının başında yapılıyor (`candidate.py:584–590,719–735`). `monitor.py:1079–1092` bu ikinci çağrının kaydedilmiş SAVE'i döndürebildiğini gösteriyor.

- Kurulu `renew_for_work` ile üç bağımsız sonuç elde edildi. İlk okuma SAVE olunca `prepare` reddedildi. Aynı okumayla `stop` kurtarma komutu olarak devam edebildi. İlk okuma sağlıklı, ikinci okuma SAVE olarak kontrollü verildiğinde `prepare` için işlev istisna üretmeden SAVE döndürdü. İkinci sonucun uygulanmaması doğrulandı. Gerçek eşik geçişinde native görev sevk edildiği ölçülmedi.
- Yeni bir makbuzun diske yazılması ve işçinin onu değerlendirmesi ayrı aşamalardır (`monitor.py:751–779,874–882`). İkinci turun dört gerçek yerel yenilemesinin **birinde**, yeni makbuz için dönen ilk sağlıklı cevabın örnek zamanı önceki makbuza aitti. Sonraki watcher okuması verilen yeni makbuzun zamanına ulaştı. Dört makbuzun da kullanım yüzdesi aynıydı. Bu gözlem yanlış zamanda sağlıklı cevap dönebildiğini gösterir. Kota kararının değiştiğini, duruşun atlandığını veya saha olasılığının %25 olduğunu göstermez. Kaynak: `tur2-calisma-zamani.py:130–147`, `tur2-calisma-zamani.json → workflow.refreshes`.
- İlk gözlemde bilinen SAVE için engel etkindir. İkinci turun eşik örneği %85 kullanımdan sonra watcher çıkışını, yeni görev reddini, duruşu, snapshot'ı ve doğrulanmış halt'ı gözledi. İlk aktivasyon ayrıca verilen makbuzla ilk örnek zamanının eşleşmesini bekler (`candidate.py:265–296`). Çekirdek dispatch öncesinde etkinlik, Goal, kullanım ve belirsiz görevleri de denetler (`workflow.py:1126–1136,1635–1665`). Bu ikinci denetim daha önce saklanan çekirdek ölçümünü kullanır.

### 2. Geçici yaşam döngüsü kilidi ve seçili dinleyici

**Dinleyicinin ilgili dalında kullanılabilirlik sorunu var.** `candidate.py:485–499` kilidi münhasır açar, meşgulse hemen `CandidateError` yükseltir ve yalnız kendi sahiplik kaydıyla eşleşen kilidi kaldırır. Bu turdaki geçici dizin kontrolünde birinci sahip çalışırken ikinci giriş reddedildi. Sahip kilidi bırakınca sonraki giriş başarılı oldu. Kalıcı kilit kaçağı gözlenmedi.

`account_wake.py:330,352,378,397,501` belirli geçişlerde bu kilidi kullanır. `listen` değerlendirmede `RpcRefused`, bağlantı döngüsünde `ConnectionError/TimeoutError` yakalar. `CandidateError` üst CLI sınırına ulaşır ve 2 çıkışına çevrilir (`538–556,640–652`). İkinci tur bu hata türünü değerlendirme noktasında verip dinleyiciden çıktığını gözledi. Gerçek App Server ile iki bağımsız işlemin aynı ana denk gelişi çalıştırılmadı. Her arka plan sorgusu bu sonucu üretmez. Örneğin `evaluate` içinde eşleşen bekleme bulunmazsa `335–337` kilide girmeden döner.

Normal `candidate workflow status` yaşam döngüsü kilidini istemez (`candidate.py:571–574`). Bununla karıştırılabilecek **account-wake yönetiminin** `status` komutu kilidi kullanır (`account_wake.py:238–245,619–623`). Seçim korunuyorsa sonraki yönetim sorgusu PID başlangıç kimliği ve işaret zamanından gerçek dinleyici durumunu çıkarır. `on`, doğrulanabilir koşullarda yeniden başlatabilir (`218–231,566–589`). Bir kilit çakışmasından native Goal'un veya kaydedilmiş kotanın kaybolduğu sonucu çıkmaz.

### 3. Açık RPC reddi, cevabı kaybolmuş çağrı ve başarıyla açılmış tur

**Açık ret ile belirsiz gönderim aynı kalıcı kayda düşüyor.** `account_wake.py:415–433` talebi göndermeden önce claim yazar, `turn_id` öğesini ancak tanımlı başarıdan sonra ekler. Eşleşen RPC yanıtında `error` varsa `RpcRefused`, süre geçerse `TimeoutError` çıkar (`96–111`). Aynı seçime ve aynı beklemeye ait herhangi bir dispatch kaydı sonraki otomatik değerlendirmeyi durdurur (`343–357`). `recover` ise eşleşen claim, `turn_id` ve en fazla 300 saniye yaş ister (`436–444`).

İkinci turun sahte RPC'si açık `-32602` üretti. Kalan alanlar `account, claim, claimed_at`, sonraki sonuç `held_or_already_dispatched` idi (`tur2-calisma-zamani.py:188–222`). Gerçek sunucu bu çağrıda sınanmadı. Cevabı kaybolmuş bir çağrı sunucuda tamamlanmış olabilir. Bu koşulda kaydı korumak çift turu önler ve belgelenen tasarımla uyumludur (`account_wake.py:545–556`, `references/operations.md:72`). Açık parametre reddini aynı şekilde sınıflandırmak otomatik kurtarmanın ilerleyişini gereksiz yere durdurabilir. 300 saniye dolunca `recover` süresi geçer, `evaluate` ise yalnız bu sürenin geçmesiyle eski claim'i bırakmaz. Sonuç aynı seçim ve aynı duruş içindir. Başka epoch, başka checkpoint, kullanıcı müdahalesi veya sonradan kurulan farklı seçim için süresiz sistem kilidi kanıtı yoktur.

### 4. Manuel watcher duruşu, duruş epoch'u ve kota beklemesi

**Manuel worker'ın aynı epoch'ta tekrar başlaması gerçek fixture'da görülmüş.** `monitor.py:1049–1055` manuel stop'ta kontrolü kapatır. `947–969` kaydedilmiş SAVE yoksa eşleşen run'ın eski kontrolünü kullanarak süreyi yeniler. `1093–1100` yeni OS sürecinden önce ölçümü doğrular. İkinci turda operatör açıkça ikinci kez `watcher start` çağırdı, ilk makbuz hâlâ geçerliydi, worker token değişti, aynı epoch korundu ve workflow state dosyası oluşmadı (`tur2-calisma-zamani.py:168–185`, JSON `manual`). Bu nedenle sözleşmedeki belirsizlik `references/operations.md:9` içindeki “durmuş run” ifadesinin sıradan manuel kapatmayı da içerip içermediğidir. Kendiliğinden yeniden başlama veya kullanıcı/Goal yetkisinin yeniden verilmesi gözlenmedi.

Kalıcı SAVE farklı davranır. Aynı epoch'ta `latched_result` doğrudan sonucu döndürür. Epoch değişiminde daha yeni ve uygun devam dayanağı gerekir (`monitor.py:645–681,907–939,953–954`). Kota beklemesinde aday, stop kaydının run/epoch kimliğini denetler (`candidate.py:394–405`). Dinleyici özgün epoch'u kota politikasıyla karşılaştırır, kayıtlı bekleme ve seçim değişimini yeniden değerlendirir (`account_wake.py:298–320,343–346,397–405,465–481`). Ek saf fonksiyon kontrolünde epoch, halt zamanı, engelleyen pencere ve checkpoint kimliği teker teker değiştirilince `wait_key` dört durumda da değişti.

Özgün kotanın yenilenmesi ile farklı hesap üzerinden doğrulanmış devamın koşulları da farklıdır. `monitor.py:971–982` aynı hesap için her engelleyici pencerede yeni reset şartı koyar ve güncel politika yeniden SAVE üretirse kurtarmayı reddeder. Hesap değişikliği iddiası ayrıca `account_wake.py:465–483` ve `candidate.py:641–654` içindeki yeniden gözlemlere bağlıdır.

### 5. Bozuk son ölçümün yerel stop üzerindeki etkisi

**Kurulu kodla geçici projede hem arıza hem istisnası yeniden üretildi.** Normal çekirdek komutuyla kontrollü aktif fixture oluşturuldu. Son ölçüm dosyasının okunamadığı ve onu önceleyen geçerli SAVE kaydının bulunmadığı durumda `execute_workflow_command(..., 'stop', {})` motorun stop geçişine ulaşmadan `integrated watcher status failed: monitor operation failed` üretti. Sonraki disk okumasında state hâlâ `active` idi. Aynı fixture'da aynı epoch'a ait okunabilir bir SAVE kaydı bulunduğunda, bozuk son ölçüm değişmeden aynı çağrı `SAVE_AND_STOP` döndürdü ve state `stopping` oldu. İşçi başlatılmadı.

Bu fark `monitor.py:656–675,751–758` içindeki okuma sırasından gelir. `health.json` için ayrıca `unknown/HOLD` geri dönüşü bulunur (`717–738,780–787`). Geçerli bir HOLD/SAVE cevabına `stop` izinlidir. Watcher durum komutunun hata koduyla dönmesi ise adayın allowlist kontrolünden önce istisna üretir (`candidate.py:255–262,316–341,584–590`, `monitor.py:1140–1157`). İddianın kapsamı aktif helper'daki yerel durum geçişidir. Kullanıcının işi bırakma kararı, native Goal ve ayrı manuel watcher stop çağrısı bu denemeden çıkarılamaz. Normal atomik dosya yayımı da bu tür bozulmanın görülme olasılığını azaltır.

### 6. Çekirdek commit'i ile son sağlık kontrolünün sırası

**Kısmi commit durumu kontrollü arızayla gözlendi.** Kurulu `Runtime`, gerçek geçici run bağlaması, gerçek motor, aktivasyon ve girişim defteri kullanıldı. Sentetik başlangıç sağlık cevabı başarılı, commit sonrasındaki tek sağlık cevabı başarısız verildi. Worker çağrıları bellek içi karşılıklarla temsil edildi. Adaydan `integrated watcher lost health at activation commit; reconcile recorded workflow state` çıktı. Gerçek dosyalarda çekirdek durumu `active`, ilk girişimin durumu `failed`, giriş öncesi state hash'i `null` okundu. Aynı aktivasyonun gerçek ön kontrolü `resume or close existing run first` ile reddedildi.

Sıra `candidate.py:620–631,647–673` ve `workflow.py:1391–1401` ile uyumludur. İlk girişimin rollback'i önceki state parmak izi değişmişse durur (`candidate.py:556–568`). Tekrar kontrolünde de eski pin aranır (`519–533`). İlk hata cevabı commit sonrasında uzlaştırma gerektiğini zaten açıkça bildirir. Deney, **çekirdek ve girişim defteri arasındaki kalıcı durum farkını** doğruladı. Gerçek Windows işçisinin bu arızada durduğu gözlenmedi. Üretim hata yolu `watcher_stop_verified` çağırır. Canlı ya da bilinmeyen kimliğe başarılı çıkış vermez (`301–313`). Bu doğrulama ayrıca hata verirse izleyicinin kapandığı veya sonraki hata kaydının mutlaka yazıldığı söylenemez. Sonraki normal iş de ilk watcher durumu sağlıksızsa engellenir.

## Diğer birinci tur iddiaları

| İddia | Kaynaktan ve kontrollerden çıkan sınır |
| --- | --- |
| İlk başlatma ön kontrolü yanlış run kimliğini geç fark ediyor | `candidate.py:326–331,620,647–655` ön kontrolde `apply`, commit'te `execute` kullanır. CLI run'ı ile payload run'ı eşitliği `workflow.py:1373–1378` içinde aranır. Bu, yanlış girdiyle gereksiz watcher başlatma girişimi olasılığıdır. Başarılı yanlış-run aktivasyonu kanıtı yoktur. |
| Geçmiş reset zamanı bir kota bekleme planını engelliyor | `monitor.py:207–218,624–642` ilk okumada pozitif reset kabul ederken bekleme hesabında seçilen her pencere için örnekten sonraki reseti ister. Kapsam SAVE'in kaybolması değil, doğrulanabilir bir `check_after` üretilememesidir. `candidate.py:418–421,448–451` uygun tetikte kullanıcıya hâlâ kota nedenini gösterebilir. Gerçek sağlayıcıda bu biçim görülmedi. |
| Kota sepeti doğrulayıcıları farklı | `account_wake.py:128–142` ve `monitor.py:339–374` açık null sepet kimliğini farklı ele alır. Bunlar iki farklı veri yüzeyidir. Sağlayıcıların gerçek sözleşmelerinin aynı olduğu gösterilmeden bu fark, yanlış hesabın otomatik devam ettiği şeklinde yorumlanamaz. Kurtarma anında yeni quota, Goal ve tur tekrar kontrol edilir (`account_wake.py:465–493`). |

## Kanıtın derecesi

En güçlü saha benzeri kanıt, ikinci turun sentetik kota makbuzlarıyla gerçek yerel Windows worker süreçlerinde ölçtüğü eşik duruşu, yeni görev reddi, checkpoint/halt ve manuel aynı-epoch yeniden başlatmadır. Bu turun bağımsız geçici proje deneyleri bozuk son ölçüm için iki yönlü stop kontrolünü ve enjekte edilen son sağlık hatasında gerçek çekirdek/girişim kayıtlarını doğruladı. Açık RPC reddi sonrasında kalan claim ile dinleyicinin kilit hatasını dışarı taşıması kontrollü RPC/istisna kanıtlarıdır. Gerçek App Server üzerinde otomatik tur açılması, gerçek hesap değişimi ve kullanıcı kotası altında atlanan bir sevk bu kanıt setinde gözlenmemiştir.
