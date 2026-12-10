# OpenAI Codex E00 canlı ölçüm pilotu

3 Aralık 2026 · Windows · Codex CLI `0.173.0-alpha.4.1`, App Server stdio · `gpt-6.2-sol / medium`

Üç yeni, Goal’süz native oturum doğrudan OpenAI sağlayıcısıyla çalıştırıldı. Tek ajan ve ekip aynı sentetik görevi bağımsız aritmetik kontrolünden geçirdi. Ekipte iki ayrı native child, ana tura bağlı 11 tekil model yanıtı, validation ara mesajı ve aynı validation oturumuna takip turu görüldü. İptal kontrolünde pricing'in native turu kesildi. Pricing için kullanım kaydı bulunmadığından bu kol yalnızca kayda geçen yanıtların tüketimini gösteriyor. [Ortam kaydı](kanit/e00-2026-12-03/manifest.json) · [Yeniden üretilen ölçüm](kanit/e00-2026-12-03/audit.json)

## Koşumlar

Kullanıcı işi dört sayıdan pozitifleri saymak, iki sayının kareleri toplamını almak ve iki sonucu toplamak. Dış doğrulayıcı `validation: 2`, `pricing: 65`, `total: 67` sonucunu verilen sayılardan hesapladı. İptal kolunda aritmetik doğrulamanın yanında pricing için native `interrupted` ve `turn_aborted`, validation için `task_complete` şartı arandı. Çalıştırıcı her kolu ayrı geçici dizin ve yeni thread ile başlattı. Koşum başına terminal bekleme sınırı 150 saniyeydi. Ekipte ara mesaj ve takip turu özellikle istendi. [Çalıştırıcı ve istemler](kanit/e00_live.py) · [Kabul ve muhasebe doğrulayıcısı](kanit/e00_audit.py)

| Kol | Ana + child yanıtı | Ham girdi | Cache girdi | Cache dışı girdi | Çıktı | Cache dışı girdi + çıktı | Geçen süre | Kabul |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Tek ajan | 1 + 0 | 21.516 | 0 | 21.516 | 17 | **21.533** | 4,578 sn | Geçti |
| İki native alt ajan | 7 + 4 | 238.364 | 150.912 | 87.452 | 373 | **87.825** | 17,687 sn | Geçti |
| Pricing iptali | 5 + 1 kayıtlı | 130.007 | 86.528 | 43.479 | 266 | **43.745 kayıtlı** | 13,235 sn | İptal kontrolü geçti, pricing kullanımı belirsiz |

İlk child tur aralıkları ekipte 2,652 sn, iptal kontrolünde 1,519 sn örtüştü. Bu süre native tur olaylarından geliyor. Kayıtlar sunucu içi yürütme veya sağlayıcının işlemci zamanı hakkında ayrı ölçüm vermiyor. [Ekip sonucu ve child bağlantıları](kanit/e00-2026-12-03/team/result.json) · [İptal sonucu](kanit/e00-2026-12-03/cancel/result.json) · [İptal edilen child'ın rollout kaydı](kanit/e00-2026-12-03/cancel/rollout-2.json)

## Ekip koşumunda aşama ve yanıtlar

| Oturum | Çıktıyı üreten model yanıtı | Yanıt sayısı | Ham girdi | Cache girdi | Çıktı | Cache dışı girdi + çıktı |
|---|---|---:|---:|---:|---:|---:|
| Ana | İki `spawn_agent` | 2 | 43.422 | 0 | 196 | 43.618 |
| Ana | Üç `wait_agent` çağrısı | 3 | 65.982 | 65.408 | 63 | 637 |
| Ana | `followup_task` | 1 | 22.079 | 21.888 | 54 | 245 |
| Ana | Entegrasyon ve nihai yanıt | 1 | 22.228 | 21.632 | 17 | 613 |
| Validation | `send_message` | 1 | 21.131 | 0 | 28 | 21.159 |
| Validation | İlk terminal teslim | 1 | 21.171 | 21.120 | 5 | 56 |
| Validation | Aynı thread’de takip turunun teslimi | 1 | 21.244 | 20.864 | 5 | 385 |
| Pricing | Terminal teslim | 1 | 21.107 | 0 | 5 | 21.112 |

Ana oturum toplamı 45.113, validation 21.600, pricing 21.112 cache dışı girdi ve çıktı tokenı. Her satır, eylemi üreten **yanıtın tamamının** tüketimi. Dolayısıyla `send_message` satırındaki 21.159 değeri, mesaj politikasının marjinal maliyet tahmini olarak kullanılamaz. İlk validation yanıtı aynı zamanda oturumun ilk model çağrısıydı. Ara mesajın marjinal etkisini ölçmek için ayrıca aynı görevde ara mesaj olan ve olmayan kollar gerekir. `wait_agent` yanıt satırları da bekleme süresi boyunca token biriktiğini göstermez. [Ana rollout](kanit/e00-2026-12-03/team/rollout-0.json) · [Validation rollout](kanit/e00-2026-12-03/team/rollout-1.json) · [Pricing rollout](kanit/e00-2026-12-03/team/rollout-2.json)

## Ölçüm kontrolü ve kalan sınırlar

1. `response_id` birincil sayaç kimliği. Her yanıt `thread_id`, `turn_id` ve `root_turn_id` ile eşlendi. Yerel turn context tüm ölçülü ve iptal edilen oturumlarda `gpt-6.2-sol / medium` gösterdi. Team'deki 11 model yanıtı dört native turdaydı. Validation'ın ilk turu iki yanıt, aynı thread'deki takip turu bir yanıt üretti.
2. Yanıtların toplamı, sayaç kaydı bulunan **altı oturumun** her birinde native `token_count` son değeri ve App Server `thread/tokenUsage/updated` son değeriyle uyuştu. Cache ve reasoning alt kümelerinin sınırları ve ham girdi + çıktı eşitliği denetlendi. Yayımlanan kayıtlar yapısal olaylar, sayaçlar ve sentetik nihai yanıtla sınırlı.
3. İptal edilen child'da `task_started`, model/effort ve `turn_aborted` var. Tamamlanmış `token_usage_record` veya App Server token güncellemesi bulunmadı. Provider'ın iptal öncesinde yaptığı işlem ve kullanım bilinmiyor. Audit bu oturumu `usage: null` ve `missing_usage_threads` ile gösteriyor.
4. İşin modelden beklediği davranışlar bilerek kollar arasında değişti. 21.533 ve 87.825 değerleri aynı görev için iki bireysel pilot ölçümü. Bu deney örneği, doğal delegasyonun genel çarpanını veya abonelik kotası karşılığını çıkarmaya yeterli değildir. Maliyet karşılaştırmasında aynı sağlayıcı, eşlenmiş görev ve cache koşulu, bağımsız kabul ve tekrarlı koşum gerekir.

Pilot ölçüm zinciri **tamamlanmış yanıtlar için doğrulandı**. İptalde tamamlanmamış yanıtın kullanımını ölçememe sonraki testlerde de kapsama işlenecek. [Tek ajan App Server olayları](kanit/e00-2026-12-03/solo/app-events.json) · [Ekip App Server olayları](kanit/e00-2026-12-03/team/app-events.json) · [İptal App Server olayları](kanit/e00-2026-12-03/cancel/app-events.json)

Kanıtı model çağırmadan yeniden hesaplamak için araştırma klasöründen `python -B openai-codex/kanit/e00_audit.py openai-codex/kanit/e00-2026-12-03 --out <yeni-dosya>` çalıştırılabilir.


## 5 Aralık 2026 iptal telemetrisi tekrarı

Aynı iptal senaryosunda pricing için ikinci kez `task_started` ve `turn_aborted` oluştu. Pricing'in native kullanım kaydı ve App Server token güncellemesi yine gelmedi. Denetleyici eksik kaydı `missing_usage_threads` olarak taşıdı. [Yeni mutabakat](kanit/tekrar-2026-12-05/audit.json)
