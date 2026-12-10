# Tur 1 · Ölçüm, bağlam çıktısı ve roller

29 Kasım 2026. Yerel seçim kaydı `C:/Users/Doruk/.codex/workflow-releases/agent-workflow-v1-1/current.json` içinde `f86586a9b8b0d59b28a5fe8ad55bb81e95d065309fc6f97601e7cb6c72d85390` sürümüne işaret ediyordu. İlgili `approved/<release_id>.json` pinini izleyerek aşağıdaki paketi inceledim. Kurulu `manifest.json` için bağımsız SHA-256 aynı değeri verdi. Manifestteki 44 dosyanın tamamını özetleriyle karşılaştırdım, uyuşmazlık sayısı sıfır.

`C:/Users/Doruk/.codex/workflow-releases/agent-workflow-v1-1/packages/59b2ef20b460992b412ba6c06257feb5624a0ec8db0806ec1d11db47a4bcbc25/agent-workflow-v1-1`

Aşağıdaki satır numaraları bu dizine göredir. Tam metin okuması 31 dosyada 2.061 satır kapsadı. Ayrıca çağrı yollarını izlemek için candidate, workflow, operasyon ve bağlam belgelerinin ilgili bölümleri okundu. Çalışan bir kullanıcı oturumunun günlükleri, ajanları ve süreçleri üzerinde işlem yapılmadı. Testler Python `-X utf8 -B` ile bellek içi sentetik girdi kullandı. Bulgular yerel kodun davranışını gösterir. Doğal iş yükü, üretim sıklığı, sağlayıcının faturası ve modelin gerçek seçimi bu deneyde ölçülmedi.

## Bulgular

| Öncelik | Sonuç | Doğrudan kanıt ve etkisi |
|---|---|---|
| Yüksek | Kurulu bağımsız bağlam aracı run dizinine bağlanmıyor. | `tools/render-active-run.py:16–30` yalnızca proje, Codex dizini, referanslar ve zaman alır. `scripts/workflow.py:887–899` varsayılanı proje altında `.agent-workflow-v1-1/state.json` seçer. Gerçek kurulu giriş `scripts/candidate.py:90–99,151–158` ve `references/operations.md:3` run başına `.agent-workflow-v1-1/runs/<id>/state.json` kullanır. Aynı kurucuyu çağırdığımda görülen yol `.agent-workflow-v1-1\state.json` oldu. Tek run durum dosyası standart yerde olursa bağımsız araç o dosyayı bulamaz. Eski kök durum dosyası da varsa onu okuması mümkündür. İkinci durum koddan çıkarımdır. |
| Orta | Aynı ajanın fazları birden çok kaynak olarak verildiğinde çalışma süresi şişebilir. | `tools/extract-usage.py:391–401` agent toplamında `source_id` üzerinden gruplar. `405–431` aynı thread/session/agent için farklı kaynak kimliklerini kabul eder. `references/measurement.md:66–77` ajan başına birleşim tarif eder. Aynı thread, session, agent ve task için ayrık yanıt aralıkları taşıyan iki kaynakta aynı 10 saniyelik fazı verdim. Duvar süresi 10, ajan toplamı 20 saniye, token toplamı doğru şekilde 22 çıktı. Her ajana tek kaynak verilmesi bu hatayı önler. Bu sınırlama manifest sözleşmesince dayatılmıyor. |
| Orta | Ana istemciye atanmış istek ayarı varmış gibi veri yayımlanabiliyor. | `references/measurement.md:56–60` ana isteğin model ve effort alanlarının null kalmasını ister. `tools/extract-usage.py:195–199,349–354,503–505` yalnız türü ve kimlik biçimini doğrular, ana istemci bayrağı ile birlikte dolu alanlara izin verir. CLI sentetik girdide `main_client_selected=true`, `model=recorded`, `effort=medium` ve `reason=main_client_selected_request_not_assigned` içeren rapor üretti. Çocukta da “native_request_fields_observed” ifadesi manifestte iki alanın dolu olmasından türetilir. Haricî makbuzun gerçekten okunması çağıranın sorumluluğundadır. Modelin sağlayıcıda etkinleştiğini araç hiçbir zaman beyan etmiyor. |
| Orta | Kontrolün iki tarafı da bilinmiyorsa sonuç başarılı olabiliyor. | `tools/telemetry.schema.json:833–888` beklenen ve gözlenen iki ölçümde de null kabul eder. `tools/extract-usage.py:571–572,587–589` manifestteki kontrolü taşır ve eşitliği sınar. Bir yanıt gerçekten ölçülmüşken dört null alan taşıyan kontrol `passed=true` olarak yayımlandı. Kontrolün hangi run'a ait olduğunu gösteren alan yoktur. Haricî bir kontrolün kendi beklentisini kaydetmek geçerli olabilir ancak bu alanlar söz konusu run için doğrulanmış gözlem kanıtı değildir. |
| Orta | Üst düzey kanıt özetlerinin kaynakla bağı denetlenmiyor. | Her kaynağın içindeki `sources[].pin` hesaplanır ve isteğe bağlı beklenen hash ile eşleştirilir (`tools/extract-usage.py:157–171,200–201`). Üstteki `evidence_pins` ise manifestten aynen alınır (`575–595`), şema biçimi doğrular (`tools/telemetry.schema.json:890–925`). Sentetik raporda gerçek kaynak `src`, üst özet ise taranmayan `external` ile kabul edildi. İç özet gerçek girdi baytlarının SHA-256 değeriyle eşleşti. Haricî destekleyici özet saklamak amaçlanmış olabilir. Bu durumda dış ve doğrulanmış özetlerin aynı doğrulama düzeyinde görünmesi, belgedeki “exact scanned prefixes” ifadesiyle ayrışır (`references/measurement.md:104–109`). |
| Orta | Seçilmeyen iki kaydın çelişkisi bağımsız seçili yanıtın token toplamını silebiliyor. | `tools/extract-usage.py:255–268` çakışan bir response ID gördüğünde iki kopyanın da aralık dışında olup olmadığına bakmadan kaynak hatası ekler. `349–355,411–439` toplamı null yapar. Aynı ön ekte dışarıda aynı ID için iki farklı kullanım, içeride bağımsız bir ID verdim. Seçili listede yalnız `inside` vardı, toplam null ve sebep `duplicate_response_scope_or_usage_conflict` oldu. `references/measurement.md:26–33` seçilen yanıtın dışarıda tekrar kullanılması durumunu özellikle ele alır. Tüm ön eki tek bütünlük birimi saymak da muhafazakâr bir tasarımdır. Bu yorum seçilirse bağımsız bir aralığın da hangi koşulda kaybolduğu belgelenmelidir. |
| Düşük | Hatalı karşılaştırma satırı belgelenen JSON hata yolunu kullanmıyor. | `tools/extract-usage.py:583–586` her satırı doğrudan iki değişkene açar. `640–643` Python'un temel `ValueError` sınıfını yakalamaz. Tek run kimlikli karşılaştırma satırında CLI `main()` çağrısından `ValueError: not enough values to unpack (expected 2, got 1)` yükseldi. `references/measurement.md:11–13` sabit hata kodu vaat eder. Bu kontrolde gizli içerik sızıntısı gözlenmedi. |
| Düşük | Sonlu olmayan sayının tüm yazımları katı JSON okuyucuda aynı muameleyi görmüyor. | `tools/extract-usage.py:42–55` açık Infinity/NaN değerlerini `parse_constant` ile reddeder. Standart JSON sayı yazımı `1e400` Python kayan noktasındaki taşma nedeniyle `strict_json` içinde `inf` olarak kabul edildi. `references/measurement.md:19–23` sonlu olmayan sayıların reddedildiğini yazar. Token alanlarında tam sayı şartı ve dışa aktarımın `allow_nan=False` ayarı ayrı kontrollerdir. Bu gözlem token toplamına sonsuz değer yazıldığını göstermez. |

### İşlevlerin denetlendiği karşı örnekler

- Sekiz girdi, üç çıktı, iki önbellekten girdi ve bir muhakeme çıktı tokenı ile rapor toplamı 11, önbellek hariç girdi 6 çıktı. Tek “ç” çıktısı 2 UTF-8 baytı, aynı 10 saniyeyi kapsayan beş fazın duvar birleşimi 10 saniye oldu. Tüm fazlar ve araç çifti sağlanınca `coverage_complete=true` ve `complete_wall_union_seconds=10` elde edildi. Tek uygun yanıt araç çıktısıyla eşlendi. İlgili kod `extract-usage.py:93–111,178–183,309–324,361–402,426–442`.
- İki birikimli akış ayrı tanı kaydı üretir. Başlangıçsız veya azalan gözlem kendi akışına sebep ekler. Yanıt sayısı per-response kullanımından türetilir. Sağlayıcı maliyeti, etkin model ve aktif hesaplama süresi üretim şemasında null kalır. İlgili kod `extract-usage.py:214–278,328–358,398–402,440–455`. Hız/fiyat karşılaştırmasının gerçek maliyeti olmayan durumda null kalması beklenen davranıştır.
- Ayrı bellek içi CLI denemesinde dosya sisteminin giriş, çıkış ve stat işlemleri sentetik dosyalara yönlendirildi. Üretim `prefix`, `scan`, doğrulama ve `publish` çağrıları özgün haliyle çalıştı. Durum `PRODUCER_METADATA_ONLY`, çıkış kodu 0, çıktı özeti `b8a5e774c467e8b61f71c2e4dd71c8a1f0a39a5754de21e20dc4f5e40633b698` oldu. Bu deneme ana model, kontrol ve üst kanıt özeti bulgularını yayınlama sınırına kadar doğruladı. Faz/çakışma deneylerinde sentetik JSONL baytlarını sağlayan `prefix` ikamesi kullanıldı.
- Renderer konuya özel olarak `dispatch_authorized=false` üretir ve kalıcı state yazmaz (`scripts/workflow.py:1053–1056,1095–1103`). `references/context.md:9–11` özet kullanımını isteğe bağlı kılar. Dosya yolu sorunu bağımsız renderer'ı ve bu araçla özet üretmek isteyen akışı etkiler. Her normal yürütme komutunun bozuk olduğu sonucuna varılamaz.
- Şemanın tamamı kapalı nesneler, zorunlu alanlar, sayısal alt sınırlar ve enum/const yapılarını içerir. Çıktı aritmetiğini ek olarak `semantic_validate` denetler (`extract-usage.py:114–154,458–572`). Kontrol kaynağının doğruluğu ve dış kanıtın kökeni farklı bir doğrulama ihtiyacıdır.
- Hiç araç çıktısı olmayan kaynağın araç baytı toplamı null ve sebebi `tool_outputs_missing` olur (`extract-usage.py:355–357`). Böyle bir kaynak işe katıldığında tam kapsam false olur. Yalnızca metin yanıtı üreten bir ajan geçerli bir iş gerçekleştirmiş olabilir. Bu ölçekte “araç kullanılmadı” ile “araç kaydı yok” aynı görünür. Kanıt yokken sıfır atamak da doğru olmayacağından bu bir ölçüm kısıtıdır.

## Rol ve yönlendirme sözleşmesi

| Bileşen | Kurulu tanım | Sınır veya doğrulama |
|---|---|---|
| Koordinatör | `gpt-6.2-sol/xhigh` | İş bölümü ve kabul ölçütlerini önerir. Dosya yazma ve ajan başlatma yetkisi ana koordinatörde. `roles/coordinator.toml:1–9`, `roles/coordinator/SKILL.md:8–14`. |
| Mimar | `gpt-6.2-sol/xhigh` | Maliyetli teknik tercihleri somut ödünleşimlerle çözer. İş planı ve dosya sahipliğini ana koordinatöre bırakır. `roles/architect.toml:1–9`, `roles/architect/SKILL.md:8–14`. |
| Doğrulayıcı | `gpt-6.2-sol/xhigh` | Sabitlenmiş çıktıyı bağımsız inceler, raporlar. İncelenen çıktıyı düzenlemez. `roles/verifier.toml:1–9`, `roles/verifier/SKILL.md:8–14`. |
| Uygulayıcı | `gpt-6.2-sol/medium` | Sınırlandırılmış yazma alanı ve doğrulama sorumluluğu. Geçici alan uzmanlarına temel rol olur. `roles/implementer.toml:1–9`, `roles/implementer/SKILL.md:8–14`. |
| Araştırmacı | `gpt-6.2-sol/medium` | Kanıt, çıkarım ve belirsizliği ayırır, kaynakları ve varsa yazma kapsamını izler. `roles/researcher.toml:1–9`, `roles/researcher/SKILL.md:8–14`. |
| Limit değerlendirici | `gpt-6.1-terra/medium` | Kullanım/recovery belirsizliği için atanır. Rutin örneklemeyi arka plan Python aracı yürütür. Model kararı ve çalışan süreç ayrı bileşenlerdir. `private/limit-watcher/role.json:4–50`, `private/limit-watcher/SKILL.md:8–14`. |

Kurulu kök `SKILL.md:59–61` güncel üç xhigh ve iki medium varsayılanını açıkça tarif eder. `Workflow.settings(role,None)` ile altı rolün her birinde tabloyu yeniden elde ettim. Aynı hesaplamada koordinatöre açıkça medium tercih edilmesi de kabul edildi. Beş TOML'ın her birinde medium, high, xhigh, max ve ultra listeleniyor ve `scripts/workflow.py:1906–1920` seçimi izinli bu listeye göre sınırlandırıyor. Bu yüzden xhigh söz konusu üç rolün varsayılanıdır. Ana skill'in “higher … lower it again” cümlesi “varsayılanın altına inilemez” şeklinde yorumlanacaksa runtime bunu zorlamaz. Bu test mevcut politika metnindeki yorum farkını belirler. Gerçek sağlayıcıya gönderilmiş veya onun tarafından uygulanmış ayar ölçülmedi.

Beş TOML `SKILL.md` ve `MEMORY.md` yollarını kendi dizinine bağlar. Yükleyici `scripts/workflow.py:479–529` görevletme metnine bu içerikleri ekler. Her rol skill'inin 8. satırı hazırlık ve ayar kanıtı şartını koyar. Her rolün belleği beş satırdır ve henüz görevden aktarılmış gözlem içermediğini bildirir. Altı rol YAML'ının her birinin 5. satırında ve ana YAML'ın 5. satırında örtülü çağrı kapalıdır. Bu dosyalar mevcut kurulumun tanımlarını gösterir. Canlı hostun bir görevlendirmeyi kabul ettiği ayrıca kanıtlanmalıdır.

## Tam okuma çizelgesi

SHA-256 sütunu manifestteki tam değerin ilk 12 hanesidir. Her değer dosyanın gerçek baytlarıyla yeniden hesaplandı.

| Kurulu dosya | Satır | SHA-256 başlangıcı |
|---|---:|---|
| SKILL.md | 61 | b4f210210316 |
| agents/openai.yaml | 5 | d52c4c13fadb |
| private/limit-watcher/MEMORY.md | 5 | 36f9621015a4 |
| private/limit-watcher/SKILL.md | 14 | 60d7d18cd823 |
| private/limit-watcher/agents/openai.yaml | 5 | 99a776c04829 |
| private/limit-watcher/limit_watcher.md | 3 | 93e39048fc87 |
| private/limit-watcher/role.json | 53 | 8068e01656b3 |
| references/measurement.md | 112 | 6bcc977aa11b |
| roles/architect.toml | 9 | 39da8069c371 |
| roles/architect/MEMORY.md | 5 | 2d6718cf2d55 |
| roles/architect/SKILL.md | 14 | fa582e1671d8 |
| roles/architect/agents/openai.yaml | 5 | d680fe7349d7 |
| roles/coordinator.toml | 9 | 5f699ed84dd1 |
| roles/coordinator/MEMORY.md | 5 | f205d5b2036e |
| roles/coordinator/SKILL.md | 14 | c0deb5280582 |
| roles/coordinator/agents/openai.yaml | 5 | e1adb271d38d |
| roles/implementer.toml | 9 | de06de7a1680 |
| roles/implementer/MEMORY.md | 5 | c92c188485de |
| roles/implementer/SKILL.md | 14 | f44e330d80ec |
| roles/implementer/agents/openai.yaml | 5 | bf72f7555088 |
| roles/researcher.toml | 9 | fff2e6bb7099 |
| roles/researcher/MEMORY.md | 5 | ad97634f7573 |
| roles/researcher/SKILL.md | 14 | 823c3946eb10 |
| roles/researcher/agents/openai.yaml | 5 | 12143c3cee33 |
| roles/verifier.toml | 9 | e4108b494871 |
| roles/verifier/MEMORY.md | 5 | 39e8b7acd685 |
| roles/verifier/SKILL.md | 14 | 93d46cda0e8a |
| roles/verifier/agents/openai.yaml | 5 | 9803cb696bb7 |
| tools/extract-usage.py | 647 | 8a7a272a3bcd |
| tools/render-active-run.py | 39 | d10492e5c153 |
| tools/telemetry.schema.json | 952 | c3177f033200 |
