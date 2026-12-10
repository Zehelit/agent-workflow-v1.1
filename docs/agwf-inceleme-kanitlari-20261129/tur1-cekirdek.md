# AGWF v1.1 çekirdek ve koordinasyon incelemesi

## İncelenen sürüm ve kanıt

İnceleme birimi, `C:/Users/Doruk/.codex/workflow-releases/agent-workflow-v1-1/packages/59b2ef20b460992b412ba6c06257feb5624a0ec8db0806ec1d11db47a4bcbc25/agent-workflow-v1-1` altındaki kurulu adaydır. Aşağıdaki yollar bu dizine göredir. Bu tur paket kodu ve sözleşmeler üzerinde statik okumadır. Belirtilen sonuçlar ilgili dalların ve veri akışının izlenmesinden çıkarılmıştır. Canlı Goal geçişi, alt ajan başlatma, kota ölçümü, disk hatası veya saldırı senaryosu çalıştırılmadı.

Önceki paket pininde tamamlanan tam okumanın kullanılabilirliğini, güncel kurulu kopyadaki yedi dosyanın her birini tekrar hashleyip önceki kurulu kopyanın aynı dosyasıyla eşleştirerek doğruladım. Yedi karşılaştırmanın yedisi eşit çıktı. Bu tespit rol konfigürasyonuna veya paketin geneline genişletilemez.

| Kurulu dosya | Satır | Güncel SHA-256 |
| --- | ---: | --- |
| scripts/workflow.py | 1933 | `743d541ed7baa27ffa9adbb2bd54b9861bb5ec884856b4a2ba337a84a0da3911` |
| scripts/coordination.py | 186 | `33725ee38112221c1e15a508713ed46c5ec691f8021f0217a74f653ae58af7a3` |
| references/commands.md | 135 | `3cac79ed7c0fd6dd4959aa592b3b1cfaad1a2c072ff945323691a66d3545dd98` |
| references/context.md | 31 | `927c577ffb0da8e0534f402328920e278b32b9cba2c30b6f498d1313cd8ddceb` |
| references/operations.md | 172 | `b8a4f37e15edcab9b23fe1c8c2550497278ff0297923962685aead72698ba188` |
| tools/render-active-run.py | 39 | `d10492e5c153cd38d92234405314c70e340a7a9443f065759634b5c5ae9d06d3` |
| scripts/candidate.py | 758 | `1f2b3595f6c30979f4edb52451356a426030d89c7c6e63a16209372023cc9c12` |

İlk beş dosya baştan sona okundu. Renderer dosyası tam, candidate girişindeki bağlama, ilk başlangıç, sorgu, komut yönlendirme ve hata üretme dalları ilgili iddiaları sınamak için incelendi. Eski görev raporları, başka sohbetler ve başka geliştirme kopyaları kaynak olarak kullanılmadı.

## Tanım ve dal kapsamı

| Dosya ve satırlar | İzlenen işlevler ve sözleşme |
| --- | --- |
| workflow.py 1–295 | Sabitler, hata türleri, `json_value`, `strict_json`, alan yolu, kesin türler, zorunlu ve isteğe bağlı alanlar, komut şeması, komut ve koşul doğrulaması. Ham sağlayıcı verisi ile tipli ölçüm alanlarının sınırı. |
| workflow.py 296–478 | `native_inventory`, proje içi sınır, bağlantı ve kaldırma kontrolleri, dosya özeti, Windows paylaşımlı okuması, ReplaceFileW, kontrollü hata noktaları, geçici JSON'un tekrar okunması ve atomik yayımlama. |
| workflow.py 479–595 | Rol belgeleri ve model/effort kuralları, gömülü limit rolü, kullanım aralığı ve eğim hesabı, görev ve durum hash'leri, kabul bağımlılıkları ve dosya hash haritaları. |
| workflow.py 596–849 | Saklanan schema2 durumunun alanları, görevler, döngüler, bağımsız inceleme, sağlık ölçümü, checkpoint işaretçileri, yetki ve kaynak kronolojisi, geçersiz kılma, native bağlama ve teknik devam kayıtları. |
| workflow.py 850–1009 | Host devam olayı, açık kullanıcı durdurması ve kaynak bekleme, native kimlik eşlemesi, run/dosya erişimi, envanter makbuzu, tazelik, iş sahipliği ve bağımsız kabul projeksiyonu. |
| workflow.py 1010–1192 | Seçici bağlam projeksiyonu, engeller, evidence manifesti, özetin tekrar hesaplanması, güncel çalışabilirlik, kaynak alıntısı ve zaman sırası, Goal kimliği/tazeliği, kayıt defteri. |
| workflow.py 1193–1368 | Girdi ve inceleme hedeflerinin sabitlenmesi, transitif bağlantılar, değişikliklerin yayılması, çıktı pinleri, alt görev yazım istisnası, checkpoint özeti ve iki nesil saklama. |
| workflow.py 1369–1484 | Kaynak doğrulaması, kilit, işlem kopyası, yalnızca geçersiz kılmanın özel kaydı, durum değişikliği sonrası yayımlama, ilk bağlama, açık yetkiyle aktivasyon ve durum sorgusu. |
| workflow.py 1485–1617 | Yetki gözlemi ve Goal yenileme, kullanım/yeniden ölçüm, envanter kaydı, sahiplenilen yazılar, görev kaydı, kapasite, rol/model seçimi, hazırlanan ayrık alt ajan mesajı ve niyet kimliği. |
| workflow.py 1618–1737 | Seri kayıt, çağrı öncesi belirsiz durum, başarısız çağrı, gerçek sonuçla veya çalışmadığı gözlemiyle uzlaştırma, bağımsız inceleme, kabul/ret, iptal ve durdurma. |
| workflow.py 1738–1933 | Snapshot, haricî geri yükleme, halt, teknik/native/doğrudan devam, eski görevlerin kapanması, compaction ve completion, rol seçimi, doğrudan CLI kullanımı için ret. |
| coordination.py 1–73 | Batch ve kaynak parmak izi, run içindeki journal yolu, kısa çıktı, oturum kimlikleri, `seen` ile tekrar bastırma, adım doğrulaması ve salt dosya okuma. |
| coordination.py 74–146 | En fazla 64 sıralı adım, iki farklı kilidin görevleri, pending/applied/failed yazımları, çekirdekten ayrı commit, farklı isteğin aynı ID ile reddi, yarım journal'a dönüş ve yükleme kontrolleri. |
| coordination.py 147–186 | Makbuzu uzlaştırma batch'ine dönüştürme, girdi şeması, kısa sonuç ve doğrudan aday CLI kısıtı. |
| commands.md 1–58, 59–111, 113–135 | JSON/alan/hata sözleşmesi, komut listesi, usage, desteklenen pinned giriş, schema2, typed girdi ve kaynak kronolojisi. |
| context.md 1–13, 15–31 | Özet girdileri, engeller ve yeniden hesaplama, execution/acceptance ayrımı, bağımsız doğrulama, kaynak geliştirme kapısı ve ölçüm sınırı. |
| operations.md 1–22, 23–84, 85–146, 148–172 | Kurulum/çağrı bağlamı, watcher ve role dayalı dispatch, başlangıç ve devam yolları, kullanıcı kaynağı, durdurma/kurtarma, koordinasyon journal'ı, kurulum/güncelleme. |

## Bulgular

### 1. Önceki checkpoint, yeni görevler arşivlenmeden compact işlemine izin veriyor

**Yüksek.** `workflow.py:1740–1757` snapshot anındaki görev yazılarını ve o andaki state'i kaydeder. `1335–1350` içindeki `verify_checkpoint(current=True)`, snapshot kopyasındaki state hash'ini kendi manifestiyle ve manifestteki dosyaları canlı diskle karşılaştırır. Kontrol, güncel state'teki terminal görevleri veya geçersiz kılma kayıtlarını arşivde aramaz. `1886–1895`, bu başarıdan sonra güncel görev sözlüğünü boşaltır ve geçersiz kılma kayıtlarını kaldırır. Bu, hemen üst satırdaki “verified checkpoint ... retains both” açıklamasıyla çelişir.

Normal bir örnek, snapshot alındıktan sonra bir salt-okuma görevinin oluşturulup tamamlanması veya iptal edilmesidir. Önceki manifestteki dosyalar değişmediyse compact'in korumaları geçebilir. Tek olan yeni görev sonucunun güncel state'ten silinmesi mümkündür. Önceki snapshot'tan sonra başka bir dosyaya yazıldıysa aynı kapsam boşluğu `complete` dalındaki “current” checkpoint sonucunu da etkiler. `candidate.py:584–590` doğrudan iş akışını motora aktarır. `operations.md:142–146` arşivleme ve güncel dosya kontrolü beklentisini açıklar.

**Sınır.** Son görev sonuçlarından sonra alınmış yeni snapshot bu sırada veriyi içerir. Ayrıca bir koordinasyon journal'ı veya başka haricî kayıt aynı bilginin kısmını koruyabilir. Koddan çıkarılabilen etki, ilgili checkpoint arşivinde ve güncel state'te kayıt garantisinin kalkmasıdır. Dar düzeltme, silinecek kayıtların arşivde birebir bulunduğunu ve güncel yazı yollarının manifest kapsamına girdiğini doğrulamak veya compact öncesi bu kapsamda yeni snapshot üretmektir.

### 2. Belgelenen bağlam üreticisi kurulu run'ın gerçek state yolunu seçemiyor

**Yüksek, seçici bağlam özelliği için.** `operations.md:3` ve `candidate.py:91–100,151–158` gerçek run'ın `<project>/.agent-workflow-v1-1/runs/<run-id>/state.json` içinde olduğunu gösterir. `context.md:3–9` kurulu kullanım için `tools/render-active-run.py` gösterir. Bu aracın `16–27` satırları run kimliği veya state alanı almadan `Workflow(project, codex_home, ...)` çağırır. `workflow.py:887–899` varsayılan olarak `<project>/.agent-workflow-v1-1/state.json` açar. Normal yeni bir run bu yolda state üretmez. Eski düz state mevcutsa üretici yanlış çalışmanın özetini okuyabilir. `workflow.py:1105–1124` altındaki gerçek hazırlama karşılaştırması doğru run'da çalışır ve yanlış özeti geri çevirebilir.

**Sınır.** Çekirdek API'ye doğru `state_base` verilmesi mümkündür. `current_context` seçeneği olmadan yapılan normal dispatch bu üreticiye ihtiyaç duymaz. Belgelenen CLI için gereken düzeltme, pinned run kimliği ve bağlamıyla aynı motoru kurmak ve proje kökünü dosya yolları için korumaktır.

### 3. İlk başlatma hatasını izleyen durum sorgusu, aynı işlemin tekrarını engelleyebiliyor

**Yüksek, başlangıç öncesi state bulunmadığı koşulda.** `candidate.py:509–510,620–631,647–669` ilk başlangıç girişiminde önceki state parmak izini kaydeder. Dosya yoksa değer null'dır. Aynı işlemin tekrarında `519–533`, mevcut parmak izinin bu kayda tam eşitliğini ister. `workflow.py:1391–1400,1478–1484` içinde yeni run'da çalıştırılan salt durum sorgusu, `inactive` cevabını üretir ve komut sonunda başlangıç state'ini diske yazar. Dolayısıyla araya yalnızca `workflow status` girdiğinde null değerinin yerini bir dosya hash'i alır. Doğrulama aynı kimlik ve korunmuş attempt pinine sahip tekrarı reddeder. `commands.md:86` durum sorgusu için zaten etkinleştirilmiş state gerektiğini söyler. Desteklenen giriş `candidate.py:584–590,743–746` bu koşulu koymaz.

**Sınır.** İlk denemeden önce zaten aynı dosya varsa içerik aynı kaldığı sürece hash değişmez. Yalnızca watcher durumunu okumak çekirdeğin bu state yazma yolunu kullanmaz. Düzeltme, başarılı gözlem komutlarında state'i yalnızca gerçekten değişmişse yayımlamak ve ilk salt sorgunun eksik state oluşturmasını önlemektir.

### 4. Sağlam yedekten dış dizine kurtarma, canlı projedeki yolun bugünkü türüne bağlı

**Orta.** `workflow.py:1776–1789` dış aktarıma `verify_checkpoint(s)` ile, varsayılan `current=False` olarak başlar. Buna karşın `1345–1349` manifestteki her ad için koşulsuz `self.file(name)` çalıştırır. `907–923` bu ad artık bir dizinse veya dosyanın birden çok sabit bağlantısı varsa durur. Böylece checkpoint kopyası ve hedef dizin sağlam olsa dahi, snapshot'ta dosya olan bir yol canlı projede dizine dönüştüğünde dışarıya kurtarma engellenir. `operations.md:146` yeni dış hedefe kopyalamayı tanımlar.

**Sınır.** Yolun yalnızca silinmesi veya sıradan dosya olarak içeriğinin değişmesi aynı reddi doğurmaz. Restore yine arşiv içi dosyaları, yol sınırlarını ve dış hedefi doğrulamalıdır. Kaynak yolun bugünkü canlı türüne bakma ihtiyacı `current=True` ile yapılan karşılaştırmada anlamlıdır.

### 5. Tazelik penceresi içinde daha eski bir gözlem, yenisinin üstüne yazılabiliyor

**Orta.** `workflow.py:925–937,1548–1550` envanter yaşını 60 saniye ile sınırlar, ancak önceki `inventory.at` ile karşılaştırmaz. `1507–1540` kullanım verisi için 300 saniyelik pencereyi kontrol eder, ancak yeni kaydın var olan `usage.at` sonrasında olmasını şart koşmaz. `532–554` pozitif süre olmadığında eğimi sıfıra indirir ve tahmini kalan süreyi kaybeder. Dolayısıyla doğru fakat teslimi gecikmiş bir ölçüm, en güncel envanteri veya trendi geriye götürebilir. Aynı motor Goal gözlemlerinde bu sırayı `1493–1503` ile denetler.

**Sınır.** Ana koordinatör gözlemleri her zaman zaman sırasıyla teslim ederse bu yol oluşmaz. Bu sonuç çekirdek `usage` ve `inventory` kayıtları içindir. Watcher'ın kendi makbuz tekrarı kontrollerinin veya daha önce kilitlenen bir SAVE kararının aşıldığı ileri sürülemez. Düzeltme, eski gözlemin etkisiz veya açık hatalı sonuç vermesini ve aynı zamandaki farklı verinin davranışını tanımlamaktır.

### 6. Bir görevin beklenen bağımlılığı, başka bir hazır görevin özetli hazırlığını durdurabiliyor

**Orta, isteğe bağlı özet protokolünde.** `workflow.py:1057–1080` tüm görevler için kabul edilmeyen bağımlılıkları genel engel listesine koyar. `1105–1124` seçilen görevi ve onun bağımlılık zincirini ayırmadan bütün listenin boş olmasını ister. Örneğin önce A, sonra henüz tamamlanmamış A'ya bağlı B önceden kaydedilmişse, A kendi başına hazır olsa bile B'nin beklemesi A'nın özetli hazırlanmasını engeller. Dolayısıyla renderer yolunun düzeltilmesi tek başına bu sıradaki sorunu çözmez. `context.md:7–11` bekleyen bağımlılıkları görünür kılmayı tarif eder. Sorun bunların görünmesi ile çalışmaya izin vermenin aynı global denetime bağlanmasıdır.

**Sınır.** Bu davranış en katı özet kabul politikasının bilinçli sonucu olabilir. Özet seçeneği kullanılmadan yapılan normal prepare, `1583–1586` uyarınca seçili görevin bağımlılıklarına bakar. Görevlerin sırayla atanması da bu örneği önler. Kasıt bütün proje için engel saymaksa belgede bu sıra kısıtının açıkça belirtilmesi gerekir.

### 7. Komut tablosu ile desteklenen girişin gerçek sözleşmesi ayrışmış

**Düşük, entegrasyon yapanlar için somut.** `commands.md:61,71` envanterin isteğe bağlı alanı olmadığını söyler. `workflow.py:260,1639–1641,1682–1686` ve `operations.md:156–159`, journal'lı dispatch ve geç başarı uzlaştırması için envanterin `observation` alanını zorunlu kılar. `commands.md:63–86` ana komut tablosunda `dispatch-start` satırı yoktur. `commands.md:76` reconcile için yalnızca `no_owned_work_running=true` yolunu listelerken çekirdek aynı komutta false ve gerçek makbuzla geç başarıyı destekler. `commands.md:15–35` helper hataları için çıkış 1 tanımlar, desteklenen `candidate.py:749–755` ise yakalanan hatalarda 2 döndürür ve kod bulunmazsa `CANDIDATE_REFUSED` kullanır. `commands.md:100–111` doğrudan workflow girişi yerine pinned candidate girişini mecburi tutar.

**Sınır.** Ayrıntılı operasyon rehberi journal'lı dispatch alanlarını açıklıyor. Böylece akış uygulanabilir, fakat ana tablonun kendisini eksiksiz sayan entegrasyon alanları veya hata çıkışını yanlış yorumlar.

## İyi korunan noktalar ve doğrulama sınırları

- `workflow.py:90–112,280–288,1414–1435` aynı isimli JSON alanlarını ve sonlu olmayan sayıları reddeder. Komut semantiği özel kopyada yürür. Tanımlı input invalidation dışındaki semantik reddin yarım durum değişikliğini çağırana taşıması önlenir.
- `workflow.py:1204–1219,1287–1333,1703–1729` bağımsız kabulü üreticinin revizyonu, dosya hash'leri, farklı oturum ve denetçi kaydıyla ilişkilendirir. Native çalışmanın bitmesi tek başına kabul geçişi oluşturmaz.
- `coordination.py:104–136` niyet ile sonucu ayrı yazar. Diskte kalan pending/failed kaydı, aynı batch ID ile yeniden denendiğinde `97–102` tarafından çalıştırılmadan döndürülür. Native işlem ve journal tek transaction olmadığı için belirsiz sonucu yorumlamak ana koordinatörün işidir.
- `workflow.py:1738–1775` snapshot'ı geçici dizine gerçekten geri kopyalar ve hash'leri doğrular. Üstteki birinci bulgu arşivin oluşturulduğu andaki byte bütünlüğünü değil, sonraki görevlerle kapsam eşleşmesini ilgilendirir.
- Belgelerde gerçek sağlayıcı makbuzlarının doğruluğunu ve kullanıcı kaynaklarının anlamını ana koordinatörün doğruladığı belirtilir. Statik incelemeden alt ajanın efektif modeli, gerçek kota, çökme anındaki dosya sistemi dayanıklılığı veya canlı kullanım başarısı çıkarılamaz.
