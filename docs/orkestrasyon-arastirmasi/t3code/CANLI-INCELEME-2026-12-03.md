# T3 Code canlı yönetilen görev teslimi

> **5 Aralık 2026 kapsam kararı.** Bu belgedeki `gpt-6.1-sol` koşumları tarihsel kayıt olarak tutuluyor. Bunlardan çıkarılan görev kabulü, süre, token ve model davranışı sonuçları değerlendirme kapsamı dışında. Yeni model koşumları kendi ayar ve kanıtlarıyla belgelenir.

## GPT-6.2 Sol / xhigh tekrarı

T3 Code `v0.1.13`, taşınabilir Codex CLI `0.174.0` ve açık `--option reasoningEffort=xhigh` kullanıldı. Bloklayan kolda ana ve yönetilen alt ajan `65` verdi. Teslim `acknowledged` durumuyla mevcut ana tura bağlandı. İlk arka plan koşumunda çocuk `65` verdi ve teslim `delivered` oldu. İlk ana tur çalışır durumdayken istemcinin 105 saniyelik bekleme sınırı doldu. [Bloklayan kayıt](kanit/xhigh-2026-12-05/prior-blocking.json) · [İlk arka plan kaydı](kanit/xhigh-2026-12-05/prior-background.json)

Tekrarda ana ajana arka plan görevini kuyruğa aldıktan sonra ilk turu `QUEUED` ile kapatması açıkça söylendi. T3 sonucu `delivered` olarak kaydetti ve ikinci ana native tur açıldı. Alt ajan ve ikinci ana tur `65` verdi. Ana ajanın iki turu ve alt ajanın tek turu native kayıtta `gpt-6.2-sol / xhigh`. Her üç tur da `task_complete`. CLI, ikinci ana turdaki sonucu 28,969 saniyede döndürdü. Bu koşum, ilk turun yerini teslim için boşalttığı akışın uçtan uca kanıtı. [Native ve ürün mutabakatı](kanit/xhigh-2026-12-05/yield-background.json) · [T3 durum gözlemi](kanit/xhigh-2026-12-05/background-observation.json) · [Çalıştırıcı](kanit/live_managed_probe.py)

## Tarihsel koşumlar

3 Aralık 2026 · Taşınabilir T3 Code `v0.1.13` · Windows x64 · Codex CLI `0.163.0` · `gpt-6.1-sol`

T3 Code baştan sona iki gerçek Codex işi yönetti. Her iki kolda ana model `t3-code-direct.delegate_task` çağırdı ve T3 ayrı yönetilen child thread açtı. Child ve parent iki kolda da bağımsız hesaplanan `65` sonucunu verdi. Bloklayan kolda sonuç mevcut ana turda alındı. Arka plan kolunda child tamamlandıktan sonra yeni bir ana native tur oluştu ve sonuç orada sunuldu. [T3 ve native Codex mutabakatı](kanit/live-managed-2026-12-03.json) · [Koşum kodu](kanit/live_managed_probe.py)

| Kol | T3 completion wake | Terminal teslim kaydı | Ana native tur / yanıt | Child tur / yanıt | Cache dışı girdi + çıktı | CLI süre |
|---|---|---|---:|---:|---:|---:|
| Bloklayan | `settled_only` | `acknowledged`, mevcut ana run | 1 / 3 | 1 / 1 | 50.896 | 40,781 sn |
| Arka plan | `always` | `delivered`, `observedByRunId: null` | 2 / 5 | 1 / 1 | 76.015 | 40,671 sn |

Arka planda ikinci ana tur ayrı native turn kimliği ve bir model yanıtı taşıdı. T3'ün `delivered` kaydı ile sonucun aynı run içinde tüketildiğini işaretleyen acknowledgement ayrı alanlar. Her beş native tur ayrı sayaç taşıdı. Hem parent hem yönetilen child’ın T3 turn verisi `main_agent` ve `hasSubagents: false` dedi. Ekip toplamını bulmak için child’ın T3 thread bağlantısı ve native kimliği ayrıca izlenmeli. [SQLite olay ve native response özeti](kanit/live-managed-2026-12-03.json)

**Güçlü taraf**, normal bloklayan ve arka plan yollarında gerçek model tesliminin, ayrı child kimliğinin ve yeni ana turun gözlenebilmesi. **Gözlenen maliyet**, arka plan yolunda ayrı bir ana bağlam açılması. Her kol tek örnek ve sıra sabit. Cache dağılımı farklı, ayrıca launch argümanında `medium` istendiği halde native turn context `effort` alanını vermedi. Fark yalnız wake politikasına atfedilemez. Kaynaktaki `task_status` acknowledgement hata/retry ve blocking cancel testleri ayrı adapter düzeyinde. Bu canlı pilot uzak sağlayıcı, iptal ve iki kardeş tesliminin gruplanmasını kapsamadı. [Hedefli karşı kontroller](RONTGEN-SONUC-2026-12-03.md#iki-turlu-şüpheci-denetim)

### Windows layout vakalarının kök nedeni

Windows değişken sözdizimiyle yapılan hedefli tekrarda ürünün tırnaklı layout komutları iki kez `failed` döndü. Tırnaksız ve boşluksuz yollarla iki worktree hazırlandı. Dört testin geçmesi bu dört beklentinin doğrulandığı anlamına geliyor. Ayrı Node kontrolü, tırnaklı komutun Windows argv ayrıştırmasında `exit 1` verdiğini ve `windowsVerbatimArguments` ile çalıştığını gösterdi. [T3 Code röntgeni](RONTGEN-SONUC-2026-12-03.md#windows-layout-komutunun-ayrıştırma-kontrolü)
