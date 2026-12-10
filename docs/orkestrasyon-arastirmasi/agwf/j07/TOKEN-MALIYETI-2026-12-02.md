# J07 — AGWF’de token maliyetinin kaynağı

AGWF’nin iki alt ajanlı koşumu 88.553, doğrudan Codex’in iki alt ajanlı koşumu 49.431 önbellek dışı girdi ve çıktı tokenı kullandı. **Fark 39.122 token, oran 1,79×.** Bu farkın 36.000’i ana ajanda, 3.122’si çocuklarda oluştu. Ana ajanın tek bir envanter çağrısında 25.235 girdi tokenının tamamı önbellek dışı kaldı. Anormal sıçramadan ayrı olarak, model üzerinden geçirilen atama ve makbuz adımları da ölçülebilir maliyet ve gecikme üretti. İki ekip aynı 7 kabul testini geçti. J07 boyutunda tam AGWF koordinasyonunun ek maliyeti ve süresi teslimde karşılık bulmadı. [Dört koşum](SONUC-2026-12-02.md) · [Yanıt düzeyindeki sayaçlar](j07-asama-token-2026-12-02.json)

## Ana ajan aşamaları

| Aşama | AGWF yanıtı | Önbellek dışı girdi + çıktı | Ham toplam |
|---|---:|---:|---:|
| İlk bağlam, başlangıç envanteri ve plan | 2 | 23.495 | 46.407 |
| `validation` hazırlığı ve native atama | 3 | 2.184 | 71.688 |
| `validation` makbuzunu eşleştirme | 2 | 1.132 | 50.284 |
| `pricing` hazırlığının kilide takılan ilk denemesi | 2 | **25.363** | 50.579 |
| `pricing` hazırlığının tekrarı ve native atama | 3 | 2.450 | 78.098 |
| `pricing` makbuzunu eşleştirme | 2 | 4.366 | 55.566 |
| Çocukları bekleme, son envanter ve kapanış kontrolü | 4 | 1.807 | 113.679 |
| Entegrasyon ve teslim | 1 | 534 | 29.334 |
| **Ana ajan toplamı** | **19** | **61.331** | **495.635** |

Doğrudan Codex ana ajanının ilk bağlamla beraber ilk ataması 22.879, ikinci ataması 445, iki bekleme yanıtı 978, entegrasyonu 1.029 token kullandı. Toplam 25.331 token ve 5 model yanıtı. Doğrudan Codex’in ilk yanıtı ilk native atamayı da kapsıyor. AGWF tek ajan koşumunda başlangıç 23.085, modelin kapanış denemesi 471, teslim 1.222 token kullandı. Doğrudan Codex tek ajan koşumu tek yanıtla 23.256 token kullandı. [Aşama ve oturum sayaçları](j07-asama-token-2026-12-02.json)

Her yanıt hangi çağrıyı ürettiğine göre bir kez sayıldı. Rakamlar, o yanıtın model girdisinin ve çıktısının tamamını kapsıyor. Örneğin `list_agents` satırına atanan tüketim geçmiş prompt bağlamını da içeriyor. Araç JSON’unun tek başına maliyeti için ayrı ölçüm gerekir. Son teslimden sonra dış çalıştırıcının yaptığı kabul, checkpoint ve kapanış işlemleri ana model turunun dışında kaldı. Watcher kota beklemesi bu incelemeye dahil edilmedi. [Ölçüm grupları ve yerel kayıt satırları](j07-asama-token-2026-12-02.json) · [Kapanış çalıştırıcısı](run_agwf.py#L221)

## Sıçrama nerede oluştu?

`pricing` hazırlık hatası yalnızca AGWF’nin kabul edilen J07 koşumunda görüldü. Doğrudan Codex ana ajanı `pricing` için bir kez `spawn_agent` çağırdı ve `/root/pricing` döndü. AGWF’nin ilk `pricing` hazırlığı, alt ajan çağrısından önce yerel `task` adımında `lifecycle operation already owned` hatası verdi. Tekrarda hazırlık tamamlandı ve AGWF de `pricing` için bir kez native `spawn_agent` çağırdı. İki koşumda da aynı isimli birer fiyatlandırma alt ajanı çalıştı ve tamamlandı. [Ana oturumların çağrı ve sayaç kaydı](j07-asama-token-2026-12-02.json)

Ana ajan, ilk alt ajanın makbuzunu eşleştirdikten hemen sonra ikinci atama için yeniden `list_agents` çağırdı. Bu çağrıyı üreten yanıtta **25.235 girdi, 0 önbellekli girdi ve 15 çıktı** tokenı kaydedildi. Bir önceki ve bir sonraki yanıtlarda sırasıyla **24.960** ve **25.216** önbellekli girdi vardı. Sayaç olayı, envanterin 119 karakterlik yanıtı gelmeden önce kaydedildi. Sıçrama araç çağrısı üretilirken taşınan model bağlamında oluştu. [Native satır 50 ve komşu yanıtlar](j07-asama-token-2026-12-02.json)

Ardından ilk `pricing` hazırlığı `lifecycle operation already owned` hatası verdi. AGWF tekrar envanter alıp hazırlığı tamamladı. Hazırlık hatası önbellek olayından yaklaşık 2,4 saniye sonra kayda geçti. Aynı aralıkta test çalıştırıcısı haricen güncel kota makbuzu aldı ve kaydetti. Kota güncellemesi ile yeni iş işlemleri aynı yaşam döngüsü kilidini kullanıyor. O anda kilidin sahibi kayıttan doğrulanamadı. İki dışlanan koşumda ana ajanın başlangıçtan sonra sıfır önbellekli yanıtı yoktu. Tek örnek, AGWF’nin önbellek kaybını sistematik biçimde tetiklediğini göstermiyor. [Olay sırası](j07-asama-token-2026-12-02.json) · [Kilit ve mutasyonlar](../../../../skills/agent-workflow-v1-1/scripts/candidate.py#L566)

**Duyarlılık hesabı.** Diğer bütün kayıtları sabit tutup yalnız bu bir yanıtın komşuları kadar önbellek kullandığını varsayarsak, farkın yaklaşık **%64’ü** kayboluyor. AGWF toplamı **63.337–63.593** ve doğrudan Codex üzerindeki fark **13.906–14.162 token**, yani **%28,1–28,7** olurdu. Bu aralık yalnızca tek yanıttaki önbellek varsayımının karşılaştırmayı ne kadar değiştirdiğini gösteriyor. [Hesap ve girdileri](j07-asama-token-2026-12-02.json)

## Codex ve AGWF yan yana

### Ana ajan

İlk satır iki tarafta da açılış bağlamını ve ilk native atamayı kapsıyor. `—` o koşumda ayrı bir model yanıtı bulunmayan adımı gösteriyor. Ölçü önbellek dışı girdi ile çıktı tokenlarının toplamı.

| Gözlenen aşama | Doğrudan Codex | AGWF |
|---|---:|---:|
| İlk bağlam ve `validation` ataması | 22.879 | 25.679 |
| `validation` makbuzunu eşleştirme | — | 1.132 |
| `pricing` hazırlığının başarısız ilk denemesi | — | **25.363** |
| Başarılı `pricing` ataması, varsa hazırlık dahil | 445 | 2.450 |
| `pricing` makbuzunu eşleştirme | — | 4.366 |
| Çocukları bekleme, varsa son envanter ve kapanış kontrolü | 978 | 1.807 |
| Entegrasyon ve teslim | 1.029 | 534 |
| **Ana ajan toplamı** | **25.331** | **61.331** |

### Alt ajanlar

Codex çocukları ilk yanıtlarında kodu `final_answer` olarak döndürdü. AGWF çocukları ilk yanıtta ana ajana `send_message` ile bir ara mesaj gönderdi ve aynı native turun ikinci yanıtında kodu `final_answer` olarak teslim etti. Ana ajanın kaydında `MESSAGE` ve `FINAL_ANSWER` ayrı olaylar. `MESSAGE` gövdesi opak kaldığından ara mesajın içeriği doğrulanamadı. İki çağrı da boş araç dönüşüyle tamamlandı ve ikinci yanıtlardan önce ana ajandan yeni atama ya da geri bildirim gelmedi. [Native yanıt sırası](j07-asama-token-2026-12-02.json)

Hazırlanan iki atama metni tam modül kaynak kodunu ister. Implementer rolü sonuç ve doğrulama kanıtını raporlamayı ve ajanlar arası iletişimde İngilizceyi tarif eder. İki metinde de ara mesaj veya `send_message` zorunluluğu yok. J07 çalıştırıcısı bağımsız kabulde ara mesajı kullanmaz, native `task_complete.last_agent_message` alanındaki kodu okur. Ara mesajın niçin seçildiği mevcut kayıtlardan kesinleşmiyor. [Implementer rolü](../../../../skills/agent-workflow-v1-1/roles/implementer/SKILL.md#implementer) · [J07 teslim okuyucusu](run_agwf.py#L248)

Tabloda girdi sütunları önbellek dışı girdiyi gösteriyor. Çıktı, varsa muhakeme tokenlarını zaten içeriyor.

| Alt ajan ve yanıt | Codex girdi | Codex çıktı | Codex toplam | AGWF girdi | AGWF çıktı | AGWF toplam |
|---|---:|---:|---:|---:|---:|---:|
| `validation` ilk yanıt | 21.954 | 564 | 22.518 | 22.887 | 312 | 23.199 |
| `validation` ikinci yanıt | — | — | — | 555 | 451 | 1.006 |
| **`validation` toplamı** | **21.954** | **564** | **22.518** | **23.442** | **763** | **24.205** |
| `pricing` ilk yanıt | 1.402 | 180 | 1.582 | 2.267 | 224 | 2.491 |
| `pricing` ikinci yanıt | — | — | — | 455 | 71 | 526 |
| **`pricing` toplamı** | **1.402** | **180** | **1.582** | **2.722** | **295** | **3.017** |
| **İki alt ajan toplamı** | **23.356** | **744** | **24.100** | **26.164** | **1.058** | **27.222** |

İki koşumda da `pricing` ilk yanıtında 20.608 girdi tokenı önbellekten geldi. `validation` ilk yanıtında iki tarafta da önbellekli girdi sıfırdı. AGWF’nin iki alt ajanındaki **3.122 tokenlık** farkın **1.590’ı ilk yanıtlarda**, **1.532’si AGWF’deki ikinci yanıtlarda** oluştu. Bu ayrım kayıttaki model yanıtlarına dayanıyor. Yazma, kod üretimi ve iç değerlendirme için ayrı sayaçlar yok. [Alt oturumların yanıt sayaçları](j07-asama-token-2026-12-02.json)

## Anomali dışında görülen maliyet

| Gözlem | Açıklama |
|---|---|
| Ana ajan **19 yanıt** ve **7 envanter çağrısı** yaptı. Doğrudan Codex ana ajanı **5 yanıt** ve **0 envanter çağrısı** yaptı. | AGWF atamadan önce görevi ve gönderim niyetini doğruluyor, çağrıdan sonra gerçek makbuzu eşleştiriyor. Bu kontrollerin bir kısmı model ile araç arasında ayrı gidiş dönüşler oluşturuyor. |
| AGWF’nin iki hazırlık cevabındaki alt ajan mesajları **3.298** ve **3.223** karakterdi. | Kaynak kodu rol talimatını, rol skill’ini, referans belleğini ve görev sözleşmesini birleştiriyor. `implementer` belleği bu koşumda kullanılabilir görev notu içermiyordu. J07 köprüsü uzun mesajı ana ajana gösterdi, ana ajan native çağrıda yeniden üretti. Native kayıt mesaj metnini opak saklayınca test köprüsü makbuz sırasında ayrıca açık metin kopyası istedi. Bu son adım J07 kanıt düzenine özgü. |
| `pricing` makbuzu **4.366 token**, `validation` makbuzu **1.132 token** kullandı. | İkinci makbuz sırasında ilk ajan tamamlanmıştı. Native envanter ilk ajanın tam sonucuyla 1.356 karakter döndürdü. Son envanter iki tamamlanmış sonucu içerdi ve 1.625 karaktere ulaştı. Bu çıktıların token farkındaki kesin payını çıkaramıyoruz. |
| İki AGWF çocuğu toplam **27.222 token / 4 yanıt**, Codex çocukları **24.100 token / 2 yanıt** kullandı. | İki AGWF çocuğu `send_message` ile ara mesaj gönderdi ve ardından kodu son yanıtta teslim etti. Son yanıtların toplamı 1.532 önbellek dışı girdi ve çıktı tokenıydı. Ara mesaj gövdesi opak. Rol dosyasında iki ayrı yanıt şartı bulunmuyor. |
| Hazır mesaj çıktıktan sonra native atamaya kadar **18,191** ve **17,609 sn** geçti. | İkinci çocuk, ilk çocuk bittikten 4,665 sn sonra başladı. Kaynak kodu ilk atama uzlaştırıldıktan sonra ikinci bağımsız çocuğa slot vermeye izin veriyor. Bu koşumda kilit tekrarı ve hazırlık sonrası geçen süre paralellik için kalan zamanı tüketti. |

[Rol birleştirme kodu](../../../../skills/agent-workflow-v1-1/scripts/workflow.py#L504) · [Hazır çağrı ve slot kapısı](../../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1903) · [J07 köprüsü](run_agwf.py#L38) · [Aşama ve zaman kanıtı](j07-asama-token-2026-12-02.json)

## Maliyetin karşılığı

- **Gerekçeli kontroller.** Modül sahipliği, çakışan yazıların engellenmesi, girdi ve kabul çıktılarının sabitlenmesi, gerçek oturum kimliğinin tutulması ve belirsiz atamada kör tekrarın önlenmesi uzun veya kesintiye açık işlerde somut değer sağlar. Özellikle bir çağrı başlatıldıktan sonra makbuz kaybolursa kalıcı `uncertain` kaydı önemlidir. J07 çocukları dosya yazmadı ve görev kısa sürdü. Bu yüzden söz konusu güvencelerin sağlayabileceği tasarrufu J07 ölçmedi. [Atama ve makbuz sözleşmesi](../../../../skills/agent-workflow-v1-1/references/operations.md#mechanical-coordination-and-durable-dispatch-n05)
- **Verimlilik sorunu.** Yerel olarak denetlenebilen veya kaydedilebilen işleri ayrı model yanıtlarına dönüştürmek, envanterde tamamlanmış metinleri tekrar taşımak ve taze atama mesajını model üzerinden kopyalatmak küçük bir işte orantısız yük oluşturdu. İlk hedef yerel adımları mevcut `coordination` toplu yolu ve kısa karar sonuçlarıyla yürütmek, atama sınırındaki gerçek native çağrıyı ve kanıtı korumak. J07 zaten `task → prepare → dispatch-start` yerel adımlarını tek araç isteğine topluyor. Sonraki kazanım için modele görünen envanter ve makbuz trafiği azaltılmalı. Ham native envanteri modele girmeden kısa duruma indirmek desteklenen host erişimi gerektirir. Algılanmayan bir native filtreye güvenilmemeli. [Yerel toplu yol ve native sınırı](../../../../skills/agent-workflow-v1-1/references/operations.md#mechanical-coordination-and-durable-dispatch-n05)
- **İzole doğrulama.** Aynı gün ve aynı App Server’da aynı iş yüküyle, envanter veya prompt trafiğinde bir değişkeni tek seferde değiştirerek yeniden ölçmek işlemin etkisini izole eder. Daha uzun ve bağımsız ikinci bir görev, kontrollere harcanan tokenın gerçek eşzamanlılık, daha az yeniden çalışma veya güvenli toparlanma olarak karşılık verip vermediğini gösterir. Bu incelemede yeni model koşumu başlatılmadı. [Mevcut deneyin sınırları](SONUC-2026-12-02.md)

Bu incelemede dört koşumun aşama toplamları ve 35 native yanıtı mevcut sayaçlarla eşleşti. Yerel aday ve çekirdek davranışları için ayrıca `test_candidate_coexistence.py` süitindeki 27 test geçti. Bu süit yaşam döngüsü, koordinasyon ve toparlanma davranışını sınar. Token ve zaman bulguları J07’nin native kayıtlarından gelir. [Aday testleri](../../../../skills/agent-workflow-v1-1/tests/test_candidate_coexistence.py)
