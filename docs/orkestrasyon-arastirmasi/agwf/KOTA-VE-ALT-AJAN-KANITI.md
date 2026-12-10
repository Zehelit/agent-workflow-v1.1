# AGWF orkestrasyonu ve kota kanıtı

29 Kasım 2026 · Kod, yerel oturum kayıtları ve kontrollü çekirdek deneyleri

**İncelenen üç Codex turunda alt ajanlar önbellek dışı girdi ile çıktı tokenlarının %60,47’sini kullandı.** Bu oturumlar AGWF denetimi için doğrudan Codex üzerinden açıldı. AGWF’nin hazırladığı rol sözleşmesi, kota kapısı ve kabul zincirinden geçen eşdeğer bir ekip koşumu mevcut kayıtlarda doğrulanmış değil. Tarihsel kota beklemesinde ana Codex Goal’u turlar açmaya devam etti. O vakada yenilenme öncesi toplamı tek bir yüksek tüketimli tur belirledi. [Oturum ölçümü](kanit/codex-alt-oturum-kullanimi-2026-11-29.json) · [Tarihsel kota beklemesi](../../../reports/agwf-validation/2026-11-22-goal-1795297044/j02-kota-bekleme-tam-denetim-2026-11-26.md)

## Uygulama ve çalışma sınırları

| Soru | Kod ve deney sonucu |
|---|---|
| **AGWF neyi orkestre ediyor?** | Ana sohbet ve onun doğrudan çocukları. Ana ajan bağımlılıkları ve dosya sahipliğini tanımlar. Python komutları durumu ve yetki sınırını korur, atama metnini hazırlar ve çağrı makbuzunu işler. Gerçek model turu Codex’in alt oturumunda açılır. Uzman rollerin iş tanımı başka ajan açma yetkisi vermez. [Rol ve dispatch sözleşmesi](../../../skills/agent-workflow-v1-1/SKILL.md) |
| **Paralel iş nasıl sınırlanıyor?** | Aynı anda `min(5, slot_limit - 1)` çocuk kapasitesi var. Hazırlanmış rezervasyonlar ve çalıştığı bilinemeyen oturumlar kapasiteye giriyor. İsteğe bağlı `session_limit` açık oturumları ayrıca sınırlar. İncelenen atama sözleşmesinde görev başına token, model isteği veya süre bütçesi alanı bulunmuyor. Bir iş içinde sırayla açılan toplam çocuk sayısı görev ve onarım kararlarına bağlı. [Görev sözleşmesi](../../../skills/agent-workflow-v1-1/references/commands.md) · [Kapasite kapısı](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1579) |
| **Model seçimini kim yapıyor?** | Güncel klasör ve seçili kurulumda beş normal rolün model ayarı `gpt-6.2-sol`. Coordinator, architect ve verifier varsayılanı `xhigh`, implementer ve researcher `medium`. Ana ajan izin verilen effort’u `prepare` içinde açıkça seçebilir. Kontrollü kurulu deneyde, sadece `medium` mevcutken coordinator varsayılanı reddedildi ve açık `medium` isteği kabul edildi. Model/effort uyumsuzluğunda kendiliğinden başka model seçilmiyor. [Kural ve ayarlar](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1912) · [Kurulu çekirdek deneyi](../../../reports/agwf-sinama-20261129/orkestrasyon-kontrollu.json) |
| **Başarı nasıl belirleniyor?** | Native işin durması çalıştırma kapasitesini açabiliyor. Görev çıktısının kabulü ayrı. Bağımsız incelemede yazıcı ve verifier oturum kimlikleri ayrı, incelenen revizyon ve dosya özeti eş olmalı. Model-free fixture’da geçerli ayrı inceleme ile kabul çalıştı. Sıfır görev ve iptal edilen tek görev de çalışma kapanışına izin verdi. `complete` bu nedenle tek başına teslim kalitesi kanıtı sayılmamalı. [Kabul kapısı](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1703) · [Kontrollü kapanış](../../../reports/agwf-sinama-20261129/orkestrasyon-kontrollu.json) |
| **Kurulu paket gerçekten nerede durdu?** | 29 Kasım canlı kanıtında sağlıklı watcher açılan Goal’süz kapsamlı koşum görev kaydında `activate first` döndürdü. Ayrı Goal’lü tekrar aktif bağa ulaştı ve ilk görev watcher sağlık kapısında durdu. Bu koşumlar AGWF üzerinden yerleşik alt ajan çağrısına ve sağlayıcı model gözlemine ulaşmadı. Doğrudan Codex’ten açılan aşağıdaki denetim ajanları ayrı. [Canlı koşum raporu](../../../reports/agwf-sinama-20261129/RAPOR.md) |

GitHub `main` bu turda yine `a2002a952…` idi. Yerel HEAD `b3655cd…` üzerine çalışma dizini değişiklikleri var. Seçici hâlâ `59b2ef20…` manifestini gösteriyor. Yerel kaynak ve kurulu pakette rol ayarları, watcher ve ölçüm aracı eş. `workflow.py`, `candidate.py` ve `account_wake.py` özetleri ayrışıyor. Örneğin güncel kaynak, snapshot sırasında yazıcı envanterini ek olarak doğruluyor. Güncel `account_wake.py`, yetkili seçim ve taze kota kontrolleriyle `usageLimited` Goal için native etkinleştirme dalı içeriyor. Kurulu dosyada bu dal bulunmuyor. Güncel dal için aynı hesapta doğal beklemenin uçtan uca giderildiği canlı kanıt henüz yok. [Sürüm röntgeni](RONTGEN.md#sürüm-ve-kanıt-sınırı) · [Yerel snapshot denetimi](../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1738) · [Yerel Goal etkinleştirme dalı](../../../skills/agent-workflow-v1-1/scripts/account_wake.py#L730)

## Doğrudan Codex alt ajanlarının ölçümü

Yerel Codex veritabanında aynı ana denetim sohbetine bağlı **altı çocuk** bulundu. İlk üç çocuk açıldı, ilk turları kesildi ve aynı üç oturum daha sonra devam ettirildi. Üçüncü ölçümde yeni üç çocuk açıldı ve ilk turları tamamlandı. Her kesitte **en fazla üç çocuk turu örtüştü**. Altı yeni çağrıda `fork_turns=none` kaydedilmiş. Aşağıdaki ana ve çocuk sayıları eşleşen `root_turn_id` kapsamındaki gerçek model yanıtlarından geliyor. [Ölçülen oturumlar](kanit/codex-alt-oturum-kullanimi-2026-11-29.json)

| 29 Kasım 2026 TSİ | Çocuk durumu | Ana yanıt / çocuk yanıt | Ana önbellek dışı girdi + çıktı | Çocuk önbellek dışı girdi + çıktı | Çocuk payı |
|---|---|---:|---:|---:|---:|
| 02.31.44–02.33.27 | Üç yeni çocuk, ilk turlar kesildi | 12 / 40 | 26.930 | 181.167 | %87,06 |
| 03.00.18–03.12.30 | Aynı üç çocuğa devam | 69 / 101 | 390.586 | 243.842 | %38,43 |
| 05.00.45–05.13.34 | Üç yeni çocuk, ilk turlar tamamlandı | 74 / 115 | 109.910 | 381.880 | %77,65 |
| **Toplam** | **Altı farklı çocuk oturumu** | **155 / 256** | **527.426** | **806.889** | **%60,47** |

- **Temiz bağlamın da girdi maliyeti var.** Altı yeni çocuğun ilk yanıtındaki ham girdi 37.481–38.207 token. İki yeni grupta ilk kaydedilen çocuğun girdisi tamamen önbellek dışıydı. Aynı gruplardaki diğer dört çocuk ilk yanıtta 36.352 veya 36.992 önbellekli girdi kaydetti. Bu bilgi isteklerin hangi kısımlarının neden yeniden kullanıldığını göstermiyor. [İlk yanıt ölçümleri](kanit/codex-alt-oturum-kullanimi-2026-11-29.json)
- **Ana oturum da büyük tüketim üretebiliyor.** Aynı çocuklara devam edilen kesitte ana oturumun ilk yanıtı 318.064 girdi ve 36.992 önbellekli token gösterdi. O yanıttaki 281.072 önbellek dışı girdi, aynı turun ana ajan toplamının büyük bölümünü açıklıyor. Bu kesitte yeni alt ajan açılmadı. [Devam turu ölçümü](kanit/codex-alt-oturum-kullanimi-2026-11-29.json)
- **Ham token payı farklı.** Önbellekli girdiyi de içeren ham toplam ana ajan için 62.054.082 ve çocuklar için 26.296.169 token. Bu kapsamda çocuk payı %29,76. Ham girdi, cache durumu, çıktı ve abonelik kota yüzdesi ayrı ölçüler. Tablodaki %60,47 abonelik harcama payı değildir. [AGWF ölçüm sözleşmesi](../../../skills/agent-workflow-v1-1/references/measurement.md) · [Codex kullanım bilgisi](https://learn.chatgpt.com/docs/pricing)
- **Hesap düzeyinde düşüş ayrıca görülmüş.** Denetimin hazırlık civarındaki makbuzu 5 saatlik pencerede %85 kalan kota, 05.05.55 TSİ örneği aynı reset için %57 kalan kota gösterdi. İlk makbuzun kesin zaman damgası bu özette verilmemiş. Ortak hesap penceresindeki 28 puanın ne kadarını seçilen oturumların oluşturduğu belirlenemiyor. [Kota makbuzları](../../../reports/agwf-sinama-20261129/canli/baslangic.json)

### Ölçümün doğrulanması

Çıkarıcı, yerel Codex veritabanını salt okunur açıyor. Ebeveyn–çocuk bağlarını JSONL başlığı ile karşılaştırıyor, kayıtları native `task_started` ve `task_complete` veya `turn_aborted` satırlarıyla sınırlıyor, yanıtları `root_turn_id` ile eşliyor. AGWF’nin N08 `scan` işlevi yanıt kimliği, kapsam, token aritmetiği ve SHA-256 özetlerini denetliyor. Ölçüm, ayrı kaynaklarda aynı yanıt kimliğinin toplanmasını ayrıca reddediyor. Gözlenen model/effort `turn_context` ayarıdır. Ham sohbet ve araç gövdesi kanıt dosyasına yazılmadı. [Çıkarıcı](kanit/olc-codex-alt-oturumlari.py) · [N08 kaynak kodu](../../../skills/agent-workflow-v1-1/tools/extract-usage.py)

Üç ana turda N08, araç çıktısı ölçümünü `tool_identity_missing` nedeniyle bilinmiyor döndürdü. Yanıt başına token kapsamı geçerli kaldı. Bu veriden ana tura ait tam araç baytı veya belirli aracın token maliyeti çıkarılamaz. Sonuç dosyası ikinci çalıştırmada bayt bazında eşleşti. SHA-256 `669f008020435e48ca4d91a6fe2d99c99b254495b522e73d72a1459de57a9fa6`. Yerel kayıtlar duruyorsa aşağıdaki komut seçilmiş üç turu yeniden çıkarır. [Makine okunur sonuç](kanit/codex-alt-oturum-kullanimi-2026-11-29.json)

```powershell
python -X utf8 -B docs/orkestrasyon-arastirmasi/agwf/kanit/olc-codex-alt-oturumlari.py
```

## Watcher duruşu ile native Goal beklemesi

24 Kasım J02 vakasında watcher durdu ve bekleme kaydı oluşturuldu. Takip zamanlaması da kabul edildi. Yenilenme öncesindeki **18 normal native Goal turunda 757.064 önbellek dışı girdi ve çıktı tokenı** görüldü. Bugünkü yeniden okumada `turn_trigger=goal`, önceki zamanlama ve reset sınırlarıyla seçilen 18 turdaki 92 farklı yanıt aynı toplamı verdi. Üst düzey araç kaydında sıfır `spawn_agent` çağrısı vardı. [J02 olay sırası](../../../reports/agwf-validation/2026-11-22-goal-1795297044/j02-kota-bekleme-tam-denetim-2026-11-26.md) · [Ham sayaç denetimi](../../../reports/agwf-validation/2026-11-22-goal-1795297044/j02-full-quota-hold-audit-2026-11-26.json)

Tek bir tur **654.996 tokenla** bu 18 turun toplamının **%86,52’sini** oluşturdu. O turun ilk yanıtı **648.812 önbellek dışı girdi** ve sıfır önbellekli girdi kaydetti. Önbelleğin o yanıtta neden kullanılmadığı bilinmiyor. Diğer **17 turun medyanı 5.091**, aralığı 3.019–10.719 ve toplamı 102.068 tokendi. Sonradan gelen zamanlanmış Heartbeat ayrı bir tur olarak 9.404 token kaydetti. Kullanıcı Goal’u duraklattıktan sonra bu Heartbeat beklenen dosyayı yazmadı. Bu sayılar 24 Kasım vakasındaki önbellek dışı girdi ve çıktı ölçüleridir. [Tur düzeyindeki ham sayaçlar](../../../reports/agwf-validation/2026-11-22-goal-1795297044/j02-full-quota-hold-audit-2026-11-26.json)

Watcher arka planda model kullanmadan ölçümü doğruluyor ve yerel akışı durduruyor. Yerel işletim talimatı kaynak beklemesinde native Goal’u aktif tutuyor. Bu durumda native istemcinin yeni Goal turu açması ayrı bir tüketim yolu. Güncel klasörde toparlanma dalları değişmiş olsa da bu belirli bekleme sorununun doğal resetli güncel koşumda kapandığı doğrulanmadı. [Watcher rolü](../../../skills/agent-workflow-v1-1/private/limit-watcher/role.json) · [Kaynak beklemesi sözleşmesi](../../../skills/agent-workflow-v1-1/references/operations.md#resume-a-native-bound-goal-after-a-usage-reset)

## Kota sorusu için sonuç

| Açıklama | Kanıt ve kalan ayrım |
|---|---|
| Alt ajanın kendi modeli ve araç döngüsü ek iş yaratıyor. | **Gözlendi.** Doğrudan Codex’te temiz bağlamla altı çocuk doğdu. Seçilmiş üç turdaki 411 farklı yanıtın 256’sı çocuklara ait. Karşılık gelen tek ajan koşumu bulunmadığından kazanılan kalite veya zamana göre ek maliyet oranı çıkarılamaz. [Codex alt ajan belgeleri](https://learn.chatgpt.com/docs/agent-configuration/subagents) |
| Paralellik tek başına toplam tüketimi açıklıyor. | **Ayırmak gerekiyor.** Üç çocuk aynı anda çalıştı. Yükün aynı sayıda ve aynı kapsamda çocukla sıralı yürütmeye göre ne kadar değişeceğini bu kayıtlar göstermez. |
| AGWF’nin planlama, `xhigh` ve bağımsız inceleme kararları fazla tüketim oluşturuyor. | **Kodda ölçülecek adaylar.** Bu adımlar görev koşuluna bağlı ve model işi artırabilir. Kabul, kalite ve yeniden çalışma katkısı ile beraber eşdeğer çıktıda ölçülmeli. |
| AGWF’nin kota bekleme düzeni ek ana Goal turu oluşturabiliyor. | **Tarihsel olayda gözlendi.** Native Goal turlarının ölçümü var. Güncel paket ve aynı nedenle devam ayrımı için doğal resetli canlı doğrulama açık. |

İlk eşdeğer görev ölçümü için dört koşul yeterli. Aynı Codex istemcisi, hesap türü, Goal kipi, kaynaklar ve bağımsız kabul testiyle **tek ajan**, **doğrudan Codex delegasyonu**, **AGWF tek ajan** ve **AGWF delegasyonu** çalıştırılır. İki delegasyon koşulunda aynı alt görev sınırları, aynı model/effort ve aynı kabul kuralları korunur. Aynı ekip için sıralı ve eşzamanlı yürütme ayrı karşılaştırılır. Her koşulda ana ve çocuk tokenları, bekleme ve rework süreleri, iptal edilen işler, cache ve ilk geçiş kalitesi kaydedilir. Yalnız 5 saatlik hesap kotası yüzdesinden koşum harcaması çıkarılmamalı. Bu karşılaştırma için mevcut `J07` kaydı `NOT_RUN`. [J07 planı](../../agwf-v1.1-kapsamli-test-plani-2026-11-22.md#j-kullanım-kalitesi-yük-ve-kanıtın-tekrar-edilebilirliği) · [J07 durum kaydı](../../../reports/agwf-validation/2026-11-22-goal-1795297044/case-status.json#L1012)

Takip çalışmasında iki Goal’süz Codex referansı tamamlandı. Aynı model ve effort ile iki alt ajanlı kolda önbellek dışı girdi ve çıktı toplamı 23.256’dan 49.431’e çıktı. Dört koşumun tamamı ve AGWF etkisi henüz ölçülmedi. [J07 kısmi sonucu](j07/README.md)

## Güncel doğrulamalar

- Güncel kaynakta görev ve kapasite, belirsiz çağrı uzlaştırma, bağımsız kabul, rol belgeleri, kota politikası ve ölçüm kapsamındaki **179 test geçti**. Ölçüm testleri optimize Python ile ayrıca **61/61**, hesap dinleyicisi başlangıç testleri **11/11** geçti. Bunlar model çağrısız testler. [Çekirdek testleri](../../../skills/agent-workflow-v1-1/tests/) · [Ölçüm testleri](../../../tooling/tests/test_extract_usage.py)
- Seçili kurulu manifest için mevcut orkestrasyon fixture’ı tekrar çalıştırıldı. Boş kataloğun reddi, tek slotun reddi, açık `medium` seçimi, farklı oturumla bağımsız kabul ve doğrulanmış restore sonucu tekrar görüldü. Kullanılan girdiler kontrollü ve geçici. [Tekrar çalıştırılan deney](../../../reports/agwf-sinama-20261129/orkestrasyon-kontrollu.py)
