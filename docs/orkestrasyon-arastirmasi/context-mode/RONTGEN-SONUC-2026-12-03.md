# Context Mode — Kaynak ve çalışma röntgeni

3 Aralık 2026 · [Deney planı](INCELEME-ARASTIRMA-RAPORLAMA-PLANI.md) · [İlk kaynak röntgeni](RONTGEN-2026-12-02.md) · [Kanıt manifesti](kanit/manifest.json)

Context Mode, ajanların araç çıktısını bağlama taşıma biçimini değiştiren bir MCP sunucusu ve host hook seti. Komutu yerelde çalıştırabiliyor, büyük stdout’u proje indeksine yazıyor ve ajana kısaltılmış bir yanıt veya arama yolu veriyor. Oturumun önceki olaylarını da yerelde tutarak kompaksiyon sonrasında ilgili kayıtları geri çağırabiliyor. Ajanları host oluşturuyor. Context Mode mevcut ana ve alt ajanların çalıştırabileceği araçlara göre yönlendirme kararı alıyor. [Akış ve host sözleşmeleri](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/docs/how-it-works.md) · [Alt ajan politikası](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/core/policy/subagent.ts)

## Sürüm ve ortam

Yerel kaynak ve paket `1b35f94992a8e3f1ccd770a9fdb822b72971c958`, Windows x64 ve Node `24.21.0`. Kararlı `v2.2.4` etiketi `cd8c0d231998b7742e15c8dea9113b6f4471f90f`. İki uç arasındaki Git farkında `src/` ve `build/` değişikliği görülmedi. Dokuz farkın tamamı README, istatistikler ve ilgili görsellerde. npm bağımlılıkları ayrı geçici Git kopyasında yaşam döngüsü betikleri kapalı çözüldü. Son denemelerde SHA-256 doğrulanmış taşınabilir Git Bash kullanıldı. Doğrudan MCP koşumu `--agent codex` ile, upstream replay koşumu varsayılan Claude Code adapter’ıyla yapıldı. [Sabit kaynak](https://github.com/mksglu/context-mode/tree/1b35f94992a8e3f1ccd770a9fdb822b72971c958) · [v2.2.4](https://github.com/mksglu/context-mode/releases/tag/v2.2.4) · [CI](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/.github/workflows/ci.yml) · [Katkı belgesi](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/CONTRIBUTING.md)

## Girdi, depolama ve yanıt

```mermaid
flowchart TD
    A[Host araç çağrısı] --> B[PreToolUse kararı]
    B -->|İzin| C[Host aracı yürütür]
    B -->|Yönlendirme| D[Model ctx_execute veya ctx_batch çağırabilir]
    C --> E[PostToolUse ve hostun yanıt olanakları]
    D --> F[Yerel komut ve stdout]
    E -->|Desteklenen host ve büyük çıktı| G[Proje SQLite ve tam metin indeksi]
    F --> G
    F --> H[Özet veya sınırlı çıktı]
    G --> I[ctx_search ve oturum kapsamı]
    J[Olay günlüğü] --> K[Kompaksiyon sonrası state bloğu ve recall]
```

MCP çağrısında proje `cwd` veya Codex’in ilettiği çalışma dizininden, oturum kimliği istek meta verisinden veya host ortamından çözülür. Bunlar yoksa süreç yerelinde üretilen oturum kimliği kullanılır. `session`, `worktree` ve `project` arama kapsamları indeks satırlarını farklı filtreler. Doğrudan MCP deneyinde aynı proje içindeki başka oturum işareti `worktree` ve `project` aramasıyla buldu. Ayrı worktree’deki oturum yalnızca `project` ile buldu. [MCP giriş noktası](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/entries/server.ts) · [Arama](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/core/tools/search.ts) · [Kapsam matrisi](kanit/boundary-results.json)

| Host ve olay | Araç veya işlev | Davranış ve kanıt düzeyi |
|---|---|---|
| Codex `PreToolUse` | Bash adıyla gelen büyük dosya dökümü | Derlenmiş hook 185.998 baytlık girdiyi engelledi ve `ctx_execute` seçeneğini gösterdi. Ajanın o seçeneği çağırması ayrı bir adım. `live` yerel hook deneyi. |
| Codex `PreToolUse` | Düzenleme ve kendi MCP araçları | Yapay policy hatasında `apply_patch` ve `ctx_search` için engel yanıtı çıkmadı. Bash için `deny` çıktı. `live` yerel hook deneyi. |
| Codex `PostToolUse` | Native araç yanıtı | Adapter’ın kendi yanıt şemasında yerinde değiştirme alanı yok. Yapay hata koşumunda stdout boş ve süreç kodu 0. Hostun gerçek model bağlamı ölçülmedi. `source` ve `live` yerel hook deneyi. |
| Codex `SessionStart(compact)` ve `UserPromptSubmit` | State bloğu, `ctx_resume`, sorguyla geri çağırma | Adapter ve test kontratı okundu. Tam kompaksiyon replay’i Claude Code adapter’ıyla yapıldı. Gerçek Codex model oturumunda kompaksiyon `blocked`. |
| Claude Code `PostToolUse` ve kompaksiyon | Büyük native yanıtı arşivleme ve geçmişi geri getirme | Offline replay’de kısa hook yanıtları ve iki senaryoda beklenen geri çağırma doğrulandı. Host replay `mock`. |
| Pi, OpenCode, OMP | Süreç içi entegrasyonlar ve kompaksiyon | Adapter kayıtları süreç içi teslim yöntemleri tanımlıyor. Hedefli suite bu yolların kontratlarını kapsıyor. `source` ve `mock`. |

[Adapter matrisi](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/adapters/table.ts) · [Codex adapter](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/adapters/codex.ts) · [Hook kararları](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/core/hooks/dispatch.ts) · [Hata ve kapsam kanıtı](kanit/boundary-results.json)

## Alt ajanlar, komut sırası ve hata görünürlüğü

- Hook bir `agentId` görürse alt ajan politikasına geçebiliyor. Kendi MCP araçları görünen ajan A sınıfında doğrudan yönlendirilebiliyor. Shell görünen B sınıfı `run.mjs` ve `search.mjs` üzerinden yardım alabiliyor. Araç kümesi bilinmeyen veya bu iki olanağı da bulunmayan C sınıfında ulaşılabilirlik öncelikli kararlar uygulanıyor. Canlı bir Codex alt ajanının hangi hook meta verisini sağladığı bu deneyde ayrıca gözlenmedi. [Sınıflandırma](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/core/policy/subagent.ts) · [Testler](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/tests/0016-subagent.test.mjs)
- `ctx_batch`, üç komutu tek MCP çağrısında sıralı çalıştırdı. İkinci komuta yazılan `exit 17` üçüncü komutu durdurmadı. Üç bağımsız işaret dosyası oluştu ve 96 baytlık toplu arama yanıtında üç işaret gözlendi. MCP yanıtı `isError: false` döndü ve `17` yanıt metnine yansımadı. Kaynakta scheduler `r.error` ile duruyor. Tamamlanan bir shell işleminin sıfır dışı kodu ayrı `exitCode` alanında. Bu nedenle önceki komutun başarısının gerekli olduğu işlemlerde toplu başarı bayrağı komut kabulü için yetersiz. [Batch kodu](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/core/tools/batch.ts) · [Üç yerel tekrar](kanit/probe-results.json)
- Veri kökü bir dosyayla işgal edildiğinde `ctx_search` `EEXIST` ile hata verdi. Policy hatası ayrı test enjeksiyonuyla üretildi. Dört hook denemesinde süreç kodu 0 kaldı. `PreToolUse` büyük shell çıktısına yol açabilecek çağrıya deny verirken kendi MCP çağrısına izin verdi. `PostToolUse` hata yolunda değiştirme kararı dönmedi. İzin çıktısı, MCP hizmetinin erişilebilir olduğunun garantisi olarak kullanılamaz. [Fallback kodu](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/core/hooks/fallback.ts) · [Deney kayıtları](kanit/boundary-results.json)

## Gözlem ve tüketim

Üç ayrı Git fixture’ında aynı 3.000 satırlık log okundu. Ham çıktı her seferinde **185.998 bayt**, `ctx_execute` yanıtı **1.821 bayt**, üç `ctx_search` yanıtı toplam **2.579 bayt**. Dört görülebilir metin yanıtı birlikte **4.400 bayt**, ham stdout’tan **%97,63 daha az**. Baş, orta ve son işaretleri **9/9** bulundu. Negatif sorgu üç koşumda da hedef değerleri getirmedi. Arama çağrıları üç ek araç sonucu üretti. Model isteği, cache ve kota bu deneyde ölçülmedi. [Ölçüm](kanit/probe-results.json)

| Aynı çıktı | UTF-8 bayt | Bayt / 4 | Yerel `o200k_base` |
|---|---:|---:|---:|
| Ham log | 185.998 | 46.499,5 | 43.842 |
| `ctx_execute` ve üç arama | 4.400 | 1.100 | 1.071 |

Tokenizer yalnızca dört görünür metin bloğunu ve ham karşılığını saydı. Araç çağrı parametreleri, sistem girdisi, mesaj çerçevesi ve sağlayıcı sayaçları bu sayımın dışında. [Tokenizer kanıtı](kanit/tokenizer-proof.json)

Upstream offline benchmark 9 senaryoyu üçer kez çalıştırdı. Yürütme hatası 0, kalite hatası 1. `c-install-log` beklenen dizeyi çıkaramadı. `c-small` için medyan ham çıktı 22 bayt, batch yanıtı 133 bayt. Kompaksiyon replay’lerinde 6 ve 40 olay sonunda iki senaryoda da beklenen bilgi geri geldi. Bağımsız model cevabı üretilmedi. Üst projenin yayımladığı canlı A/B ayrı bir Claude Code deneyidir. Repo metodolojisinde 20 görev × iki kol × üç tekrar ve eşit model/effort ile `input`, `cache_creation`, `cache_read` ve `output` sayaçları kullanılmış. Yerel Codex eklenti etkisi için bu rakamlar genellenemez. [Benchmark kayıtları](kanit/test-benchmark-summary.json) · [Yayımlanan A/B yöntemi](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/bench/live/README.md)

## Deney matrisi

| Deney | Sonuç | Kanıt düzeyi ve sınır |
|---|---|---|
| CM-01 | 185.998 B ham, 1.821 B doğrudan MCP, üç tekrar. İndeks geri okuması 9/9. | `live` yerel MCP. Kontrol ham stdout. [Kayıt](kanit/probe-results.json) |
| CM-02 | Tek `ctx_batch` çağrısında üç komut. Ortadaki sıfır dışı koddan sonra işaret dosyası yazıldı. Hata yanlışlıkla genel başarı kabul edilirse maskeleme riski var. | `live` yerel MCP. Üç bağımsız tekil MCP çağrısının süre karşılaştırması `not_run`. [Kayıt](kanit/probe-results.json) |
| CM-03 | Sentineller baş/orta/son, iki UTF-8 sözcük ve dosya yolu içeren işaret satırlarına kondu. 9/9 hedef, 0/3 negatif sorguda hedef sızıntısı. JSON benchmarkı ek olarak geçti. | `live` yerel MCP. Bütün sorgu türleri için bağımsız sıralama doğruluk oranı `not_run`. [Arama](kanit/probe-results.json) · [Benchmark](kanit/test-benchmark-summary.json) |
| CM-04 | Üç oturum/worktree durumu × üç filtre, 9/9 beklenen görünürlük. MCP araç listesinde dokuz araç. | `live` yerel MCP ve gerçek Git worktree. Oturum ID’leri yapay. Gerçek native alt ajan hook görünürlüğü `blocked`. [Kapsam](kanit/boundary-results.json) |
| CM-05 | İki replay senaryosu, üçer tekrar. Kompaksiyon sonrasındaki beklenen recall iki senaryoda var. | `mock` host replay. Canlı model devamı `blocked`. [Benchmark](kanit/test-benchmark-summary.json) |
| CM-06 | İşgal edilmiş veri yolu gerçek `EEXIST`. Yapay policy hatasında normal araç ve MCP izin, riskli PreToolUse Bash deny, PostToolUse boş. | `live` yerel süreç ve `mock` hata enjeksiyonu. Host bağlamı ile mevcut bir DB’nin bozulma/onarımı `not_run`. [Kayıt](kanit/boundary-results.json) |
| CM-07 | İzole `CODEX_HOME` içinde `codex login status` sonucu `Not logged in`. | `blocked` yerel gerçek model A/B. Sağlayıcı input/cache/output ve model doğruluğu açık. |
| CM-08 | 9 offline benchmark, bir kalite hatası. Bayt/4 tahmini ve yerel tokenizer ayrı ölçüldü. | `mock` replay ve `live` yerel tokenizer. [Benchmark](kanit/test-benchmark-summary.json) · [Tokenizer](kanit/tokenizer-proof.json) |

## Kapanış

Büyük araç çıktısının tamamının ajan bağlamına dönmesini önleyen yerel yol çalışıyor ve sorgulanabilir bilgi yerelde kalıyor. Ölçülen kazanca ek arama çağrıları dahil edildi. Küçük çıktı ve kalite hatası, her işte daha az metin veya eşit doğruluk beklemek için yeterli dayanak olmadığını gösteriyor. Batch kullanıldığında komut çıkış kodu ayrı doğrulanmalı. Windows hedefli suit Git Bash’ten sonra **600 geçti, 1 hata, 2 atlandı**. Kalan hata `#1358` testinde `shellArgs` fonksiyonunun `undefined.split` alması. Kurulum denemesinde Git Bash öncesi sonuç 592 geçti, 9 hata, 2 atlandı. Gerçek Codex A/B, native alt ajan görünürlüğü ve model devamı açık bırakıldı. Sıralı araştırmadaki bir sonraki aday Hermes Agent. [Test özeti](kanit/test-benchmark-summary.json)

## AGWF için ikinci denetim

- **CM-07 · Upstream canlı token sonucu önceki raporda eksik kalmıştı.** 120 oturumluk Claude Code A/B’de görev bazlı medyan tasarruf `−%6,72`, fresh input medyan tasarrufu `−%18,58`. Negatif değer ek tüketim demek. Ayrı 21 Ekim verisinde büyük görevlerin görünür araç çıktısı medyanı `4.694,5 → 734,5` bayt, dört görevin ayrı tasarruf oranlarının medyanı `−%19,56`. Grupların ham medyanları `55.897 → 60.390`, bunların oranı `+%8,04` artış. İki istatistik farklı toplama yöntemlerinden geliyor. `big-tests` yaklaşık `%27,77` kazanırken `big-json` yaklaşık `%74,50` daha fazla girdi işledi. Tarihsel Claude deneyleri Codex/J07 için doğrudan oran vermez. [120 oturum özeti](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/bench/live/results/aggregate.json) · [Görev bazlı son A/B](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/bench/live/results/ab-final2.json)
- **CM-07/08 · Sabit başlangıç maliyeti ve ek tur.** Upstream’in iki küçük Claude görevinde araç seti 27’den 36’ya çıktı ve ilk cache read/write prefix toplamı yaklaşık 1.200 token büyüdü. Ek araç şeması ve ek arama dönüşleri görünür tool çıktı tasarrufundan ayrı sayılmalı. Önceki yerel `185.998 → 4.400` ölçümü yalnız ilgili araç yanıtlarını kapsar. AGWF’de kısa JSON, hash veya dosya adresi kullanılan aşamalarda varsayılan bir arama katmanı eklemek için önce aynı işin gerçek istek sayısı ve giriş/cache dağılımı ölçülmeli. [Yayımlanan prefix deneyi](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/bench/RESULTS.md#L141) · [Yerel çıktı](kanit/probe-results.json)

## İki turlu şüpheci denetim

### Tur 1 — Kaynak ve çağrı zinciri

`ctx_stats`, veritabanındaki üretilen ve döndürülen metin baytlarından `max(0, produced-returned)` hesabı yapıyor. “About tokens kept out” satırı 4 bayt/token sabitiyle tahmin. Project ve all-time tabloları da aynı proje veritabanı toplamını kullanıyor. Arama varsayılan `worktree` kapsamında çalışıyor. Aynı worktree'deki başka oturumlar dahil olabiliyor ve worktree bellek dosyaları eklenebiliyor. `session` kapsamı bu bellek dosyalarını içermiyor. Oturum yalıtımı veya sağlayıcı kullanımı gereken bir ölçümde varsayılan kapsam ve araç içi tahmin tek başına yetersiz. [Stats hesabı](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/core/tools/stats.ts#L159-L166) · [Token tahmini](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/core/tools/stats.ts#L335-L343) · [Arama kapsamı](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/core/tools/search.ts#L503-L528)

### Tur 2 — Birim ve kapsam karşı kontrolü

Üç ham MCP tekrarında 185.998 baytın execute ve üç geri çağırma sonrası 4.400 bayta indiğini yeniden hesapladım. Aynı metinde bayt/4 farkı 45.399,5, `o200k_base` farkı 42.771. İkisi de sadece metin. Ayrı `ctx_stats` çağrısı her tekrarda 3.074 bayt görünür cevap ekliyor. Ölçüm aracı gerçek model akışına sokulursa kendi maliyeti de oluşur. Canlı A/B'nin kontrolünde ise hostun modele fiilen verdiği çıktı kullanılmalı. Diske yazılmış tam stdout'un host tarafından kesilmeden modele gideceğini varsaymak kazancı abartabilir. [Ham MCP tekrarları](kanit/probe-results.json) · [Tokenizer sonucu](kanit/tokenizer-proof.json) · [Kapsam ve host gözlemleri](kanit/boundary-results.json)


## 5 Aralık 2026 yeniden doğrulama

Daha önce Windows'ta kırılan `#1358` kontrolü, kurulu Git Bash'in yürütülebilir yolu test ortamına açıkça verildiğinde geçti. Ham ve MCP indeksli gerçek model kolları da tekrar kabul edildi. [Canlı ve yerel tekrar](CANLI-INCELEME-2026-12-03.md#5-aralık-2026-shell-ve-mcp-tekrarı)
