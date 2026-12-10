# AGWF v1.1 kurulum öncesi uygulama ve test planı

**30 Kasım 2026 · Uygulama, kullanıcı bu çalışma için Goal’u başlattığında açılır.** Plan, açık sorunlar raporundaki yedi maddeyi kapsar. İlk aşama dört P0 maddesidir. P1’e ancak P0 kabulü tamamlandığında geçilir. Yerel aday ve ayrılmış deneme ortamları kullanılır. Canlı kurulu pakete geçiş ve GitHub işlemleri ayrı onay gerektirir. [Açık sorunlar raporu](../reports/agwf-sinama-20261129/KURULUM-ONCESI-ACIKLAR-20261130.md)

## Başlangıç ve yürütme kuralları

- Başlangıçta çalışma ağacını, aday ve kurulu manifestlerin SHA-256 özetlerini, ilgili checkpoint’leri ve son test kanıtlarını kaydet. Goal’süz koşumun `complete` ve teslimin `accepted` olduğunu yeniden oku. Bu koşumu referans olarak koru. Yeni deneyleri geçici kopyalarda veya ayrılmış test koşumlarında yap.
- Her açık için önce eski davranışı üreten en küçük sınamayı çalıştır. Düzeltmeden sonra aynı sınamayı ve ilgili karşı koşulu tekrarla. Bir kanıt geçerli kalıyorsa aynı cihaz veya bağlantı denemesini yeniden koşturma. Kaynak değişikliği sonrası son kabulü tek aday manifestinde topla.
- Geçerli `SAVE_AND_STOP` geldiğinde yeni iş, alt ajan ve test başlatma. Checkpoint ve mevcut kanıtı kaydet, yalnız sahipli süreçleri durdur ve turu bitir. Gerçek kotayı tüketmeden önce kontrollü düşük kota girdisi kullan. Canlı kotayı izleyen sınamalarda güncel native makbuzu kullan.
- Bir P0 maddesi konak veya izin nedeniyle ilerleyemezse ilk engeli, hata kodunu ve kanıtı kaydet. Bağımsız P0 işlerine devam et. Engellenen kabulü açık tut ve P1’e geçme.

## P0 · Uygulama ve kabul sırası

| Sıra | Uygulama | Test ve kapanış ölçütü |
|---|---|---|
| **1 · Masaüstünde güvenli kapanış** | Mevcut `SAVE_AND_STOP` ile yeni işi kapat, checkpoint’i doğrula ve sahipli watcher’ı durdur. Goal varsa aynı kayıtlı Goal’u mevcut tur bitmeden beklet. Goal’süz koşum yerel kapanışla biter. Masaüstünün kendi Codex yürütülebilirini, aynı Codex profilini ve tam sohbet, Goal ve tur kimliğini kullan. Pencere odağını koru. | İki kipte kontrollü SAVE sinyalinden sonra yeni iş ataması reddedilir, watcher çıkar ve checkpoint geri yüklenir. Aktif tur normal şekilde `completed` olur. Goal’lü kipte aynı Goal beklemede kalır. Son `turn/completed` olayından itibaren en az 6 saniye boyunca yeni native tur ve yeni model isteği görülmez. Yanlış tur, uyuşmayan sohbet ve önceden durdurulmuş Goal vakalarında hedef dışı durum korunur. |
| **2 · Kapanış sonrası geri yükleme** | Geçici kopyada canlı `complete/accepted` ile daha eski checkpoint’teki `stopping/running` farkını yeniden göster. Son kabulden sonra üretilen geri yüklenebilir kapanış kaydında koşum kimliği, görev ve doğrulayıcı kayıtları, kabul edilen revizyonlar ve çıktı hash’leri birlikte saklansın. Yarım kalan yazmada bir önceki geçerli checkpoint korunmalı. | Son kaydı yeni bir dizine geri yükle. Kaynak koşum, kabul, revizyon ve dosya özetlerini karşılaştır. Arşiv işlemi son kabulü korur. Manifest veya durum kopyası bozulduğunda işlem reddedilir. Kapanış kaydının yazımı yarıda kesilirse önceki checkpoint geri yüklenebilir. |
| **3 · Watcher regresyonu ve kayıptan sonra tek atama** | Önce dört başarısız watcher testini ayrı çalıştır. Sağlık, lease ve heartbeat ayrımını, sağlık geçmişini, süresi dolan kota istisnasını ve izole gerçek worker sağlığını karşılaştır. Gerekirse üretim kodunu veya eski test düzeneğini eldeki kanıta göre düzelt. Sonra checkpoint’i olan bir deneme koşumunda sadece ona ait watcher’ın beklenmedik çıkışını sına. | Watcher grubu bütünüyle geçer. Taze makbuz aynı epoch’ta lease’i uzatır, aynı makbuzun tekrarı bitişi uzatmaz. Geçerli SAVE veya belirsiz eski worker varken yeni iş açılmaz. Goal’lü ve Goal’süz kurtarma sınamalarında eski PID’nin çıkışı, tek yeni sağlıklı epoch, checkpoint korunumu ve her koşumda yalnız bir native atama sırasıyla kaydedilir. İş sonunda bağımsız kabul ve watcher çıkışı doğrulanır. |
| **4 · Tek adayla tam regresyon ve normal kullanıcı kurulumu** | İlk üç maddenin düzeltmelerinden sonra tek bir aday derle ve manifest özetini sabitle. Depodaki iki test grubunu çalıştır. Aynı paketi yalnız ayrı deneme kökünde normal Windows kullanıcısıyla kur. Başarısız aday güncellemesi ve eski koşumun kendi pin’inden açılması için geçici kopyalar kullan. | İki test grubunun tam özeti, derleme ve kurulum kanıtları aynı aday özetiyle ilişkilendirilir. Normal kullanıcı skill’i görür, dosyalarını okur ve seçici doğru paketi açar. Watcher sağlıklı başlar ve çıkar. Eski koşumların manifestleri ve checkpoint’leri eşleşir. Başarısız kurulum denemesinde daha önce çalışan deneme paketi kullanılabilir kalır. |

P0.1 için [güncel güvenli kapanış kabulü](../reports/agwf-sinama-20261129/p0-kurulum-kabul-20261130/P0-UYGULAMA-SONUCLARI.md), P0.2 için [geri yükleme testleri](../skills/agent-workflow-v1-1/tests/test_recovery_integrity.py), P0.3 için [watcher testleri](../skills/agent-workflow-v1-1/tests/test_watcher_engine.py) ve [kota kaynağı testleri](../skills/agent-workflow-v1-1/tests/test_native_usage_source.py), P0.4 için [depo çalıştırma komutları](../README.md) kullanılacak.

```powershell
python -X utf8 -B tooling/build-candidate.py --output $build
python -X utf8 -B -m unittest discover -s skills/agent-workflow-v1-1/tests
python -X utf8 -B -m unittest discover -s tooling/tests
```

`$build` için boş ve ayrı bir aday dizini seçilir. Normal kullanıcı sınamasında komutları çalıştıran Windows sürecinin yetkisi kaydedilir. Codex’in sohbet izin profili de ölçülür.

## P1 · P0 kabulünden sonraki sıra

| Sıra | Uygulama | Test ve kapanış ölçütü |
|---|---|---|
| **5 · Otomatik Goal devamı** | Aynı hesabın kota yenilenmesi, kotası olan başka hesaba geçiş ve Codex’in tamamen kapanıp yeniden açılması için aynı devam denetimini kullan. Kart olayındaki `updatedAt` değişimini gerçek olay sırasıyla yeniden üret. Tekrarlanan tetiklerin aynı Goal için ikinci devam üretmesini önle. | Önce kontrollü zamanlama sınaması, ardından üç ayrı canlı tetik. Soğuk açılışı aynı ve farklı hesapla sına. Seçili ve kotadan bekleyen Goal aynı kimlik ve checkpoint ile bir kez ilerler. `off`, kullanıcı duruşu, eski olay, değiştirilmiş Goal ve yetersiz kota karşı koşulları beklemede kalır. [Otomatik devam planı](superpowers/plans/2026-11-26-agwf-otomatik-goal-devami.md) |
| **6 · Etkin model ve efor** | İstenen model ve eforu, atama makbuzunu ve aynı native oturumdan alınan etkin ayarı ilişkilendir. | Gerçek üretici ve doğrulayıcı için istenen ve gözlenen değerler karşılaştırılır. Aynı oturumdan etkin bilgi alınamıyorsa `unknown` olarak kaydedilir ve kabul açık kalır. |
| **7 · Kaybolan atama makbuzu** | Mevcut koordinasyon günlüğünü kullan. Bir deneme koşumunda gerçek native atama sonrası makbuzun yerel kayda ulaşmamasını kontrollü biçimde oluştur. | Tek çağrı, tek native oturum ve tek görev sahipliği kanıtlanır. Özgün oturum taze envanterle eşleşirse aynı göreve bağlanır. Kanıt belirsizse görev bekler. Yeniden çalıştırma ve yinelenen olay ikinci ajan açmaz. [Koordinasyon günlüğü testleri](../skills/agent-workflow-v1-1/tests/test_coordination_journal.py) |

## Goal teslimi

Her maddeye `geçti`, `başarısız`, `engellendi` veya `başlamadı` durumu ver. İlgili test kaydını, ilk hata kodunu ve aday manifest özetini ilişkilendir. Native kabul için olay sırası, sohbet ve koşum kimliği, checkpoint ve sahipli süreç çıkışı kaydedilir. P0 tablosu sonuçlandığında kurulum uygunluğu ve kalan P1 kapsamı raporlanır. Ajanlı ve ajansız fayda pilotu ayrı çalışma olarak kalır.
