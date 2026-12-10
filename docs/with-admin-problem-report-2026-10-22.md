# Yönetici aşaması ön sorun raporu

**Tarih:** 22 Ekim 2026  
**Kapsam:** `C:\Users\Doruk\Desktop\agent-workflow` kaynağı, Codex'te kurulu `agent-workflow-v1-0`, entegre limit watcher ve bu ikisinin kullandığı yerel çalışma ortamı.  
**Aşama:** Düzeltme ve işlev testlerinden önceki durum tespiti. Bu rapor hazırlanırken watcher, kaynak testleri, tarayıcı dosya yüklemesi veya pilot çalıştırılmadı; commit/push yapılmadı.

## Karar ve kanıt sınırı

Önce **yönetici yetkili** oturumda kusurlar yeniden üretilecek, yalnız kanıtlanan nedenler düzeltilecek ve işlevler sınanacak. Yönetici aşaması kabul edilince **aynı paket, aynı komutlar ve aynı geçici test alanı ilkeleri** normal kullanıcı yetkisiyle tekrar sınanacak. Bir yönetici testi, normal kullanıcı kabulünün yerine geçmez.

Bu raporda **doğrulandı** mevcut dosya/komut gözlemini; **önceki olay** geçmiş koşumda görülen ancak bu incelemede yeniden üretilmeyen olayı; **açık** ise henüz sınanmayan davranışı ifade eder. Bir hata kodundan tek başına kök neden veya sorumlu süreç çıkarılmadı.

## Sayım: hata ile açık iş aynı şey değil

Bu raporda **9 kayıt** var. Bunların **2'si henüz kapanmamış hata/belirti** (`W-A01` watcher'ın geçmiş aralıklı `PermissionError` olayı; `W-A03` canlı ortam gözleminin `FAIL` sonucu), **1'i proje klasörü silinince çalışmayı etkileyecek somut paket bağımlılığı** (`W-A08`). `W-A02`, `W-A07` ve `W-A09` **3 doğrulama açığıdır**; test edilmemiş davranışlar hata diye sayılmaz. `W-A05` **politika kısıtı ve başarılı geçici çözümü**, `W-A06` **bekleyen teslim durumu**, `W-A04` ise **önceki koşumda çözüldüğü bildirilen tarihsel tarayıcı ortamı sorunudur**. Böylece dokuz başlık “dokuz doğrulanmış hata” anlamına gelmez.

Bu sayı, mevcut kaynak ve son konuşma kayıtlarından bilinenleri kapsar; bütün gizli/gelecekte ortaya çıkabilecek hataların yokluğunu kanıtlamaz. Bu düzeltmede daha önce atlanan `W-A08` ve `W-A09` eklendi; `W-A04` ve `W-A07` için eski başarılı test kanıtı hesaba katıldı.

## Mevcut sağlam noktalar

- Bu oturumun PowerShell belirteci yüksek bütünlük düzeyinde (`S-1-16-12288`). Ayrı bir `gsudo -i Medium pwsh` süreci `PC\Doruk` kimliğiyle, orta bütünlük düzeyinde (`S-1-16-8192`) açılabildi; o süreçte Administrators grubu *deny-only* idi. Böylece ikinci aşamayı gerçek yükseltilmemiş süreçte yürütmek teknik olarak mümkün. Watcher o süreçte **çalıştırılmadı**.
- Kurulu paketin `manifest.json` SHA-256 değeri dış güven kaydındaki `fb2419a68b762834e42a0bdc30566be4bb5c2912d9f5472b4c267829899c4c3b` ile eşleşiyor. Manifestin listelediği 20 kaynak dosyanın proje ve kurulu paket kopyalarının hash'leri de eşleşti. Bu, mevcut dosya bütünlüğüne ilişkin dar bir doğrulamadır; işlevsel kabul değildir.
- Kurulu skill klasörünün ACL'sinde `PC\Doruk` için miras alınmış `FullControl` izni görünüyor. Bu gözlem, normal belirteçle bütün dosyaların okunup çalıştırıldığını veya watcher'ın durum dosyalarına yazabildiğini henüz kanıtlamaz.

## Sorunlar ve açık riskler

### W-A01 — Watcher sağlık kaydında aralıklı `PermissionError` / WinError 5

**Durum:** Önceki olay; bu rapor sırasında yeniden üretilmedi. **Öncelik:** Yüksek.

Geçmiş koşumda `health.json` atomik değiştirilirken WinError 5 gözlendi ve watcher kapandı. Bugünkü [yazma yolu](../skills/agent-workflow-v1-0/private/limit-watcher/scripts/monitor.py), yalnız Windows hata kodları 5/32/33 için en çok 0,5 saniyelik tekrar denemesi yapıyor; süre dolunca hata yüzeye çıkıyor. [Kaynak testleri](../skills/agent-workflow-v1-0/tests/test_watcher_atomic_write.py), okuyucunun kısa süre sonra bırakmasını ve kalıcı okuyucuda eski dosyanın korunmasını ele alıyor. Bu testlerin varlığı, gerçek koşumdaki engelleyen sürecin kimliğini veya daha uzun kilitlerin çözüldüğünü kanıtlamıyor.

Olası nedenler dosya paylaşım kipi, eşzamanlı okuyucu, antivirüs/indeksleme ya da ACL olabilir; **hangisinin gerçek olaydaki neden olduğu bilinmiyor**. Yönetici haklarının verilmesi Windows dosya paylaşım kilidini otomatik olarak kaldırmaz. Etki: sağlık kaydı güncellenmeyebilir; ölçüm ve durdurma kararının güvenilirliği tartışmalı kalır. Sonraki aşamada gerçek hata zamanı, dosya yolu, ilgili PID/handle, ACL ve watcher stderr/health kayıtları birlikte toplanmalı; yalnızca yeniden üretilebilen nedene yönelik düzeltme yapılmalı.

### W-A02 — Yönetici oturumu normal kullanıcı kusurlarını örtebilir

**Durum:** Doğrulanmış kapsama açığı. **Öncelik:** Yüksek.

Kurulu klasörün bugünkü ACL'si kullanıcıyı içeriyor; geçmişte kullanıcıya erişim vermeyen paket oluşturma/taşıma sorunu bu ACL gözleminde görünmüyor. Fakat kaynak okuma, Python çalıştırma, watcher'ın durum dizinini açması ve `stop` sonrası dosya temizliği **orta bütünlükte henüz uçtan uca sınanmadı**. Klasör ACL'si ile canlı süreç belirteci farklı kanıtlardır. Yalnız yüksek yetkili oturumda geçen bir test, normal kullanımın düzeldiği şeklinde raporlanmayacak. İkinci aşamada komutun gerçekten `S-1-16-8192` ile çalıştığı her koşum makbuzunda kaydedilmeli.

### W-A03 — Python/PATH keşfi tutarsız ve readiness sonucu başarısızdı

**Durum:** Komut çözümlemesi bugün doğrulandı; önceki `FAIL` sonucu yeniden çalıştırılmadı. **Öncelik:** Orta.

Bugünkü PATH'te `python.exe` Codex'in paketli Python'una çözülüyor; `python3.exe` WindowsApps takma adına çözülüyor; bağımsız `pip` komutu bulunmuyor. Önceki canlı ortam gözlemi `python3.EXE` çalıştırma hatası ve eksik `pip` nedeniyle `FAIL` vermişti. [Preflight](../tooling/preflight.py), çıplak ve yapılandırılmış PATH'te `python`, `python3`, `pip`, Node ve diğer araçları tek tek gözlüyor; bu nedenle tek bir bozuk takma ad genel raporu `FAIL` yapabilir.

Bu, paketli `python.exe` ile çalışan v1.0'ın mutlaka bozuk olduğu anlamına gelmez: [README](../README.md) kaynak testleri için Python 3.11+ ve standart kütüphaneyi yeterli görüyor; PATH'te bağımsız `pip` bulunması bu testlerin koşulu değil. Önce readiness sözleşmesinde hangi araçların **zorunlu**, hangilerinin yalnız **ortam bulgusu** olduğu netleştirilmeli. Düzeltme gerekiyorsa WindowsApps korumalı klasörüne müdahale etmek yerine açık yorumlayıcı yolu ve süreç düzeyinde PATH seçimi kullanılmalı. Yönetici ve normal kullanıcı kabukları ayrı ölçülmeli.

### W-A04 — Tarayıcı yapılandırması ile çalışan MCP sürecinin gerçek ortamı ayrışabilir

**Durum:** Önceki olay; 21 Ekim'deki yeniden başlatma ve gerçek dosya yükleme sonrasında **çözülmüş olarak bildirildi**. Bugün tekrar sınanmadı. **Açık hata sayısına dahil değil.**

Önceki kontrolde açık MCP süreci eski `INVISIBLE_MCP_UPLOAD_DIRS` değerini taşıyordu. Codex yeniden açıldıktan sonra önceki konuşmada gerçek dosya seçimi, CSV/JSON yüklemesi ve 50.000 satırlık karşılaştırma başarılı olarak kaydedildi; sonraki kontrolde kullanıcı ve süreç değişkeninin boş olduğu bildirildi. Bu rapor hazırlanırken mevcut **terminal** ortamında değişken görünmedi. Terminalin ortamı, tarayıcı eklentisi sürecinin ortamını temsil **etmez**; bu gözlemle güncel MCP'nin hatalı olduğu iddia edilemez. [Preflight](../tooling/preflight.py) native sayfa/dosya/yükleme kabulünü özellikle `GAP` bırakır. Yeni yönetici ve normal kullanıcı kabulünde gerçek MCP akışı tekrar sınanmalıdır, fakat geçmişte çözülen durum halen açık hata gibi sunulmamalıdır.

### W-A05 — `blocked by policy` ile Windows erişim reddi ayrı engeller

**Durum:** Doğrulandı. **Öncelik:** Tanı için yüksek.

Normal yetkili süreç açma araştırmasında geçici Görev Zamanlayıcısı komutu **çalıştırılmadan** `blocked by policy` ile reddedildi; görev/dosya oluşturulmadı. Daha dar `gsudo -i Medium` çağrısı başarılı oldu. Bu olay, Windows'un `Access is denied` sonucu değil, komut yürütme katmanındaki bir ret. Yönetici olmak politika retlerini çözmeyebilir; aynı hata dizgesiyle farklı yolları art arda denemek neden analizi sayılmaz. Sonraki kayıtlarda komut, katman (politika/Windows ACL/paylaşım kilidi/uygulama), gerçekleşen yan etki ve alternatif yöntem ayrı tutulmalı.

### W-A06 — Kaynak, kurulum ve teslim durumu birbirinden ayrılmalı

**Durum:** Doğrulandı. **Öncelik:** Orta.

Git çalışma ağacında 12 dosyalık değişiklik **staged** ve henüz commit edilmemiş durumda; yeni `tooling/` araçları ve testleri bu grupta. Kurulu skill manifestindeki 20 dosya kaynakla eşleşiyor, ancak `tooling/` depo aracıdır ve kurulu skill manifestinin parçası değildir. Bu nedenle “kurulu paket eşleşiyor” sonucu yeni araçların çalıştığını kanıtlamaz. Bu rapor için kaynak testleri veya üretici kapısı yeniden koşturulmadı. Sonraki yönetici aşamasında hangi commit/çalışma ağacı, hangi kurulu manifest ve hangi test çıktısının eşleştirildiği tek makbuzda tutulmalı; kod değişirse manifest yeniden üretilip kurulum doğrulanmalı.

### W-A07 — Watcher yaşam döngüsü ve limit kararı için canlı kabul eksik

**Durum:** Kısmen sınanmış; bugünkü manifest altında kapsamlı canlı kabul ve normal kullanıcı tekrarı açık. **Öncelik:** Yüksek kabul ölçütü.

Önceki temizlik koşumunda kurulu skill proje dışındaki boş klasörden başlatılmış; sağlıklı örnek, yenileme, durdurma ve PID çıkışı başarılı bildirilmişti. Kaynak testleri **246/246**, araç testleri **105/105** ve üretici kontrolleri iki kipte **188'er** testle geçmişti. Bu geçmiş sonuçlar yok sayılmamalı. Ancak o koşum, aralıklı `PermissionError` nedenini, kullanım alınamadığında gerçek canlı kurtarma akışını, %20 eşiğini, lease sona ermesini ve **orta bütünlük düzeyindeki** davranışı birlikte kanıtlamadı. Yönetici aşamasında bu eksikler ayrı geçici koşumda sınanmalı; `stop` sonrasında durum metni, süreç çıkışı ve sahiplik kaydı birlikte doğrulanmalı. Aynı dizi daha sonra normal kullanıcıda yürütülmeli.

### W-A08 — Kurulu skill, paket dışındaki depo araçlarına yönlendiriyor

**Durum:** Kaynakta doğrulanmış paket/iş akışı bağımlılığı. **Öncelik:** Proje klasörü silinmeden önce yüksek.

Kurulu skill'in [bağlam rehberi](../skills/agent-workflow-v1-0/references/context.md) `tooling/render-active-run.py` ve `tooling/check-producer.py` komutlarını, [ölçüm rehberi](../skills/agent-workflow-v1-0/references/measurement.md) ise `tooling/extract-usage.py` komutunu kullanıyor. Üç dosya bugün proje deposundaki `tooling/` altında bulunuyor; kurulu skill'in 20 dosyalık manifestinde **yok**. Dolayısıyla temel `candidate.py` ve watcher proje dışında çalışsa bile belgelenmiş bağlam üretimi, üretici kontrolü ve kullanım çıkarımı, proje klasörü silindikten sonra yalnız kurulu skill ile çalışmayacak. GitHub'a kaynak göndermek dosyaları korur, fakat yerel kurulu skill'e otomatik olarak eklemez. Bu, silme öncesinde açık bir dağıtım kararı ve sonra temiz checkout/kurulum doğrulaması gerektirir. Çözüm seçenekleri: gerekli araçları pakete katmak veya bu işlevlerin açıkça bir kaynak checkout'u gerektirdiğini yazıp checkout yolunu sürdürülebilir biçimde sağlamak. Bugün hiçbir seçenek uygulanmadı.

### W-A09 — Tarayıcıda otomatik smoke ve eşzamanlı okuma kanıtı yok

**Durum:** Doğrulama açığı; v1.0 çekirdeğinde kanıtlanmış kusur değil. **Öncelik:** Tarayıcı kabulü için orta; pilot bu raporun dışında.

21 Ekim'de gerçek dosya seçicisiyle manuel CSV/JSON karşılaştırması ve art arda dosya değiştirme başarılı bildirilmişti. Ancak iki dosya okumasının **gerçekten çakıştığı** yarış senaryosu kanıtlanmadı. Son temizlikte eski RehberLab'e sabitlenmiş `preflight --browser` yolu kaldırıldı; onun yerine tekrarlanabilir yeni native tarayıcı smoke testi oluşturulmadı. Bunlar iki ayrı sınırdır: manuel yükleme çalışmış olabilir, fakat otomatik regresyon ve eşzamanlı okuma güvenliği bundan çıkmaz. RehberLab uygulaması artık proje kaynağında bulunmadığından yarış senaryosu bugünkü v1.0 watcher hatası diye sınıflandırılmamalı; tarayıcı kabulü veya ilgili uygulama yeniden ele alındığında ayrıca test edilmelidir.

## Yönetici aşaması: düzeltme ve kabul sırası

1. **Başlangıç makbuzu:** Yüksek bütünlük belirteci, kaynak revizyonu ve staged değişiklikler, kurulu manifest hash'i, yorumlayıcı yolları ve watcher'ın başlangıç PID/durumunu kaydet. Mevcut koşum varsa onun sahipliğini doğrulamadan yeni koşum açma.
2. **Hata ayrımı:** `PermissionError` tekrarında hata anındaki yol/işlem/PID ve paylaşım durumunu topla. `blocked by policy` olayını Windows ACL sorunu olarak sınıflandırma. `python3` takma adı ve `pip` bulgusunun hangi gerçek kabul koşulunu etkilediğini ayır.
3. **Hedefli düzeltme:** Yalnız kanıtlanan kusurları değiştir. Değişen paket dosyaları için yeni build/manifest ve kurulum eşleşmesini doğrula. Kalıcı PATH/WindowsApps izin değişikliği ancak ayrıca gerekli olduğu kanıtlanırsa değerlendirilsin.
4. **Yönetici doğrulaması:** Kaynak ve `tooling/` testleri, preflight, watcher yaşam döngüsü ve eksik hata yolları, native tarayıcı açma/dosya yükleme çalıştırılsın. Paket dışındaki üç araç için silme sonrası kullanım kararı ayrıca doğrulansın. Her başarısızlık için ilk hata ile sonraki yan etkiler ayrı kaydedilsin. Watcher kapatılıp sahip olunan PID'nin çıktığı doğrulansın.
5. **Yönetici kabul kapısı:** Kaynak/kurulum eşleşmesi, ilgili testlerin geçmesi, açıklanmamış `PermissionError` kalmaması, paket dışı araçlar için uygulanmış karar, eksik native kabulün açıkça işaretlenmesi ve geçici süreçlerin kapanması. Bir testin yönetici altında geçmesi normal kullanıcı aşamasını atlatmaz.

## Normal kullanıcı aşaması: karşılaştırma

Yönetici aşaması kabul edildikten sonra `gsudo -i Medium` ile yeni `pwsh` açılacak. `PC\Doruk`, `S-1-16-8192` ve Administrators *deny-only* bilgisi **test sürecinin içinde** tekrar doğrulanacak. Aynı sabitlenmiş paket, geçici proje sınırı, yorumlayıcı ve test dizisi kullanılacak; sonuçlar yönetici makbuzuyla karşılaştırılacak. Fark çıkarsa ilk ayrım ACL/miras, profil ve PATH, MCP süreç ortamı, dosya paylaşım kilidi ve politika katmanı arasında yapılacak. Normal kullanıcı aşaması tamamlanana kadar “normal kullanımda düzeldi” denmeyecek.

## Bu raporun sınırı

Bu belge pilot veya fayda testlerini başlatmaz; GitHub'a yazma ya da kurulumu değiştirme kararı değildir. `W-A01` için engelleyen okuyucu/süreç, `W-A07` için kalan canlı watcher durumları ve `W-A08` için dağıtım kararı henüz bilinmiyor. Sonraki aşamada ölçülen sonuçlar bu dosyaya olay sonrası eklenmeli veya ayrı tarihli sonuç raporunda açıkça bağlanmalı; önceki başarılı testler de bugün çalıştırılmış gibi sunulmamalı.

## 22 Ekim düzeltme incelemesinde bulunan ek kayıt

**W-A10 — Çekirdek `state.json` değiştirmesinde WinError 5.** Yukarıdaki ilk sayım, raporun hazırlandığı andaki **dokuz** kaydı anlatır; bu ek kayıtla bilinen başlık sayısı **ona** çıktı. 13 Ekim 2026 04:33 UTC tarihli koşum kaydında `workflow finish` sırasında `state.json.tmp-* -> state.json` değiştirmesi `WinError 5` ile reddedilmiş; görev diskte `running` kalmış. Bu olay watcher'ın `health.json` hatasından ayrı bir çekirdek yazma yoludur. Kaynakta çekirdek `write_json()` var olan dosyayı `os.replace()` ile değiştirirken, aday girişinin `check_binding()` işlemi aynı durum dosyasını normal Python okumasıyla açıyordu. Windows'ta bu paylaşım kipleri eşzamanlılıkta çakışabilir; tarihsel anda hangi tanıtıcının açık olduğu ayrıca kaydedilmedi. Bu nedenle olayın tam süreç kimliği kanıtlanmış sayılmaz. Düzeltme ve doğrulama [sonuç raporunda](with-admin-fix-results-2026-10-22.md) ayrı ele alınır.
