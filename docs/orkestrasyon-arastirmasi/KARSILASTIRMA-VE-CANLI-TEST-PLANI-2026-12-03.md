# Orkestrasyon araçları için teknik karşılaştırma ve canlı test planı

3 Aralık 2026 · Yürütme planı

Önce on aracın mimarilerini ortak eksenlerde karşılaştıracağız, ardından her aracın ayırt edici davranışını gerçek görevlerde ölçeceğiz. AGWF değerlendirmesi, referans sonuçlar sabitlendikten ve güncel yerel sürümü seçildikten sonra başlayacak. Son rapor hangi işi hangi mekanizmanın daha iyi yaptığına, faydanın maliyetine ve bulgunun hangi koşullarda geçerli olduğuna cevap verecek. [Mevcut proje röntgenleri ve iki turlu denetim](YURUTME-2026-12-03.md#proje-başına-iki-turlu-şüpheci-denetim)

Teknik matris ve E00 pilotu tamamlandı. [On aracın teknik matrisi](TEKNIK-MATRIS-2026-12-03.md) · [E00 canlı ölçüm](openai-codex/E00-OLCUM-PILOTU-2026-12-03.md)

## Yürütme sırası ve teslimler

| Adım | İş | Adımın kapanış koşulu |
|---|---|---|
| 1. Teknik matris | On röntgenden mekanizma ve mimari kayıtlarını çıkar. Mevcut iki turdaki karşı örnekleri de taşı. Kanıtı eksik hücreyi açık soruya çevir. | On proje satırı, karşılaştırılabilir özellik kümeleri ve her iddia için kaynak veya deney bağlantısı. |
| 2. Ölçüm pilotu | Doğrudan OpenAI Codex ile E00. Tek ajan ve iki native child koşumunda isteği, yanıtı, mesajı ve terminal sonucu izle. Ayrı kontrolde bir child'ı iptal et. | Her model yanıtı doğru oturuma ve aşamaya bağlanmış, tekrarlı olaylar tekilleştirilmiş ve örnek toplamlar ham kayıttan yeniden üretilebilir. Doğrudan Codex'in proje turu kendi sırasında yapılır. |
| 3. Sıralı canlı testler | Her proje için planlanan normal kullanım ve uygulanabilir hedefli testleri yürüt. Birinci turda normal iş akışını ölç. İkinci turda bulguyu ayırt eden tek değişkenli testi veya olumsuz kontrolü çalıştır. | Proje klasöründe koşum kanıtı, bağımsız kabul, güçlü ve zayıf taraflar, karşı örnekler ve kalan belirsizlikler. Bir sonraki araca geçmeden raporu kapat. |
| 4. On araç sentezi | Teknik matrisi canlı kanıtla güncelle. Örtüşen mekanizmaları yan yana koy ve hangi farkların bağlama bağlı olduğunu yaz. | Eksen başına referans araç, geçerli kıyas koşulları ve AGWF aşamasında sınanacak hipotezler sabitlenmiş. |
| 5. AGWF karşılaştırması | Güncel yerel revizyonu ve çalışan paketi eşleştir. Önce yerel mimariyi güncelle, sonra doğrudan Codex ile dört kollu eşdeğer koşumu, ardından ilgili mekanizma deneylerini yap. | Her hükümde görev, kaynak, bağımsız kalite sonucu, maliyet farkı, nedenin kanıt düzeyi ve karar yer alıyor. |

Adım 1'de mevcut on raporun içeriğini kullan. Davranışı etkileyen bir sürüm farkı veya açık bir teknik soru varsa ilgili çağrı zincirini yeniden incele. Her koşumun kaynak ve paket revizyonu kendi kaydında bulunur. [Ortak protokol](INCELEME-PROTOKOLU.md) · [Proje planları](INCELEME-PLANLARI-2026-12-02.md)

## Teknik matrisin kapsamı

| Eksen | Çıkarılacak teknik ayrıntılar | Karşılaştırma için ilk emsaller |
|---|---|---|
| Görevin yürütülmesi | Kullanıcı girişinden gerçek model isteğine çağrı zinciri, plan ve dispatch sahibi, bağımlılık grafı, worker seçimi, derinlik, anlık ve toplam ajan sayısı, çalışma sınırı. | OpenAI Codex, Oh My Codex, Hermes Agent, T3 Code |
| Oturum ve çalışma alanı | Yeni veya devralınan bağlam, ana ve child kimliği, ayrı süreç veya oturum, dosya sahipliği, proje/worktree sınırı, merge ve çakışma davranışı. | OpenAI Codex, Orca, T3 Code, Rerun |
| Bağlam ve mesajlaşma | Brief içeriği, geçmişin kapsamı, büyük araç çıktısı, alt ajan tesliminin ana ajana dönüşü, tekrar okuma, ilerleme bildirimi, modelin yeniden çağrılması, terminal teslim onayı. | OpenAI Codex, Context Mode, Hermes Agent, Orca, T3 Code |
| Kabul ve yeniden işleme | Kabulü veren taraf, bağımsız test, reviewer girdisi, iş ve commit kapsamı, hatanın tespiti, düzeltmenin aynı veya yeni oturuma devri. | Superpowers, Oh My Codex, T3 Code |
| Kuyruk ve toparlanma | Durable kayıt, iş sahibi ve lease, iptal zinciri, restart, aynı işi iki kez başlatmayı önleyen kimlikler, tamamlanmış sonucun tekrar tüketimi. | Codex++, Orca, Herdr, T3 Code, Rerun |
| Tüketim ve taban maliyet | Ana ve alt ajan aşamaları, istek ve yanıt sayısı, önbellek, harcanan süre, test ve düzeltme maliyeti, ölçüm kapsamı ve sağlayıcı sınırları. | OpenAI Codex temel referans. Mekanizmanın tüketimi için ilgili aracın kendi kontrol kolu. |

Her proje raporunda **mimari akış → durum ve kimlikler → ölçülen davranış → güçlü ve zayıf taraflar → tekrar üretim** sırası kullanılır. Eksen hücresinde mekanizmanın hangi görev için geçerli olduğu ve kanıtın `kaynak`, `yerel kontrollü test`, `gerçek model`, `ölçülemedi` veya `uygulanamaz` durumu yazılır. Bir işlevin birden çok kanıtı varsa hepsi kendi kapsamıyla görünür. Ortak tabloda ürün özellikleri ve görev profili sonuçları yan yana okunur. [On projede ayrıca sınanmış mekanizmalar](MEKANIZMALAR-VE-GERCEK-MODEL-DENEYLERI-2026-12-03.md#iki-turlu-denetimin-deney-planına-etkisi)

## Canlı testlerin tasarımı

**Ürünün normal kullanımı.** Ortak kullanıcı görevi ve harici kabul kullanılır. Ürünün işi kime ve nasıl verdiği, kaç ajan açtığı ve neyi doğruladığı sonuç olarak ölçülür. Ürünün birincil işlevi bir host özelliğini değiştirmekse, normal ürünü aynı host ve yapılandırmanın o özellik etkinleştirilmemiş haliyle karşılaştırırız.

**Tek değişkenli deney.** Aynı başlangıç deposu, kullanıcı görevi, sağlayıcı, etkili model ve effort, model araçlarına erişim, dış kabul, işletim ortamı ve koşum sınırları sabitlenir. Yalnızca test edilen mekanizma değişir. Cache durumu kaydedilir ve eşleşen tekrarlar ters sırayla da çalıştırılır. Aynı sağlayıcı veya model koşulunu sağlayamayan sonuçlar ürün deneyimi ve kalite kıyasına girer. Tüketim farkı bu durumda mekanizmaya atfedilmez. [A/B deneyleri E00–E12](MEKANIZMALAR-VE-GERCEK-MODEL-DENEYLERI-2026-12-03.md#gerçek-model-test-planı)

| Görev | Kontrol ve kabul |
|---|---|
| Küçük tek dosyalı bakım | Aynı dar davranış değişikliği, kapsam dışı dosya değişimi kontrolü ve gizli regresyon örnekleri. Delegasyon ve workflow'un sabit maliyetini gösterir. |
| J07 bölünebilir kod görevi | Validation ve pricing bağımsız çalışabilir, quote ikisine bağımlı. Ortak sözleşme, aynı başlangıç dosyaları ve yedi dış test. Canlı koşullarda dosya yazma veya yapılandırılmış çıktı yöntemi her iki kolda aynı uygulanır. |
| Büyük çıktılı teknik araştırma | Sabit log ve depo anlık görüntüsü. Ortaya yerleştirilmiş kritik satırı, başarısız komutun exit kodunu ve kaynak referansını doğru bulma. Yanlış veya eksik cevap ile yeniden okuma kaydedilir. |
| Kesilen çok adımlı iş | Tekrarlanabilir bir aşamada worker kaybı veya iptal, ara durum kaydı, tamamlanmış işin korunması ve mükerrer yazma/dispatch kontrolü. Fiziksel süreç ve oturum kimliği izlenir. |
| Review ve düzeltme | Kör review için önceden yerleştirilmiş davranış hatası, temiz kontrol ve yanlış kapsam/commit örneği. Kaçan hata, yanlış bulgu, düzeltilen davranış ve ek maliyet. |

Canlı testten önce ilgili bağımsız kabulün düzgün ve hatalı örneklerde ayırt edici olduğunu, çalışma kopyasının temizliğini ve etkili model bilgisinin okunabildiğini kontrol et. Hedef başına önce bir eşlenmiş pilot çalıştır. Son karara etki eden kıyaslarda kol başına en az üç karşılaştırılabilir koşum hedefle, medyan ve aralığı göster. Tek pilotun sonucunu o göreve ve koşuma bağla. Deneme, süre ve harcama sınırlarını koşum setinden önce kayda geçir. Erişimin veya ölçümün kısıtlı olduğu durumda hangi testin eksik kaldığını ve hükme etkisini raporla. [J07 fikstürü](agwf/j07/fixture.py) · [Ölçüm ve kabul protokolü](INCELEME-PROTOKOLU.md#deney-ve-ölçüm)

## Araçların sırası ve ilk testleri

| Sıra | Araç | Normal akış ve ayırt edici kontrol |
|---:|---|---|
| 1 | Oh My Codex | J07 benzeri bağımlı işler ve gerçek worker örtüşmesi. İşçi sayısı ile kritik yolu ölç. Terminal beyanını native worker kimliğine bağla, lease kaybı kontrolünü çalıştır. |
| 2 | Codex++ | Eş profilli işleri sıraya al ve ayrı CLI çağrılarını izle. Kuyrukta iptal ile başladıktan sonra süreç kaybını ayrı denetle. |
| 3 | OpenAI Codex | Küçük görev ve J07 için tek ajan ile native child. Açık brief ve tam geçmiş karşılaştırması, ayrı ara mesaj deneyi ve uçtan uca yanıt sayımı. |
| 4 | Orca | İki gerçek worker ile iş dağıtımı, worktree ve teslim. Yanlış pane teslimi ve restart denetimi. Worker Dock bildirimi ile gerçek model isteğini zaman çizelgesinde ayır. |
| 5 | Context Mode | Aynı hostta büyük logun ham geçişi ile indekslenip hedefli çağrılması. Modele iletilen veri, kaynak doğruluğu, yeniden aramalar ve kritik exit kodu. |
| 6 | Hermes Agent | Bölünebilir işte `delegate_task` ve toplu teslim. Aynı child sonucunun tam veya kısaltılmış ana ajan girdisi olarak etkisini, ortadaki kritik bulgu ve geri okuma ile ölç. |
| 7 | Rerun | Geçici child ve sonucu döndürme. Eşzamanlı yazma, geç hata ve iptal senaryolarında son çıktı ile görev durumunu karşılaştır. |
| 8 | Herdr | Aynı terminal ajanıyla detach ve restart senaryoları. Layout, süreç, native oturum kimliği ve konuşma içi işaretin devamlılığını ayrı doğrula. |
| 9 | T3 Code | Bloklayan ve arka planda görev devri. Tamamlanma bildirimi, terminal sonucu onaylama, ana model isteği ve iptal zincirinin sırasını gözle. |
| 10 | Superpowers | Birden çok benzer değişiklikte uygulama ve bağımsız review. Paketleme etkisini, ilgili diff kapsamını ve yanlış commit kontrolünü ölç. |

Bu tablo ilk canlı önceliği belirler. Tek değişkenli genel mekanizma deneyleri için E00 sonrası ilk sıra **E01 → E03 → E04 → E05**. Küçük ve büyük işler, faydalı erken teslim ve gerçekten gerekli ara mesaj için olumsuz kontroller ilgili adayın turuna eklenir. Ürünün kapsamına girmeyen senaryolar `uygulanamaz` olarak kapanır. [Deney önceliği ve hipotezler](MEKANIZMALAR-VE-GERCEK-MODEL-DENEYLERI-2026-12-03.md#gerçek-model-test-planı)

## Ölçüm ve karar kuralları

- **Kimlik ve aşama.** `koşum → görev → deneme → ana/alt oturum → tur → model yanıtı` zincirini kullan. Hazırlık, brief ve dispatch, worker yürütme, ara mesaj, entegrasyon, kabul/review, düzeltme ve kesinti sonrası tekrar ayrı satırlar. Aşamaya kesin bağlanamayan kullanım için `atfedilemedi` satırı aç ve toplamda göster. Watcher ve bekleme ölçümleri ayrı tutulur.
- **Tüketim.** Ham girdi, cached girdi, cache dışı girdi, çıktı, varsa reasoning alt alanı, çağrı ve yanıt sayısı raporlanır. Sağlayıcının şeması doğrulandığında `cache dışı girdi = ham girdi − cached girdi` kullan. Alt kümeleri ikinci kez toplama. Eksik alanı sıfır yazma. Abonelik kotası, sağlayıcı tokenı ve fiyat tahmini ayrı ölçülerdir. Gerekli sayaçlar olmadan token oranı veya fiyat hükmü çıkarma.
- **Süre ve kalite.** Kullanıcı isteğinden ilk geçerli teslime ve nihai kabule kadar süreyi ölç. Kuyruk bekleyişi, fiziksel eşzamanlılık ve kritik yolu ayrıca göster. Dış test, çıktı diff'i veya hash, kaçan hata, yanlış bulgu ve yeniden işleme sayısını bağla. Çakışan oturum sürelerinin yanında fiilî çalışma aralıklarını kaydet.
- **Başarı maliyeti.** Başarılı koşumların medyanını ve aralığını ver. Karşılaştırma kümesinde ölçülen tüm denemelerin token toplamını kabul edilen görev sayısına bölerek kabul başına tüketimi ayrı göster. Başarısız, iptal ve eksik ölçümlü koşumları adet ve maliyet kapsamıyla koru. Kabul sıfırsa ölçüyü tanımsız, ölçüm eksikse oranı eksik kapsamlı olarak işaretle. Görev ailelerini kendi içinde karşılaştır.
- **Karar.** Kabul koşullarını ve varsa anlamlı süre/maliyet sınırlarını pilot öncesi yaz. Kalite eşitken tekrarlanan ek işin karşılığını kritik yolda, hata oranında veya recovery sonucunda ara. Kalite veya güvenilirlik artıyorsa hangi gözlenen kazanım için ne kadar ek maliyet oluştuğunu ver. Tekrarlanamayan ya da mekanizması izlenemeyen farkı hipotez olarak kaydet.

## Son aşamada AGWF

1. **Yerel sürümü sabitle.** Çalışma ağacı revizyonunu, ilgili yerel değişiklikleri, çalıştırılan skill ve paket manifestini, Codex host sürümünü ve etkili rol ayarlarını doğrula. Tarihsel J07 kayıtlarını hipotez için kullan. Esas kıyas aynı ortamda alınan yeni koşumlardan gelsin. [J07 geçmiş sonuçları](agwf/j07/SONUC-2026-12-02.md)
2. **Dört kolu eşle.** Aşağıdaki kolları küçük görev ve J07 için aynı model/effort ve kabul koşuluyla değerlendir. J07'de eşlenmiş ekip kolları, aynı iş sözleşmesiyle iki alt ajan ve ana entegrasyon kullanır. Goal ya da kabul kipi farkı gerekiyorsa eşit kipi ayrıca dene veya farkı deneyin kapsamına yaz. Önce aynı iş ailesinde mutlak token ve süre farkı, sonra oran ve aşama dökümü gelir.

   | Kol | Görevi kim yürütür? |
   |---|---|
   | Doğrudan Codex, tek ajan | Ana ajan |
   | Doğrudan Codex, ekip | Ana ajan ve native alt ajanlar |
   | AGWF, tek ajan | AGWF yönetiminde ana ajan |
   | AGWF, ekip | AGWF yönetiminde ana ajan ve native alt ajanlar |

   Her geçerli eşlemede `AGWF tek − Codex tek` sabit workflow farkını, `AGWF ekip − Codex ekip` ekipli workflow farkını gösterir. Bu iki farkın farkı ekip modunda ortaya çıkan ek yükü tahmin eder. Bunu kaynak zinciriyle açıklamak için ana ve alt ajan aşamalarını ayrıca karşılaştır.

3. **Ara mesajı ve tüketim sıçramasını ayrıştır.** Önce J07'yi müdahalesiz tekrar et. Validation ve pricing için brief, araç çağrısı, gelen mesaj, yanıt, ilerleme bildirimi ve nihai teslimi eşle. Fazla istek varsa brief içeriği, ara mesaj politikası ve teslim gruplamasını ayrı A/B'lerde değiştir. Doğal tekrar ile zorlanmış mesaj kontrolünü ayrı yorumla. [J07 aşama maliyetleri](agwf/j07/TOKEN-MALIYETI-2026-12-02.md) · [J07 ara mesaj kanıtı](agwf/j07/ARA-MESAJ-INCELEMESI-2026-12-02.md)
4. **Mekanizma emsallerine dön.** Dört kollu karşılaştırmada öne çıkan farklar için on araç sentezindeki ilgili emsali seç. Bağlam tesliminde Hermes Agent ve Context Mode, kabulde Superpowers, terminal tesliminde T3 Code, kuyruk ve kesintide Codex++ veya Herdr, iş bölümü ve izolasyonda Oh My Codex veya Orca ilk adaylardır. Emsalin uygunluğu ortak senaryo ve koşum kanıtına bağlıdır.
5. **Ürün kararını yaz.** Her AGWF hükmünde görev profili, karşılaştırılan mekanizma, kabul sonucu, aşama farkı ve emsal bağlantısı yer alır. Hükümler `koru`, `sadeleştir`, `göreve bağlı etkinleştir`, `uyarla` veya `kanıt eksik` kararıyla kapanır. Uçtan uca maliyet tablosu, mekanizmanın kendi maliyeti ve araştırılması gereken anomali listesi aynı raporda izlenebilir olur.

## Rapor dosyaları

- Ortak teknik matris ve on araç sentezi bu dizinde tutulur.
- Her aracın canlı deney raporu ve temizlenmiş ham koşum kanıtı kendi proje klasöründe tutulur. Kimlik, koşum komutu, giriş ve çıktı referansı, kabul sonucu ve yeniden üretim adımı rapordan erişilir.
- Dört kollu AGWF ölçümü, emsal karşılaştırmaları ve ürün kararları `agwf/` altında tutulur. Mevcut röntgen ve tarihsel J07 kanıtları ayrı tarihli kaynak olarak kalır.

Canlı proje turu **Oh My Codex → Codex++ → OpenAI Codex** sırasıyla başlar ve yukarıdaki aday sırasını izler. Her aracın sonucu kendi klasörüne yazılır.
