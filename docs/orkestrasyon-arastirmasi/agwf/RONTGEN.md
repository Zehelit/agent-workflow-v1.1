# Agent Workflow röntgeni

Güncel kurulu paket, Goal’süz orkestrasyon ve 1 Aralık testleri için [1 Aralık 2026 röntgenine](RONTGEN-2026-12-01.md) bakın. Bu dosya 29 Kasım incelemesinin sürüm kapsamını koruyor.

29 Kasım 2026 · Güncel yerel kaynak, seçili kurulum ve GitHub karşılaştırması

**AGWF, Codex üzerinde çalışan, ana ajan yönetiminde bir workflow ve orkestrasyon katmanı.** Görevleri, bağımlılıkları, dosya sahipliğini, sonuç kabulünü, kota gözetimini ve kesintiden devamı birlikte ele alıyor. Codex alt oturumları işi yürütüyor. AGWF tek ajanla çalışabiliyor, bağımlı işleri sıraya alabiliyor ve bağımsız işleri eşzamanlı delege edebiliyor. Ajan devri ve paralellik göreve göre seçiliyor. [Ana çalışma talimatı](../../../skills/agent-workflow-v1-1/SKILL.md), [işletim sözleşmesi](../../../skills/agent-workflow-v1-1/references/operations.md)

29 Kasım derin incelemesinde, doğrudan Codex’ten açılmış altı gerçek alt oturumun yanıt başına token kayıtları çıkarıldı ve tarihsel AGWF kota beklemesindeki native Goal turları ayrı değerlendirildi. [Orkestrasyon ve kota kanıtı](KOTA-VE-ALT-AJAN-KANITI.md)

## Sürüm ve kanıt sınırı

| İncelenen kaynak | Kimlik | Bu incelemede kullanımı |
|---|---|---|
| Güncel klasör | Yerel `main` HEAD `b3655cdcf8bbff28f7e072f14ea55cc3dbe6d549` ve çalışma dizinindeki değişiklikler | Ana kaynak. Roller, kapasite, görev devri, watcher, ölçüm ve devam akışı bu dosyalardan çıkarıldı. |
| GitHub | Uzak `main` `a2002a9528763e6ecc738b421b21669bfe1bbcc5` | Mimari referans. Beş uzman rol, sıfırdan alt bağlam, kapasite formülü ve ana ajan sahipliği ortak. Bu commit’te beş uzman rol de `gpt-6.1-sol` ve `high`; güncel yerel rol ayarları aşağıda. [GitHub mimarisi](https://github.com/Zehelit/agent-workflow-v1.1/blob/a2002a9528763e6ecc738b421b21669bfe1bbcc5/docs/architecture.md), [GitHub çekirdeği](https://github.com/Zehelit/agent-workflow-v1.1/blob/a2002a9528763e6ecc738b421b21669bfe1bbcc5/skills/agent-workflow-v1-1/scripts/workflow.py), [GitHub rolleri](https://github.com/Zehelit/agent-workflow-v1.1/tree/a2002a9528763e6ecc738b421b21669bfe1bbcc5/skills/agent-workflow-v1-1/roles) |
| Seçili kurulu paket | `$agent-workflow-current` → manifest `59b2ef20b460992b412ba6c06257feb5624a0ec8db0806ec1d11db47a4bcbc25` | Seçici eşlemesi ve manifest özeti okundu. Ana skill, beş rol TOML’u, `coordination.py`, watcher ve ölçüm aracı yerelle aynı SHA-256’yı verdi. `workflow.py`, `candidate.py` ve `account_wake.py` farklı. Dispatch kapasitesi ve temiz bağlam iki çekirdekte de aynı. [Seçici sözleşmesi](../../../skills/agent-workflow-current/references/releases.md), [Kurulu paket denetimi](../../agwf-current-kurulu-surum-kusur-incelemesi-2026-11-29.md) |

Kurulu paketin kontrollü denetiminde çalışan, eksik veya eski envanterli yazıcı varken checkpoint denetiminde bir kusur tekrarlandı. Güncel klasörün `snapshot` dalında, sonlanmamış kayıtlı yazıcılar için taze envanter ve çalışmama şartı eklenmiş. Kurulu paket bulgusu manifestine bağlıdır. Yerel kaynak farkı kodda görüldü. [Kurulu denetim D1](../../agwf-current-kurulu-surum-kusur-incelemesi-2026-11-29.md#2-checkpoint-oturum-tutarlılığı-ve-günlükler), [Yerel snapshot koruması](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1738)

## Akışı kim yönetiyor?

| Bileşen | Sorumluluk |
|---|---|
| Ana Codex sohbeti | Kullanıcının yetkisini ve amacı doğrular. İşi böler, dosya sahipliğini verir, gerçek Codex alt oturumlarını başlatır, sonuçları kabul eder ve teslim eder. Ana model ile effort’u kullanıcı seçer. |
| `$agent-workflow-current` | Yeni çalışmayı onaylı seçili pakete yönlendirir. Mevcut çalışma kendi kayıtlı manifest ve paket yoluna bağlı kalır. |
| `candidate.py` | Sabitlenmiş çalışma girişidir. Manifesti, çalışma kimliğini ve yardımcı sürecin yaşam döngüsünü denetler. |
| `workflow.py` | Görev, bağımlılık, yazma hakkı, kimlik, kapasite, kabul ve checkpoint kurallarını uygular. Durumu proje içindeki çalışma dizininde saklar. |
| `coordination.py` | Yerel komutları sıralı ve günlük kayıtlı bir grup halinde çalıştırır. Native çağrı ana ajanın sorumluluğunda kalır. Komut grubu bir bütün olarak atomik değildir. |
| Codex collaboration araçları | Alt oturumu ve onun model/araç çalışmasını yürütür. Ana ajan kimlik, durum ve çağrı makbuzunu AGWF’ye geri verir. |
| Python limit watcher | Ana ajanın getirdiği native kota ölçümünü doğrular ve duruş kararını izler. Rutin işlemler için model çağırmaz. |

Kaynaklar. [Paket ve çalışma bağı](../../../skills/agent-workflow-v1-1/references/coexistence.md), [yerel durum ve komutlar](../../../skills/agent-workflow-v1-1/references/commands.md), [koordinasyon günlüğü](../../../skills/agent-workflow-v1-1/scripts/coordination.py), [kota makbuzu](../../../skills/agent-workflow-v1-1/references/native-usage.md)

## Görev kime ve ne zaman gider?

| Rol | Çağrılma koşulu ve iş sınırı | Yerel model ve varsayılan effort |
|---|---|---|
| Ana ajan | Küçük işleri, rutin takibi ve dar, geri alınabilir işlerin kontrolünü üstlenir. Uzmanlığa ihtiyaç varsa görevi ve kaynakları belirler, sonuçları birleştirir. | İstemcide kullanıcı seçer. |
| `coordinator` | Bağımlı uzmanlıkları olan kapsamlı işten önce. Önemli kapsam değişiminde, çözülemeyen çelişkide veya yeni plan gerektiren tekrarlı başarısızlıkta yeniden danışılır. İş bölümü, sıra, dosya sahipliği ve kabul ölçütleri önerir. Salt okunur. | `gpt-6.2-sol` · `xhigh` |
| `architect` | Pahalı veya sonuçları geniş tasarım kararı, teknik anlaşmazlık ve önemli arayüz seçimi. | `gpt-6.2-sol` · `xhigh` |
| `researcher` | Sınırları belirlenmiş kaynak araştırması, kanıt toplama ve sentez. | `gpt-6.2-sol` · `medium` |
| `implementer` | Belirli bir alanda tasarım, geliştirme veya onarım. Yazma hakkı atanmış dosya yollarıyla sınırlı. Frontend veya veri analizi gibi oturumlar bu rolü uzmanlaştırabilir. | `gpt-6.2-sol` · `medium` |
| `verifier` | Sonuçları önemli olan işlerde bağımsız doğrulama. Örnekler arasında güvenlik, kimlik doğrulama, veri kaybı riski, paylaşılan API ve geniş davranış değişikliği var. İncelenen çıktıya yazamaz. | `gpt-6.2-sol` · `xhigh` |
| `limit_watcher` danışmanı | Belirsiz kota veya toparlanma kararında çağrılabilen ayrı rol. Rutin Python watcher’dan bağımsız bir model oturumu. | `gpt-6.1-terra` · `medium` |

Beş normal rolün TOML’larında model `gpt-6.2-sol`. Çekirdek politika `gpt-6.2-astra`yı da izinli katalogda tutuyor. Mevcut rolün modeli TOML’dan geliyor. `prepare` bir atama için izinli effort değerini açıkça alabiliyor ve en az `medium` istiyor. Model ve effort kombinasyonu gözlenen host kataloğunda yoksa görev hazırlığı reddediliyor. Beş normal rolün talimatı alt ajan açma yetkisini ana ajanda bırakıyor. [Rol tanımları](../../../skills/agent-workflow-v1-1/roles/), [çekirdek model seçimi](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1912), [watcher danışmanı ayarı](../../../skills/agent-workflow-v1-1/private/limit-watcher/role.json)

## İş bölümü ve alt oturumun yaşam döngüsü

1. Açık AGWF çağrısında ana ajan güncel native kota ölçümünü alır ve watcher’ı doğrular. Tam görev akışında yetki, aktif Codex Goal gözlemi, host model kataloğu ve slot bütçesi kaydedilir. Goal’süz giriş manuel watcher ile çalışabilir. Yerel çekirdeğin görev komutları aktif workflow ve Goal gözlemi ister. [Başlangıç kuralları](../../../skills/agent-workflow-v1-1/SKILL.md#required-startup-on-explicit-invocation), [çekirdek ön koşulu](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1126)
2. Ana ajan `task` ile rolü, amacı, kabul ölçütlerini, girdi ve kanıt referanslarını, değiştirilebilecek dosyaları ve `depends_on` bağlarını kaydeder. Çekirdek çakışan yazma sahipliğini reddeder. Bağımlı görev, öncül kabul edilene ve çıktı dosyalarının özetleri eşleşene kadar bekler. Bağımlılık ve inceleme ihtiyacı ana ajanın açık iş tanımından gelir. [Görev ve bağımlılık denetimi](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1551)
3. Ana ajan taze envanterle `prepare` çağırır. Hazırlanan mesajdaki `fork_turns='none'` ana sohbet geçmişinin devrini kapatır. Mesajda görevin rol talimatı, rolün kendi `SKILL.md` ve `MEMORY.md` metni, görev amacı, girdi ve çıktı sınırları, kabul kriterleri ve çalışma kimliği bulunur. Seçmeli kompakt bağlam protokolü ayrıca sabitlenmiş kaynak referanslarını güncel durumla doğrulayabilir. [Mesaj oluşturma](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1603), [rol belgelerinin eklenmesi](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L479), [bağlam sözleşmesi](../../../skills/agent-workflow-v1-1/references/context.md)
4. Günlüklü çağrıda `dispatch-start` native çağrıdan önce belirsizliği kayda alır. Ana ajan hazırlanan argümanlarla Codex aracını çağırır. Normal kayıt veya uzlaştırma yolu gerçek makbuzu ve oturum kimliğini kaydeder. Belirsiz çağrı yeni girişimden önce envanterle uzlaştırılır. [Native çağrı sınırı ve uzlaştırma](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1635)
5. Alt ajan sonucu ve kanıtı döndürür. Ana ajan oturumun durduğunu veya işi tamamladığını envanterde gözler ve çıktıyı ayrıca kabul eder. Bağımsız inceleme gereken işte üretici durduktan sonra ayrı verifier oturumu o revizyonu ve çıktı özetlerini kontrol eder. Bu süreçte üreticinin yazma sahipliği kabul veya ret kararına kadar tutulur. [Kabul denetimi](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1703), [bağımsız kabul sözleşmesi](../../../skills/agent-workflow-v1-1/references/context.md#execution-and-acceptance-n07)

Örnek iş bölümü. Bir araştırma ve iki ayrı bileşen değişikliği için önce bağımlılıklar ve ortak arayüz kararı belirlenir. Araştırma ve tasarım sonucunu beklemeyen işler, yazma yolları ayrılmışsa eşzamanlı yürüyebilir. Bir implementer’ın ürettiği çıktının verifier incelemesi ise onun üretiminden sonra gelir. Bu, kaynak kurallarının örnek uygulamasıdır.

## Aynı anda kaç ajan çalışabilir?

Çekirdek tavan `min(5, slot_limit - 1)` alt oturum. `slot_limit` başlangıçta ana ajan dahil verilir. Toplam slot `1`, `3`, `4` ve `6` ise AGWF tarafındaki alt oturum tavanı sırasıyla `0`, `2`, `3` ve `5` olur. Aktif sayıya `running`, `interrupting`, `unknown` ve hazırlanmış rezervasyonlar girer. İsteğe bağlı `session_limit` açık oturumlar için ayrı bir sınır koyar. Taze envanter, kullanılabilir model, kota ve Codex’in kendi sınırı gerçek kapasiteyi daha da daraltabilir. Formül aynı anda çalıştırma tavanıdır. İş boyunca sırayla açılan toplam oturum sayısı görevlere, inceleme ve onarım tekrarlarına bağlıdır. [Yerel kapasite denetimi](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1579), [Codex host ayarı](https://learn.chatgpt.com/docs/agent-configuration/subagents)

Kurulu paketin kayıtlı kontrollü denemesinde tek slotlu hazırlık `capacity exhausted`, dört slot ve boş model kataloğuyla hazırlık `exact model/effort unavailable; no fallback` verdi. Araştırma klasöründeki Tools Whitelist çalışmasının kayıtlı son durumunda dört slot, boş model kataloğu, sıfır görev ve sıfır kayıtlı native çocuk oturumu var. Bu örnekler kapasite ayarı ile gerçek çağrı sayısının ayrı olduğunu gösterir. Kullanıcının yüksek tüketim gördüğü sohbet için eşleşen oturum kaydı bu turda belirlenmedi. [Kurulu deneme](../../agwf-inceleme-kanitlari-20261129/tur3-orkestrasyon.json), [Tools Whitelist yerel çalışma kaydı](../../../../tools-of-agent-workflow/.agent-workflow-v1-1/runs/tools-whitelist-scenarios-20261119/state.json)

## Kota yönetimi ve olası tüketim kaynakları

Python watcher, ana ajanın getirdiği native kullanım makbuzunu doğrular. Akış %25 civarında checkpoint hazırlamayı ve %20’de veya erken rezerv sinyaliyle yeni işi durdurmayı öngörür. Ana ajan ölçümü kalan paya göre yeniler. Politika iki pencereyi gözler ve geçerli haftalık istisna kaydıyla duruş kararını yalnız 5 saatlik pencereye bağlayabilir. Kullanıcı duruşu, kota beklemesi ve eski ölçüm ayrı nedenlerdir. Duruşta checkpoint ve yetkili süreç çıkışı doğrulanır. Koşulları sağlanan toparlanma yeni bir izleme dönemi açar. Yerel hesap değişimiyle devam yolu seçili sohbet için isteğe bağlıdır. [İzleme ve devam prosedürü](../../../skills/agent-workflow-v1-1/references/operations.md), [watcher politika uygulaması](../../../skills/agent-workflow-v1-1/private/limit-watcher/scripts/monitor.py#L418)

| Tüketim kaynağı | AGWF’deki karşılığı | Kanıtın sınırı |
|---|---|---|
| Her alt oturum kendi model turlarını yürütür | Bağlamı kurar, araç çağırır, çıktı üretir. Ana ajan ön hazırlık ve entegrasyonu da yapar. | Codex belgeleri karşılaştırılabilir tek ajan koşumunda daha az token beklendiğini açıklıyor. AGWF hesabındaki fark ölçülmedi. [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents) |
| Aynı araştırma veya bağlamın tekrarı | Temiz bağlam ana sohbet geçmişini taşımaz. Çocuk kendi rol metnini alır ve ihtiyaç duyduğu kaynakları ayrıca açabilir. | Kaynak tekrarları, çıktı boyutu ve cache kullanımının net etkisi ancak oturum bazında ölçülebilir. [Bağlam sözleşmesi](../../../skills/agent-workflow-v1-1/references/context.md), [ölçüm sözleşmesi](../../../skills/agent-workflow-v1-1/references/measurement.md) |
| Ek muhakeme, inceleme ve onarım | Coordinator, architect ve verifier varsayılan `xhigh`. Ayrı plan, inceleme ve hata onarımı ek oturumlar veya turlar oluşturabilir. | Bunlar kullanım artışı için AGWF’ye özgü aday açıklamalar. Her adımın kaliteye katkısını ve tüketimini eşdeğer bir görevde ölçmek gerekiyor. [Rol ayarları](../../../skills/agent-workflow-v1-1/roles/), [görev kuralları](../../../skills/agent-workflow-v1-1/SKILL.md) |
| Ana ajan ve kotayı gözleme | Başlatma, native durum ve kota makbuzları, görev kaydı, bekleme ve uzlaştırma ana ajanın tur akışına girer. Python takipçinin kendi rutin model çağrısı sıfırdır. | Watcher sürecini, ana ajanın izlemeyi yürütürken yaptığı model işinden ayrı ölçmek gerekir. [Watcher rolü ve politika](../../../skills/agent-workflow-v1-1/private/limit-watcher/role.json), [işletim sözleşmesi](../../../skills/agent-workflow-v1-1/references/operations.md) |

**Mevcut sonuç.** Codex’te ek alt oturum model işi doğal bir tüketim kaynağı. Kaç oturumun gerçekten gerekli olduğu, bağlamın tekrar okunması, kullanılan effort ve kontrol adımları tasarıma ve yapılan işe bağlı. Paralellik aynı işi daha kısa sürede tamamlayabilir ve tüketimi zaman içinde yoğunlaştırabilir. Oturum sayısı ve yaptığı iş toplam tokenı etkiler. Açık kaynak mekanizmalarından veya kota yüzdesinden AGWF’nin fazladan tüketimini tek başına hesaplamak mümkün değil. Eşdeğer görev pilotu `J07`, kayıtlı durumda `NOT_RUN`. Bu tur kod, belge ve mevcut kontrollü kanıt incelemesidir. [J07 planı](../../agwf-v1.1-kapsamli-test-plani-2026-11-22.md#j-kullanım-kalitesi-yük-ve-kanıtın-tekrar-edilebilirliği), [J07 kayıtlı durum](../../../reports/agwf-validation/2026-11-22-goal-1795297044/case-status.json#L1012)

Kodlama üzerine Kasım 2026 tarihli bir ön baskı, rastgele seçilmiş depo kurma görevlerinde paralel alt ajanların gizli test geçişini yaklaşık 1–5 yüzde puanı artırdığını ve incelenen koşullarda maliyetin tek ajanın 3,8 katına kadar çıktığını raporluyor. Kazanç daha zor görevlerde büyüyor. Bu değerler çalışmanın görevlerine ve modellerine ait. [Lyu ve arkadaşları, When Are Parallel Subagents Effective for Coding?](https://arxiv.org/abs/2611.33893)

## Ölçüme alınacak karşılaştırmalar

- **Görev devri farkı.** Aynı Codex istemcisi, başlangıç kaynağı ve teslim ölçütleriyle tek ajan, doğrudan native delegasyon, AGWF tek ajan ve AGWF delegasyonu. Native ve AGWF delegasyonunda alt görevler, model, effort ve kabul ölçütleri eşleştirilir. Böylece ana ajan yönetimi, alt oturumun kendisi ve AGWF işlemleri ayrı karşılaştırılabilir.
- **Paralellik farkı.** Aynı iki bağımsız görev aynı sayıda alt oturumla bir kez sıralı, bir kez eşzamanlı çalışır. Ekip sayısının etkisi için ayrıca tek ajan ve iki alt ajan koşulu gerekir. Uygun iş türleri bağımsız değişiklikler, birbirine bağlı değişiklikler ve kaynak araştırmasıdır.
- **Sonucun değeri.** Aynı kabul testleri veya dışarıdan uygulanan aynı değerlendirme kurallarıyla ilk geçiş, bulunan hata, yeniden çalışma, kullanıcı müdahalesi ve teslim süresi kaydedilir. Başarısız koşumlar, eksik sonuçlar ve iptaller ölçüme dahildir.
- **Tüketim ölçümü.** Ana ve alt oturumların yanıt başına ham girdi/çıktı, cached input, reasoning token, yanıt sayısı ve süreleri kendi kimlikleriyle tutulur. AGWF’nin `extract-usage.py` aracı bunun bir kısmını sağlıyor. Phase sürelerinde aynı ajanın çakışan birden fazla kaynak kimliğiyle iki kez sayılması ve iki bilinmeyen değerin karşılaştırmada başarılı görünebilmesi kurulu denetimde kayda geçti. Ölçümde bu girdiler ayrıca kontrol edilir. Hesap penceresindeki 5 saatlik yüzde başlangıç ve bitiş gözlemidir. Eşzamanlı başka sohbetler, reset ve platform hesabı kısıtları nedeniyle token toplamıyla ayrı tutulur. [Ölçüm sözleşmesi](../../../skills/agent-workflow-v1-1/references/measurement.md), [kurulu ölçüm denetimi](../../agwf-current-kurulu-surum-kusur-incelemesi-2026-11-29.md#ölçüm-ve-raporlama)
