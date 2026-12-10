# Context Mode canlı log ve token karşılaştırması

3 Aralık 2026 · Context Mode `1b35f94`, `v2.2.4` ile aynı kaynak ve build yolları · Windows · Codex Desktop App Server · `gpt-6.2-sol / medium`

İki eşlenmiş görev çiftinde hem ham Codex shell hem Context Mode, **80.287 baytlık** aynı logdan ortadaki doğru işareti ve çalışan Python sürecinin **17** çıkış kodunu döndürdü. İndeksli yol yerel rollout’ta kaydedilen araç çıktı temsilini yaklaşık **%80** küçülttü. Aynı model ve kabul koşulunda iki örnekte de cache dışı girdi + çıktı düştü. Canlı cache dağılımı kollar arasında farklı olduğu için rakamlar bu koşumların net gözlemidir. [İki çiftin native yanıt ve araç izi](kanit/live-context-pairs-2026-12-03.json) · [Yerel MCP röntgeni](RONTGEN-SONUC-2026-12-03.md)

## Birinci tur ve araç çağrısı sınırları

Her eşlenmiş çiftte log hash’i, model ve effort, işaret konumu ve beklenen çıktı aynıydı. İlk çift ham ve sonra indeksli sırada, ikinci çift indeksli ve sonra ham sırada çalıştı. Ham kol Codex shell’e filtrelenmemiş log gönderdi. Model gerçek görünür çıktı kesildiğinde hedefli okuma yaptı. Context Mode kolu `ctx_execute` içinde gerçek alt süreç durumunu `EXIT_STATUS` olarak yazıp stdout’u indekse verdi ve `ctx_search` ile ortadaki satırı geri çağırdı. Local `approval` ayarı yalnızca bu sentetik test oturumunda `ctx_execute` ve `ctx_search` için verildi. Otomatik hook yönlendirmesi teste dahil edilmedi. [Canlı çalıştırıcı](kanit/live_context_probe.py)

| Çift ve yol | Yanıt | Ham girdi | Cache girdi | Çıktı | Cache dışı girdi + çıktı | Araç çıktı temsili | Süre |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 · Ham shell | 4 | 126.010 | 90.752 | 169 | **35.427** | 42.070 B | 18,485 sn |
| 1 · Context Mode | 4 | 93.172 | 68.224 | 273 | **25.221** | 8.489 B | 19,172 sn |
| 2 · Ham shell | 4 | 126.212 | 111.616 | 272 | **14.868** | 42.067 B | 24,812 sn |
| 2 · Context Mode | 4 | 93.142 | 82.176 | 254 | **11.220** | 8.489 B | 16,641 sn |

Her iki ham koşumda ilk büyük rollout araç çıktısı kesilmişti ve kritik işaret o ilk yanıtta yoktu. Hedefli son okuma işareti buldu. İndeksli koşumda discovery, execute ve search yanıtları ölçüme dahildir. İşaret search yanıtında bulundu. **Cache dışı girdi + çıktı farkı ilk çiftte −10.206 (%28,8), ikinci çiftte −3.648 (%24,5).** Ham girdi iki çiftte de düştü. Süre etkisi ilk çiftte +0,687 sn ve ikinci çiftte −8,171 sn. Bu iki küçük örnekten abonelik kotası veya kararlı hız çarpanı çıkarılamaz. Araç çıktı baytı yerel rollout temsilinin boyutudur. Model tüketimi ayrı native `token_usage_record` kayıtlarından geldi. [Sayaçlar, aynı fikstür hash'leri ve kabul](kanit/live-context-pairs-2026-12-03.json)

## İkinci tur ve olumsuz kontroller

- **Exit kodu.** İlk ham koşum Python sürecinin gerçek `17` kodu yerine PowerShell yolunda görünen genel `1`i raporladı. İkinci fikstürde iki kolda da gerçek alt süreç kodu açıkça iletildi. Eski koşum geçerli kabul sayılmadı ve harcaması kaydedildi. Context Mode’un `ctx_batch` yolunda bir komutun `exit 17`nin metinde görünmemesi önceki yerel kontrollü testte ayrı bir bulguydu. Bu canlı deneyde explicit `ctx_execute` sarmalayıcısı kullanıldı. [Yerel exit deneyi](RONTGEN-SONUC-2026-12-03.md#alt-ajanlar-komut-sırası-ve-hata-görünürlüğü)
- **Araç keşfi ve yetki.** Context Mode MCP listede görünse bile ilk indeksleme çağrısı `MCP tool call requires approval, but approval policy is never` döndü. Aynı oturumdaki search boş indeksi sorguladı. Son koşum yalnız ilgili iki yerel araç için açık izinle tekrarlandı ve dört kabulden ikisi bu yoldan elde edildi. Önceki başarısız indeksleme denemelerinin yanıt ve kullanım kayıtları aynı kanıtta kaldı. [Olumsuz ve başarılı koşumlar](kanit/live-context-pairs-2026-12-03.json)

**Güçlü taraf**, host zaten çıktıyı kesiyor olsa bile orta satırı daha küçük görünür girdiyle bulabilmesi. **Operasyon sınırı**, MCP’nin listelenmesi, indeksleme izni ve komutun gerçek hata kodunun korunması üç ayrı koşul. Küçük ve doğrudan aramayla çözülen loglarda ek araç şemasının ve keşif çağrısının sabit maliyeti bu deneyde ölçülmedi. Bu rapor yalnızca büyük çıktının ilk adımda açılmasının istendiği sentetik görevler için ürün davranışı gösteriyor.


## 5 Aralık 2026 shell ve MCP tekrarı

Kurulu Git for Windows'ın Bash dizini yalnız test sürecinde PATH başına alındı. Node, test yardımcısının verdiği minimal ortamda Bash'i buldu. Aynı kaynak revizyonunda `#1358` ve aynı grup içindeki **8/8** kontrol geçti. Kaynak değiştirilmedi. [Yerel shell testi](kanit/tekrar-2026-12-05/pointer-shell.log)

Aynı veri hash'iyle bir ham ve bir indeksli gerçek Codex koşumu tekrarlandı. İndeksli kolda yalnız `ctx_execute` ve `ctx_search` çağrılarına önceden test izni verildi. İki kol da aynı orta satırdaki kimliği ve Python'un gerçek **17** çıkış kodunu verdi. Her ikisinde dört kayıtlı model yanıtı oluştu. Cache dışı girdi ve çıktı toplamı ham kolda 35.448, indeksli kolda 25.182 oldu. Tek eş ve cache durumu bu sayının genellenmesini sınırlıyor. [Ham koşum](kanit/tekrar-2026-12-05/p1-raw.json) · [İndeksli koşum](kanit/tekrar-2026-12-05/p1-indexed.json)
