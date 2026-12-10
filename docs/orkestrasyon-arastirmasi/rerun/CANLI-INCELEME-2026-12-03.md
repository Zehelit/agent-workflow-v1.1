# Rerun engine işçi çakışması ve geç akış hatası

3 Aralık 2026 · Rerun `8a0b679`, Windows x64 · Gerçek yerel Hono engine ve LibSQL · Yapay loopback model yanıtları

İki geçici worker aynı dosyaya yazdığında Rerun iki işi de `done` gösterdi. Dosyada son yazanın sonucu kaldı. Akış metinden sonra hata verdiğinde ise child run hatası kayda geçti, ancak parent kısmi metni tamamlanmış child sonucu olarak aldı. Bunlar gerçek engine ve dosya işlemi üzerindeki yerel karşı örneklerdir. Model yanıtları kontrollü fixture’dan geldi. [Koşum izleri](kanit/collision-stream-2026-12-03.json) · [Koşumu yeniden üretme](kanit/collision_stream_probe.mjs)

## Birinci tur ve paylaşılan dosyaya yazma

`delegate_tasks` ile iki geçici child, gerçek engine üzerinden aynı parent workspace’inde başlatıldı. Yalnızca sentetik `shared-AB.txt` ve `shared-BA.txt` dosyaları kullanıldı. İlk kontrolde A yazıp B’nin yazımı geldi. İkinci kontrolde yazım sırası tersine çevrildi. Her child gerçek `fs_write` araç çağrısı ve tamamlanma yanıtı üretti. [Paylaşılan workspace yolu](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/delegate.ts) · [Uçtan uca yerel gözlem](kanit/collision-stream-2026-12-03.json)

| Yazım sırası | Ajan durumları | Parent teslimi | Dosyadaki son değer |
|---|---|---|---|
| A → B | `done`, `done` | A ve B yazdıklarını raporladı | `B` |
| B → A | `done`, `done` | A ve B yine giriş sırasıyla raporlandı | `A` |

Araç açıklaması modele aynı dosyaya paralel yazılmamasını söylüyor. Engine iki denemede de bu kısıtı bağımsız olarak uygulamadı. İki `done` durumu iki sonucun birlikte korunmasını garanti etmedi. Ayrı dosya sahipliği veya deterministik birleştirme eklendiğinde bu özel çakışma önlenebilir. Ayrık dosya, iptal ve kısmi sonuçların korunduğu önceki deneyler ilgili röntgende. [İşçi iptali ve kısmi sonuç kanıtı](kanit/engine-observations.json)

## İkinci tur ve final öncesi sağlayıcı arızası

| Loopback yanıtı | Geçici child’ın ürün ilerleme durumu | Ana modele dönen sonuç |
|---|---|---|
| Metin yok, akış hatası | `error` | `(stopped: [object Object])` |
| `PARTIAL-BEFORE-FAILURE`, sonra aynı akış hatası | `done` | `PARTIAL-BEFORE-FAILURE` |

İki child’ın runtime’ı da `Streaming response failed: [500] fixture late error` hatası kaydetti. Sadece ikinci örnekte hata öncesi metin vardı. Parent turn her iki durumda da normal sonuç üretti. Böylece provider hatası, child ilerleme durumu ve parent sonuç metni arasında fark doğrudan gözlendi. Geç hata örneğinde kısa önizleme veya başarılı görünen metin, terminal başarı için yeterli kanıt değildir. Bu kontrol gerçek uzak sağlayıcının hata sıklığını ölçmez. [Child sonuç toplama kaynağı](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/sub-run-watch.ts) · [Metinli ve metinsiz hata kayıtları](kanit/collision-stream-2026-12-03.json)

**Güçlü taraf**, gerçek engine'in geçici işleri ayrı ayrı izleyebilmesi, giriş sırasıyla toplayabilmesi ve dosya çıktısını parent workspace’inde bırakması. **Gözlenen zayıflık**, aynı dosyada son yazanın kalması ve akış hatasının kısmi metin tarafından teslimde maskelenebilmesi. İzole Rerun engine’inde gerçek sağlayıcı bağlantısı mevcut değildi. Bu turun kullanım alanları fixture değerleri, gerçek token veya kota ölçümü açık. [Bağlantı ve kaynak kapsamı](RONTGEN-SONUC-2026-12-03.md)


## 5 Aralık 2026 motor ve Windows temizliği tekrarı

Yerel motor kontrollü sağlayıcıyla iki ters yazım sırasını ve iki akış hatasını yeniden çalıştırdı. Dosyada her iki sırada da son yazan kaldı. Metinsiz akış hatası `error`, kısmi metinden sonra aynı akış hatası `done` olarak göründü. [Motor tekrar kayıtları](kanit/tekrar-2026-12-05/engine-results.json)

Windows geçici SQLite dizini sorununu sınamak için aynı `delegate.test.ts` dosyası Node 26.13.1 ile de çalıştırıldı. **22 geçti, aynı iki dizin temizliği testi başarısız oldu.** İkisi de geçici child klasörünün var olmaya devam ettiğini gösterdi. Node sürümünü değiştirmek temizliği çözmedi. [Node 26 test kaydı](kanit/tekrar-2026-12-05/rerun-cleanup-v26.json)

Motorun kendi bağlantı API'si izole Codex sağlayıcı kaydını açtı ve `connected: false` döndürdü. Sağlayıcıya ait geçerli bağlantı olmadan gerçek model ve kota ölçümü açık kaldı. [Bağlantı ön kontrolü](kanit/tekrar-2026-12-05/native-auth.json) · [Çalıştırıcı](kanit/tekrar-2026-12-05/rerun_auth_probe.mjs)

### Windows geçici dizin kilidinin tekrar üretimi

Dosya kilidi bağımsız `@libsql/client` kontrolünde yeniden üretildi. WAL checkpoint ve 250 ms bekleme kilidi çözmedi. Çöp toplama ile işçi sürecinde yapılan hedefli tekrar, önceki iki delegasyon testinde üç gerçek geçici alt ajan dizinini silip **2/2** geçti. Bu sayı tanısal fikstüre ait. Ürünün kendi varsayılan silme çağrısı üçünde de `EBUSY` verdi. [Kontrolün tüm kolları](RONTGEN-SONUC-2026-12-03.md#windows-sqlite-bağlantısının-kapanışı)

### Codex abonelik bağlantısının cihaz girişi

Rerun’un cihaz giriş yordamı geçici test profili için OpenAI yetkilendirmesi başlattı. İlk kodun süresi doldu. İkinci girişte sağlayıcı onayı alındı, ancak test çalıştırıcısı Rerun bağlantısını yazmadan önce `db/client.js` çözümlemesinde hata verdi. Test çalıştırıcısı düzeltildi ve giriş öncesi Rerun bağlantı API’sinin `200` döndürdüğü doğrulandı. Bu hazır kodla açılan son cihaz girişinin süresi onay gelmeden doldu. Sağlayıcı bağlantısı ve iki gerçek alt ajanla canlı koşum açık. [İlk süre dolumu](kanit/xhigh-2026-12-05/auth-first-expiration.json) · [İkinci giriş ve yükleme hatası](kanit/xhigh-2026-12-05/auth-second-attempt.json) · [Son giriş durumu](kanit/xhigh-2026-12-05/auth-result.json) · [Cihaz girişi çalıştırıcısı](kanit/xhigh-2026-12-05/rerun_native_auth.mjs) · [Hazır delegasyon çalıştırıcısı](kanit/xhigh-2026-12-05/rerun_native_delegate.mjs)

### Rerun API ve Codex effort seçimi

Sabit Rerun revizyonunun gerçek `/agents` rotası, `gpt-6.2-sol` için açık `xhigh` değerini `400` ile reddetti. `high` ve `null` değerleri `201` ile kabul edildi. `high` Codex adaptörüne aynı değerle aktarıldı, `null` ise sağlayıcıya Rerun effort seçimi göndermedi. Ürünün kullandığı `ai-sdk-provider-codex-cli` ve gerçek Codex App Server ile yerel Responses kontrolü yapıldı. İzole Codex bağlantı yapılandırmasındaki `xhigh` varsayılanı, Rerun seçimi boşken isteğe `xhigh` olarak geçti. Adaptöre `high` açıkça verildiğinde istek `high` oldu. Canlı çalıştırıcı bu nedenle Rerun’da `null` gönderiyor, yalnız geçici bağlantının Codex yapılandırmasına `xhigh` yazıyor ve üç native turda efektif effort’u arıyor. Gerçek sağlayıcıyla ana ve iki alt tur doğrulaması için cihaz onayı gerekiyor. [Ürün API kaydı](kanit/xhigh-2026-12-05/effort-preflight.json) · [Codex SDK istek izi](kanit/xhigh-2026-12-05/sdk-effort-probe.json) · [Canlı çalıştırıcı](kanit/xhigh-2026-12-05/rerun_native_delegate.mjs)

Tam Rerun motoru, aynı geçici Codex profiliyle yerel sağlayıcıya karşı ayrıca sınandı. `0.174.0` kolunda ana tur native kayıtta `gpt-6.2-sol / xhigh` olarak başladı. Hem `0.174.0` hem Rerun’un sabitlediği `0.170.0` kolunda yerel sağlayıcı 65 saniye içinde istek almadı. Ayrı SDK kontrollerinde programlı oturum dosyası, MCP köprüsü ve akış modu yerel `xhigh` isteğini engellemedi. [0.174.0 motor kaydı](kanit/xhigh-2026-12-05/native-loopback.json) · [Native tur özeti](kanit/xhigh-2026-12-05/native-loopback-rollout-scope.json) · [0.170.0 motor kaydı](kanit/xhigh-2026-12-05/native-loopback-pinned.json) · [Oturum dosyası kontrolü](kanit/xhigh-2026-12-05/sdk-fixture-auth-control.json) · [Akış ve MCP kontrolü](kanit/xhigh-2026-12-05/sdk-stream-control.json)

### Windows süreç ortamı ve tam motor kabulü

Rerun işçi ortamı, izin verilen değişkenler dışındaki üst süreç değerlerini boşaltıyor. Windows `SystemRoot` varsayılan listede bulunmuyor. Geçici ajana yalnız `SystemRoot` verildiğinde, aynı Rerun motoru hem Codex `0.174.0` hem sabit `0.170.0` ile programlı yerel sağlayıcıya ulaştı. Her sürümde ana ajan ve iki alt ajan ayrı native kayıtlarda `gpt-6.2-sol / xhigh` kullandı. Dört sağlayıcı isteği, iki `done` alt görev ve `{ "validation": 2, "pricing": 65, "total": 67 }` ana kabulü doğrulandı. Yalnız `TEMP` ve `TMP` eklenen kontrol süre sınırında kaldı ve sıfır sağlayıcı isteği kaydetti. Canlı çalıştırıcı Windows’ta `SystemRoot` değerini yalnız geçici ajana geçiriyor. Gerçek OpenAI sağlayıcı koşumu için cihaz onayı açık. [0.174.0 kabul kaydı](kanit/xhigh-2026-12-05/native-loopback-windows-SystemRoot.json) · [0.170.0 kabul kaydı](kanit/xhigh-2026-12-05/native-loopback-pinned-SystemRoot.json) · [TEMP ve TMP kontrolü](kanit/xhigh-2026-12-05/native-loopback-windows-TEMP-TMP.json)
