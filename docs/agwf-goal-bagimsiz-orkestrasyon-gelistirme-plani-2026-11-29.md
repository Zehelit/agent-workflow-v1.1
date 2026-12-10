# AGWF geliştirme planı

29 Kasım 2026 · Goal bağımsız çalışma, watcher toparlanması ve alt ajan ataması

## Amaç

AGWF’nin genel işlevleri Goal’lü ve Goal’süz Codex sohbetlerinde aynı şekilde kullanılabilmeli. Yetkili iş kaydedilebilmeli, gerekli alt ajanlar güvenli koşullarda atanabilmeli ve teslimin kabulü doğrulanabilmeli. Başlatılamayan işte kullanıcı hangi adımın beklediğini ve nedenini görebilmeli.

Bu planı mevcut geliştirme sohbetindeki çalışma ağacına uygula. Önce oradaki dalı, commit’i, değişiklikleri, seçici ve aday paket durumunu kaydet. Aşağıdaki sınama kanıtları, manifesti `59b2ef20b460992b412ba6c06257feb5624a0ec8db0806ec1d11db47a4bcbc25` olan kurulu pakete aittir. Geliştirme adayında farklılaşan yolları değişiklik öncesinde aynı vakayla doğrula. Mevcut geliştirme işlerini, geçmiş çalışmaları ve sürüm pinlerini koru. Testleri ayrılmış geçici iş alanlarında ve aday seçici deposunda yap. Kurulu sürüme terfi veya yayın ayrı bir işlem olarak ele alınır.

## Başlangıç kanıtı

| Gözlem | Uygulama açısından anlamı |
|---|---|
| O1 · Goal’süz kapsamlı çalışmada watcher, iki varsayılan kota penceresiyle sağlıklı `CONTINUE` verdi. Workflow `inactive` kaldı ve ilk görev `COMMAND_CONSTRAINT` ve `activate first` ile reddedildi. Goal’süz küçük iş tamamlandı. | Genel görev akışı etkin bir Codex Goal’una bağlanmış. Küçük işin başarılı olması kapsamlı işin de dağıtılabildiğini göstermiyor. |
| O7 · Goal’lü tekrarda bağlama başarılıydı. İlk görev komutu çalıştığında watcher PID’si bulunamadı. Açık PowerShell oturumuyla yapılan ek denemede bağlama, watcher başlangıç kimliği veya kapanış kaydı bulunamadığı için reddedildi. | İlk engel native `spawn_agent` öncesinde. Watcher sürecinin neden kaybolduğu veya başlangıç kaydı üretmediği henüz bilinmiyor. Açık kabuk gözlemi tek başına neden ispatı sağlamıyor. |
| O2–O6 · Boş model/efor kataloğuyla çalışma `active` olabildi. `prepare`, model/efor eşleşmesi veya boş slot yokken reddetti. Envanter yenilemesi boş kataloğu doldurmadı. Bağımlılık ve bağımsız inceleme belirtilmediğinde boş/kapalı değerler kabul edildi. | Çalışma durumu, atamaya hazır olma ve ana ajanın uzman gereksinimi kararı açıkça gözlenebilmeli. |
| K11, K18 ve S5 · Yenileme önceki örneği döndürebildi. Hasarlı watcher kaydı duruşu engelleyebildi. Durum sorgusu, başarısız başlangıcın yeniden denenmesini bozabildi. | Watcher toparlanması, taze örnek doğrulaması ve salt okunur durum sorgusu aynı değişikliğin regresyon kapsamına girmeli. |

[49 vakalık sonuç matrisi](../reports/agwf-sinama-20261129/SONUC-MATRISI.md) · [Goal’süz canlı tekrar](../reports/agwf-sinama-20261129/canli/goal-yok-tekrar.json) · [Goal’lü canlı tekrar](../reports/agwf-sinama-20261129/canli/goal-var-tekrar.json) · [Açık kabuk kanıtı](../reports/agwf-sinama-20261129/canli/goal-var-acik-kabuk.json)

## 1. Goal olmadan tam workflow

### Değişiklik

- `scripts/workflow.py` içinde genel çalışma yetkisini gerçek kullanıcı talebi, kapsama alınan proje, sohbet kimliği ve çalışma kimliğine bağla. Kullanıcının açık yetkisiyle Goal’süz `workflow activate` tam çalışmayı başlatabilmeli. `bind-active-goal`, aynı çalışma modeline doğrulanmış native Goal ilişkisini ekleyen giriş olarak kalsın. Goal’süz durumda sahte Goal gözlemi veya boşluğu doldurmak için otomatik Goal üretme.
- Görev oluşturma, bağımlılık planlama, atamaya hazırlık, atama, sonuç kabulü, checkpoint, duruş ve yetkili devam her iki kipte ortak kuralları kullansın. Goal’u olan çalışmalarda gerçek native duraklatma, devam ve Goal kimliği kontrolleri ilgili olay geldiğinde işletilsin. Goal’süz devam gerçek kullanıcı yetkisiyle sınansın. İki kipte de kullanıcı duruşu, kapsam iptali ve önceki duruş nedeni korunmalı.
- Kullanıcı yetkisi geçerliyken `task` bir görev kaydını bekleyen durumda tutabilsin. Yerel durum okuma, kayıt ve güvenli toparlanma watcher bulunmadığında da mümkün olsun. Yeni model çağrısı başlatma kararı atama sırasında verilsin. `status` çıktısı çalışma durumunu, atamaya hazır görevleri ve somut engelleri gösterebilsin. `status`, başarısız başlangıçtan sonra durum dosyası oluşturmamalı ve aynı denemenin güvenli tekrarını değiştirmemeli.
- Kurulu `scripts/route.py` ile görülen sürüm bağı kalıcı kalsın. Önceki paketlere bağlı çalışmalar kendi manifestlerinde çalışsın. Yeni durum alanları gerekiyorsa eski kayıtlarla uyumluluk, yeniden açma ve geri dönüş davranışı belgelenip sınansın.

### Kabul testleri

| Vaka | Uygulama | Geçme ölçütü |
|---|---|---|
| Eşdeğer aktivasyon | Aynı kullanıcı talebi ve aynı proje kapsamıyla iki temiz koşum aç. Yalnız birinde zaten mevcut native Goal’u bağla. | İki koşumda da ilk görev kaydolur ve ortak görev akışı kullanılabilir. Goal’süz koşum boyunca `get_goal` null kalır. Bağlı Goal’da native duraklatma ve devam olayları aynı ortak çalışma kurallarına uygulanır. |
| Yetki ve kimlik | Yetki eksik, yetki iptal edilmiş, başka proje, yanlış sohbet/run ve bağlı Goal kimliği değişmiş koşullarını dene. | Her ret somut neden gösterir. Yanlış kapsama görev yazılmaz ve native açılış çağrısı yapılmaz. Doğru yetkili karşı kontrol geçer. |
| Duruş ve devam | Her iki kipte durdur, doğrulanmış checkpoint al, izin verilen gerçek kullanıcı devam olayını uygula. | Aynı çalışma ve bekleyen görevler korunur. Eski veya yeniden oynatılan olay, güncel olmayan checkpoint ya da farklı kimlik yeni atamayı açmaz. |
| Durum okuma ve sürüm uyumu | Başarısız başlangıç sonrası `status` okunan ve okunmayan iki eş koşum çalıştır. Önceki sürüme pinli bir çalışmayı da salt okunur çözümle. | Sorgu çalışma dosyalarını ve tekrar kimliğini değiştirmez. İki başlangıç denemesi aynı koşullarda aynı kararı verir. Eski çalışma özgün paketini kullanır. |

## 2. Watcher sağlığı ve güvenli toparlanma

### Değişiklik

- `scripts/candidate.py` başlangıç ve çalışma kapıları ile `private/limit-watcher/scripts/monitor.py` süreç yaşam döngüsünü birlikte incele. Windows’ta süreç başlatma sonucu, PID ve başlangıç kimliği, sahipli Job Object ve ev sahibi kabuk kapanışı, ilk heartbeat, ilk kota örneği ve süreç çıkışı için zaman sıralı kanıt topla. Aynı kabuk, ayrı komut çağrısı ve izinli canlı Codex bağlamlarında eş test yap. Süreç kaybolduğunda ilk eksik olay raporlansın. Kota makbuzu, süreç kimliği hatası ve kasıtlı duruş farklı neden kodlarıyla anlaşılabilsin.
- Watcher sağlık kontrolü ile kota kararını ayrı doğrula. Önceki epoch veya eski makbuzdan gelen `healthy=true`, yeni atamaya izin vermesin. Yenileme sonrası dönen örneğin güncel run ve epoch’a, beklenen kaynak makbuzuna ve mevcut tazelik kurallarına uyduğunu tekrar denetle. Geçerli bir `SAVE_AND_STOP`, yeni model çağrısını kapatsın. Varsayılan 300 ve 10.080 dakikalık kota pencereleri, mevcut tazelik ve duruş eşikleri ile açıkça yetkilendirilmiş istisnaların kapsamı korunsun.
- Beklenmedik watcher kaybında bekleyen görevler, checkpoint ve açık atama kayıtları korunabilsin. Çalışma, hangi koşul sağlanınca yeni atama yapılacağını bildirsin. Sahiplik doğrulandıktan sonra güvenli bir toparlanma denemesi yap. Çalışan eski işçi, belirsiz süreç kimliği veya başka run bulunduğunda ikinci watcher başlatma. Toparlanma, güncel kota örneği ve sağlıklı ilk gözlemle doğrulanınca atama kapısı yeniden değerlendirilsin.
- Açık kullanıcı duruşu, kota duruşu, süresi dolmuş telemetri, süreç arızası ve hesap değişimi ayrı olaylar olarak işlenmeli. Toparlanma, kullanıcı duruşunu veya kota kilidini kaldırmasın. Eksik/bozuk son örnek, yetkili `stop` ve güvenli kapanışı engellemesin. Yetkili duruşta yalnız sahipliği doğrulanan süreç kapatılmalı. Tanı için yeni bir model ajanı açmaya gerek duyulmadan normal watcher toparlanması yürütülmeli.

### Kabul testleri

| Vaka | Uygulama | Geçme ölçütü |
|---|---|---|
| Gerçek Windows süreç yaşam döngüsü | Aynı PowerShell oturumu açıkken ve ayrı Codex komut çağrıları arasında watcher başlat, ilk örneği al ve bir sonraki görev adımına kadar bekle. Normal kapanış ve kontrollü beklenmedik çıkış dene. | İlk eksik ya da hatalı olay kanıtta görünür. Başarılı koşumda beklenen PID/başlangıç kimliği ve güncel epoch eşleşir. Sonunda sahipli süreç çıkışı işletim sisteminden doğrulanır. |
| Watcher kaybından toparlanma | Yetkili bir görevi kaydet, ilk watcher’ı kontrollü şekilde kes. Taze kota ve sağlıklı yeni watcher sağlanan bir karşı koşum çalıştır. | Aynı görev ve checkpoint korunur. Toparlanma sürerken yeni atama yoktur. Doğrulamalar geçince aynı görev bir kez atanır. Eski süreç veya ikinci sahipli watcher bulunmaz. |
| Makbuz ve duruş | Bayat, eksik, bozuk ve önceki epoch’a ait örneklerle geçerli taze `CONTINUE` ve geçerli `SAVE_AND_STOP` sınansın. Yenileme sırasında önceki örnek döndürülmesini de tetikle. | Eski örnek atama hakkı vermez. Yenilemede dönen güncel `SAVE_AND_STOP` uygulanır. Kota doğrulanamadığında görev bekler ve nedeni görünür. Yetkili duruş, son ölçüm dosyası bozukken de çalışır. |
| Hesap değişimi ve kullanıcı duruşu | Ayrı hesap gözlemi, farklı reset penceresi, açık kullanıcı duruşu ve gerçek devam olaylarını kontrollü girdilerle karşılaştır. Canlı hesap değişimi için kullanıcı yetkisi ve ayrı test kapsamı gerekir. | Önceki hesaba ait makbuz yeni atama için kullanılamaz. Toparlanma kullanıcı duruşunu kaldırmaz. Geçerli devam olayı aynı çalışma ve checkpoint’e bağlanır. |

## 3. Alt ajan kararı, atama ve bağımsız kabul

### Değişiklik

- İş ilk planlanırken ana ajan uzman ihtiyacını, iş bağımlılıklarını ve bağımsız incelemeyi kaydetsin. Sınırları belli küçük bir iş tek ajanla yürüyebilir. Birden fazla uzmanlık alanı, birbirine bağlı teslimler veya önemli bir sonucun bağımsız incelenmesi gereken işte görev planı hangi rolün neden kullanılacağını göstermeli. Zorunlu bir uzman görevi açılamazsa bekleme veya ret kaydedilsin. Ana ajanın işi devralması, planlanan bağımsız kabulün yerine geçmesin.
- Model/efor kataloğunu ve native slot gözlemini taze, doğrulanabilir kaynakla yenileyebil. Başlangıçta boş katalog daha sonra doldurulabilsin. `status` ve `prepare` boş katalog, desteklenmeyen model/efor, dolu slot, bekleyen bağımlılık ve kota engelini farklı nedenlerle gösterebilsin. `prepare` uygun eşleşmeyi ve kapasiteyi denetlesin. `dispatch-start` gerçek açılışın hemen öncesinde kota, yetki, kapasite, taze envanter ve görev girdilerini yeniden kontrol etsin.
- Mevcut rol ayarlarını koru. `coordinator`, `architect` ve `verifier` varsayılanı GPT‑6.2 Sol / Very High (`xhigh`). `implementer` ve `researcher` varsayılanı GPT‑6.2 Sol / Medium. Uzman rolleri için izinli eforlar `medium`, `high`, `xhigh`, `max`, `ultra`. Uygun efor açıkça seçilebilir ve alt sınır Medium kalır. Sessiz model veya efor değişikliği yapılmasın. `limit_watcher` rolü ve GPT‑6.1 Terra / Medium ayarı kapsam dışında.
- Ana ajan, paketin hazırladığı argümanlarla gerçek Codex `collaboration.spawn_agent` çağrısını yapar. `dispatch-start` içindeki kalıcı belirsizlik kaydını, gerçek Codex oturum envanteri eşlemesini ve `reconcile` yolunu koru. Zaman aşımı veya kayıp yanıt sonrasında kör tekrar yapılmasın. Var olan oturum envanterle bulunup doğrulansın veya durum kesinleşene kadar görev beklesin. Bir slot için iki hazırlık ya da iki eşzamanlı çağrı çift atama üretmemeli.
- Hazırlanan ayar, araç tarafından kabul edilen istek ve oturumda gözlenen etkin model/efor ayrı kanıt olarak kaydedilsin. Rollerin istediği etkin ayar kanıtını, ilgili native oturumla ilişkilendirilebilen gözlem sağlasın. Gözlem yoksa gerçek değer bilinmiyor olarak kalsın ve gereken doğrulamanın tamamlanmadığı görünsün. Etkin ayarı yansıtıyormuş gibi rol metninden, parent ayarından ya da istek argümanından değer türetilmesin.
- Görev sonucu, dosya/teslim özeti, native oturumun son durumu ve gerekli bağımsız inceleyici kararı birbirine bağlansın. Zorunlu teslim başarısız, iptal, belirsiz veya inceleme bekliyorsa raporda sonuç açıkça görülsün. Yönetimsel kapanış durumu ve kabul edilmiş teslim raporda ayrı alanlar olsun.

### Kabul testleri

| Vaka | Uygulama | Geçme ölçütü |
|---|---|---|
| Basit ve kapsamlı işler | Basit kolda tek ajanla `2 + 3` yaz ve doğrula. Kapsamlı kolda koordinasyon, uygulama ve bağımsız inceleme gerektiren kargo fiyatlandırma senaryosunu ayrı Goal’lü ve Goal’süz Codex sohbetlerinde çalıştır. | Basit iş gereksiz alt ajan açmadan kabul edilebilir. İki kapsamlı koşumda gerçek rol oturumları, görev sonuçları ve bağımsız inceleyiciyle kabul kaydı görülür. |
| Model, efor ve slot | Boş katalog, yalnız Medium, rol için varsayılan efor eksik, izinli açık efor, Medium altı, dolu slot ve sonradan yenilenen katalog koşullarını dene. | Her ret hangi koşulun eksik olduğunu gösterir. Uygun açık seçim ve güncel katalogla atama hazırlanır. Sonradan dolan slot native çağrıdan önce yakalanır. |
| Yarış ve belirsiz çağrı | Son slotta eşzamanlı iki hazırlık dene. Native çağrı öncesi kesinti, çağrı sonrası kayıp makbuz ve duruş sırasında gelen geç yanıtı sınamaya al. | Çift atama oluşmaz. Geç oturum kanıtı duruşu kaldırmaz. Belirsiz görevin çözümü gerçek native envantere ve doğrulanmış oturum kimliğine dayanır. |
| Etkin model ve efor | İstek parametrelerini, gerçek araç makbuzunu ve aynı native oturumun gözlenebilen etkin ayarını kaydet. Etkin ayar gözleminin eksik olduğu ayrı bir koşum çalıştır. | Etkin değer yalnız güvenilir oturum gözlemiyle doğrulanır. Eksik kanıt açıkça görünür. Rapor hazırlanmış argümanı canlı model/efor doğrulaması olarak saymaz. |
| Bağımsız kabul | Geçerli teslimi farklı oturumdaki `verifier` ile denetlet. Eksik teslim, aynı ajanın kendi işini kabul etmesi, değişmiş dosya özeti ve zorunlu görevin iptalini dene. | İlk koşul gerçek teslim kabulü üretir. Ret nedenleri kaydedilir. İptal ve başarısızlık kabul edilmiş teslim olarak raporlanmaz. |
| Normal tüketim | İki kapsamlı koşuma eşdeğer iş kapsamı, rol ayarları ve varsayılan kota politikası ver. Aynı hesap ve kota pencereleri boyunca kapsamı ve zamanları kaydet. Normal görev bağımlılıkları ve paralellik korunsun. | Ana ajan ve bağlı alt oturumların gözlenebilen önbellekli giriş, önbellek dışı giriş, çıkış ve süre değerleri saklanır. Ortak hesap yüzdeleri ayrı raporlanır. Hesap veya pencere değişirse bu aralıklar tek tüketim ölçümü olarak birleştirilmez. Gerçek ajan açılışı yoksa normal alt ajan tüketimi ölçülmemiş olarak kalır. |

Kargo karşı deneyi mevcut sınamayla eşdeğer olsun. İlk 1 kg 50 TL, sonraki her başlanan kilogram 12 TL, sipariş toplamı 500 TL veya üzeriyse ücretsiz kargo. Eksik, sıfır veya negatif ağırlık hata verir. Bağımsız kabulde 1 kg, 1 kg’ın hemen üstü, 500 TL sınırı ve geçersiz girdi ayrı ayrı sınansın.

## Uygulama sırası ve tamamlanma ölçütü

**Öncelik 0 · Kota yenilenince önce ana turun duruşunu düzelt.** 29 Kasım’da ana sohbet, beş saatlik kota %17’ye düştükten ve ayrılmış aday `SAVE_AND_STOP` döndürdükten sonra yalıtılmış testleri ve araç çağrılarını sürdürdü. Orkestrasyon kabulüne dönmeden önce ana koordinatörün rezerv kararını tüm yeni işe uyguladığını doğrula. İlk duruşta mevcut checkpoint ve test sonuçları tek kapanış adımında korunmalı, yalnız sahipli çalışan süreçler kapatılmalı ve ana tur bitmeli. Kontrollü duruş sinyaliyle Goal’lü ve Goal’süz kipte sinyalden sonra yeni araştırma, test veya `spawn_agent` olmadığını olay kaydında sına. Goal’lü kipte native otomatik tur oluşup oluşmadığını ayrıca ölç. Kullanıcı duruşunun önceliği ve mevcut Goal kimliği korunmalı. Kabul için gerçek kotayı tüketme. Bu önceliğin doğrulaması tamamlandığında aşağıdaki orkestrasyon sınamalarına dön. [Olay sırası ve kök neden](../reports/agwf-sinama-20261129/RAPOR.md#29-kasım--save_and_stop-ana-turu-zamanında-bitirmedi)

1. Geliştirme adayında O1, O7, K11, K18 ve S5 için değişiklik öncesi davranışı kaydet. Windows watcher tanısını erken ekle. Her deneyde commit, manifest, çalışma kimliği, ilk ret ve karşı koşul bulunsun.
2. Goal’süz tam aktivasyonu ve ortak yetki denetimini aç. Görev kaydını güvenli biçimde atama kapısından ayır. Ardından watcher toparlanmasını ve taze kota doğrulamasını tamamla.
3. Model/slot yenilemesini, ana ajanın görev kararını, gerçek dispatch ve bağımsız kabul zincirini tamamla. Her değişikliği önce kontrollü, sonra gerçek Windows CLI koşumunda denetle.
4. Aday sürümle iki gerçek Codex sohbetinde kapsamlı senaryoyu yürüt. Atama, sonuç ve bağımsız kabul için gerçek oturum ve teslim kanıtı sakla. Hata varsa ilk engeli, hata kodunu ve koşulunu raporla. Gerçek açılış ve teslim kanıtı eksik olan aday bu uçtan uca kabulü tamamlamış sayılmaz.
5. Kapanışta kurulu seçimin ve önceki run pinlerinin bütünlüğünü, test watcher ve alt ajanlarının son durumunu, checkpoint geri yüklemesini ve doğru paketle üretilmiş kanıt bağlantılarını doğrula. Doğal kota yenilenmesi veya Remote devamı oluşursa kendi oturum ve olay kanıtlarıyla değerlendir. Bu olaylar meydana gelmezse ilgili regresyon kapsamını açık bırak ve sırf olayı üretmek için kota tüketme.

İlgili uygulama yüzeyleri başlangıç noktası olarak `scripts/workflow.py`, `scripts/candidate.py`, `private/limit-watcher/scripts/monitor.py`, `references/commands.md`, `references/operations.md`, uzman rol talimatları ve mevcut sınama kodlarıdır. Önce mevcut durum geçişlerini ve makbuz formatlarını kullan, ek kaydı bir kabul koşulunu kanıtlamak gerektiğinde ekle.

[İnceleme raporu](agwf-current-kurulu-surum-kusur-incelemesi-2026-11-29.md) · [Sınama raporu](../reports/agwf-sinama-20261129/RAPOR.md) · [İlk plan ve izlenebilirlik](../reports/agwf-sinama-20261129/IZLENEBILIRLIK.md)

