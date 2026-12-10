# OpenAI Codex native ekip canlı incelemesi

3 Aralık 2026 · Windows · Codex Desktop CLI `0.173.0-alpha.4.1`, App Server stdio · `gpt-6.2-sol / medium`

Doğrudan Codex'te J07 kargo fiyatı görevini üç yeni oturumda çalıştırdım. Tek ajan, iki native worker ve validation’a ara mesaj gönderme talimatı eklenen iki worker kollarının tamamı **7/7 bağımsız dış testi** geçti. Küçük aritmetik görev ve iptal sınaması ayrı E00 raporunda. [E00](E00-OLCUM-PILOTU-2026-12-03.md) · [J07 koşumları ve muhasebe](kanit/j07-native-live-2026-12-03/audit.json)

## J07 tek ajan ve native ekip

Üç kol aynı görev, fonksiyon imzaları, başlangıç dosyaları, gerçek sağlayıcı ve model ayarlarıyla açıldı. Git veya dosya araçlarına ihtiyaç bırakmamak için üç modül yapılandırılmış yanıtla alındı ve ölçüm istemcisi yalnızca üç hedefe yazdı. Ekip kolları `fork_turns: none` ile validation ve pricing'i açtı. Her oturumun ve alt oturumun etkili ayarı native `turn_context` ile doğrulandı. [J07 çalıştırıcı](kanit/j07_native_live.py) · [Yedi dış kabul testi](../agwf/j07/fixture.py)

| Kol | Ana + alt yanıt | Ham girdi | Cache girdi | Çıktı | Cache dışı girdi + çıktı | Native worker örtüşmesi | Süre | Kabul |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Tek ajan | 1 + 0 | 22.178 | 0 | 734 | **22.912** | — | 22,093 sn | 7/7 |
| Ekip, yalnız terminal teslim | 4 + 2 | 133.874 | 88.704 | 1.593 | **46.763** | 6,625 sn | 34,375 sn | 7/7 |
| Ekip, validation ara mesajı istendi | 5 + 3 | 179.070 | 153.344 | 1.913 | **27.639** | 10,487 sn | 42,297 sn | 7/7 |

| Aşama ve ajan | Terminal teslim kolu, yanıt ve cache dışı girdi + çıktı | Ara mesaj kolu, yanıt ve cache dışı girdi + çıktı |
|---|---:|---:|
| Ana · dispatch | 2 / 22.893 | 2 / 23.141 |
| Ana · `wait_agent` üreten yanıt | 1 / 282 | 2 / 1.126 |
| Ana · entegrasyon ve teslim | 1 / 1.106 | 1 / 852 |
| Validation · `send_message` üreten yanıt | 0 / — | 1 / 1.262 |
| Validation · terminal teslim | 1 / 22.051 | 1 / 819 |
| Pricing · terminal teslim | 1 / 431 | 1 / 439 |

Ara mesaj kolunda native `send_message` çağrısı `/root` hedefine yapıldı, sonra validation aynı turda terminal yanıt verdi. Mesajın istenen sabit metni taşıdığı açık kayıttan doğrulanamadı. Ek ana model yanıtı ikinci `wait_agent` çağrısını üretti. Bu iki yanıtın birlikte gözlenmesi, tekil örnekte ana ajanın ikinci isteğine mesajın neden olduğunu kanıtlamaz. Ara mesajlı kolda ham girdi ve yanıt sayısı daha yüksekken cached girdi farkı nedeniyle cache dışı toplam daha düşük çıktı. Bu sonucu token tasarrufu olarak genellemiyoruz. [Terminal teslim rolleri](kanit/j07-native-live-2026-12-03/team-quiet/receipt.json) · [Ara mesajın yapısal çağrı kaydı](kanit/j07-native-live-2026-12-03/team-mid/receipt.json)

## Canlı fork kontrolü

Önce her iki ana oturuma aynı tekil sentetik işaret verildi. Sonraki turda worker’a işareti geçmişten bulması, görmüyorsa `MISSING` demesi istendi. `none` kolu `MISSING` ve `all` kolu beklenen işareti döndürdü. İşaret iki `spawn_agent` çağrısına da kopyalanmamıştı. İşçinin gerçekten gördüğü token dizisi doğrudan yakalanmadı. Çağrıların ham mesaj temsilinin bayt eşitliği doğrulanmadığından bu kontrol geçmişin fiilî taşınmasını destekler, saf prompt farkı veya net token etkisi hesabını desteklemez. [Temiz oturum sonucu](kanit/fork-live-2026-12-03/none-result.json) · [Tam geçmiş sonucu](kanit/fork-live-2026-12-03/all-result.json)

İlk `all` denemesinde ana model açık model/effort alanlarıyla birlikte `all` istemini uygulamayı reddetti, native dispatch oluşmadı. Son eşleşmede iki çağrı da açık model ve effort alanını boş bıraktı. Etkili `gpt-6.2-sol / medium` ayarı iki alt oturumda native kayıttan doğrulandı. Tam fork rollout’u hem yeni child header’ını hem kopyalanmış parent header’ını taşıdı. Bu nedenle ilk tek-header doğrulayıcısı tam geçmiş kolunu eşleştiremedi. Oturumları yeniden çalıştırmadan mevcut kayıttan `thread_id` ve ölçülen `root_turn_id` ile gerçek child yanıtı çıkarıldı. Bu ayrım ekip tüketimini sayarken önemlidir. [Fork çalıştırıcısı](kanit/fork_live.py) · [Tam geçmişin yapısal kaydı](kanit/fork-live-2026-12-03/all-child-native.json)

## Kapanış

**Güçlü taraf**, alt oturum kimliği, gerçek tur örtüşmesi, bağlam devri ve tekil yanıt sayaçlarının birbirine bağlanabilmesi. **Gözlenen maliyet**, küçük ve bölünebilir iki işte ek dispatch ve entegrasyon yanıtlarının oluşması. J07 tek ajanı her iki ekip örneğinden hızlı bitirdi ve aynı dış kabulü geçti. Cache etkisini ve ara mesajın tekrarlanabilir etkisini ölçmek için sırası değiştirilen tekrarlar gerekir. Model çağrısı gerçekleşen ancak tamamlanamayan oturumlarda E00’daki tüketim boşluğu ayrıca geçerli. [Yanıt ve App Server sayaç denetimi](kanit/j07_native_audit.py) · [Sabit sürüm ve kontrollü olumsuz örnekler](RONTGEN-SONUC-2026-12-03.md)


## 5 Aralık 2026 iptal ve ara mesaj tekrarı

Native App Server `0.173.0-alpha.4.1` ve `gpt-6.2-sol / medium` ile E00 iptal ve ekip kolları tekrar geçti. İptal kolunda pricing `task_started` ve `turn_aborted` üretti. İki kullanım yüzeyinde de pricing'in tamamlanmış sayaç olayı yoktu. Ana ajan ve validation'ın kayıtlı altı yanıtı 66.389 cache dışı girdi ve çıktı tokenı içeriyor. Pricing için maliyet bilinmiyor. [İptal sonucu ve sayaç doğrulaması](kanit/tekrar-2026-12-05/audit.json)

Ekip kolunda toplam sonuç 67, ana ajan yedi yanıt ve tek native tur üretti. Validation iki native turda üç yanıt üretti. İlk tur içinde `send_message` çağrısı ve `/root` hedefi açıkça kaydedildi. `message` alanı opak bir değer olarak kaldı ve App Server da gövdeyi göstermedi. Bu yüzden beklenen metnin aynen teslimi ve ara mesajın tek başına ek model isteğine neden olup olmadığı açık. [Çağrı alanı kapsamı](kanit/tekrar-2026-12-05/team/rollout-1-marker-scope.json) · [Ekip olayları](kanit/tekrar-2026-12-05/team/app-events.json)

### xhigh ile erken ve geç iptal

Native App Server `0.174.0` üzerinden aynı sentetik görevin iki kolu çalıştırıldı. Denetleyici `turn/interrupt` çağrısını ilk kolda işçinin `turn/started` olayı üzerine, ikinci kolda işçinin ilk `thread/tokenUsage/updated` olayı üzerine gönderdi. İki işçi `interrupted` ve native `turn_aborted` bıraktı. İki ana tur `gpt-6.2-sol / xhigh` ve `completed` olarak doğrulandı. Erken iptal kolunda işçi `turn_context` veya kullanım kaydı üretmedi. Geç iptal kolundaki `gpt-6.2-sol / xhigh` işçisinin iptalden önce tamamlanan yanıtında **21.427 girdi, 59 çıktı, toplam 21.486 token** iki kayıt yüzeyinde eşleşti. Bu sayaç, tamamlanan yanıtı ölçüyor. İptalin kestiği olası sonraki model çalışması ve erken kolun gerçek tüketimi bilinmiyor. [Bağımsız sayaç denetimi](kanit/xhigh-iptal-2026-12-05/audit.json) · [Test çalıştırıcısı](kanit/e00_xhigh_cancel_boundary.py)
