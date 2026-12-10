# Context Mode — İnceleme, araştırma ve raporlama planı

2 Aralık 2026 · [İlk kaynak röntgeni](RONTGEN-2026-12-02.md) · [Ortak kanıt ve raporlama protokolü](../INCELEME-PROTOKOLU.md) · [Başlangıç commit’i](https://github.com/mksglu/context-mode/tree/1b35f94992a8e3f1ccd770a9fdb822b72971c958)

## Araştırma soruları

- Hangi host ve tool olayı tam çıktıyı bağlama ekler, arşivler veya arama ile değiştirir? Başarısız hook ya da eksik MCP’de normal araç ne yapıyor?
- Tek yürütme ile toplu yürütmenin etkisi ne? Araç çağrısı, gerçek komut çalışması, sonuç baytı ve birden fazla model isteği ayrı ölçülecek.
- Oturum, worktree ve proje kapsamı aynı belgeyi nasıl görür? Alt ajan için koruma, elindeki ctx araçlarına veya shell’e göre nasıl değişir?
- Büyük çıktı sıkıştırıldığında hedef bilginin tamamı geri bulunabiliyor mu? Hız, model tokenı, arama ek turları ve kompaksiyon sonrası başarı ayrı sonuçlar.
- Paket benchmarklarının offline replay ve canlı ölçüm kolları hangi host ve sayım yöntemlerine dayanıyor?

## Kaynak inceleme rotası

1. Codex adapter, hook karar noktası ve fail-open davranışını host sözleşmesiyle bağla. Her olay için tetikleyici, yönlendirme, hata ve gözlem alanı çıkar. [src/adapters/codex.ts](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/adapters/codex.ts) · [src/core/hooks/decision.ts](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/core/hooks/decision.ts) · [docs/how-it-works.md](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/docs/how-it-works.md)
2. `ctx_execute`, `ctx_batch` ve `ctx_search` akışını verinin yazıldığı yerden modele verilen yanıta kadar çiz. İç içe araç çağrısı, komut sırası ve arama kapsamı ayrı kutularda. [src/core/tools/execute.ts](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/core/tools/execute.ts) · [src/core/tools/batch.ts](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/core/tools/batch.ts) · [src/core/tools/search.ts](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/core/tools/search.ts) · [src/core/store/fts.ts](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/core/store/fts.ts)
3. Alt ajan aracı ve shell görünürlüğüne göre koruma durumunu, aynı worktree’de erişim ve kompaksiyon sonrası geri çağırma ile beraber oku. [src/core/policy/subagent.ts](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/src/core/policy/subagent.ts) · [tests/0016-subagent.test.mjs](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/tests/0016-subagent.test.mjs) · [tests/0009-compaction-memory.test.mjs](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/tests/0009-compaction-memory.test.mjs)
4. Depodaki replay ve canlı A/B yöntemini tabloya al. Hangi metrik varsayım, hangisi hostun gerçek token sayacı yaz. [bench/README.md](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/bench/README.md) · [bench/live/README.md](https://github.com/mksglu/context-mode/blob/1b35f94992a8e3f1ccd770a9fdb822b72971c958/bench/live/README.md)

## Deney sırası

Sabit tohumla büyük log, JSON, test çıktısı, çok dilli metin ve tekil sentinel üret. Sentinel konumu dosyanın başı/ortası/sonunda değişecek. Arama sonucuna gömülmeyen ham dosya başına checksum al. Aynı görevde eklenti açık/kapalı kolları temiz oturumlarda ve dengeli sırada yürüt. Önce sahte Codex adapter/yerel araç testleri, sonra erişilebilir hostta gerçek yanıt sayaçları kullan.

| Kimlik | İşlem ve kontrol kolu | Toplanacak kanıt ve kabul ölçütü |
|---|---|---|
| CM-01 | Aynı dev logu normal araç ve `ctx_execute` ile oku. | Ham stdout baytı, görülen tool cevabı baytı, indeks satırı ve hedef sentinel kabulü. |
| CM-02 | Üç komutu tek tek ve `ctx_batch` ile ver. Araya kontrollü hata koy. | Tool çağrı sayısı, komutların native sırası, hata sonrası çalışan işler, modele dönen bilgi. |
| CM-03 | Seyrek API işaretleri, Unicode, dosya yolu ve sayısal anahtar için arama yap. | Beklenen ID, sıralama ve yanlış eşleşme sayısı. Yanlış kısaltma, tekrar sorgulama ve gecikme kaydedilmeli. |
| CM-04 | Ana ve alt oturumlarda session/worktree/project kapsamı ve ctx aracı görünürlüğünü değiştir. | Arama kapsamı, gerçek araç listesi, sızıntı/eksik erişim, hosta göre koruma tablosu. |
| CM-05 | Büyük araç çıktısından sonra kompaksiyon oluştur ve bir önceki kanıta dayalı işi sürdür. | Host yaşam döngüsü olayı, geri gelen bilgi ve bağımsız doğru cevap oranı. |
| CM-06 | Hook veya index geçici erişilemezken sıradan ve yönlendirilmesi beklenen çağrı gönder. | Dönüş sebebi, fallback yolu, DB bütünlüğü ve ham çıktının bağlama girip girmediği. |
| CM-07 | Eklenti açık/kapalı kolda aynı görev ailesini aynı model, effort ve sırayla test et. | Gerçek input/cache/output, tekrar sorguları, doğruluk ve süre. Yeterli örnek yoksa model maliyetine genelleme yapma. |
| CM-08 | Offline benchmarkı sabit örnekte yeniden hesapla, doğrudan token sayımı ile bayt/4 tahminini karşılaştır. | Tahmin ve gerçek ölçüm ayrı tablolar, format ve dil kaynaklı farklar. |

## Raporlama ve kabul

Host × hook × araç matrisi, ham çıktının yaşam döngüsü diyagramı, indeks kapsamı, alt ajan koruma doğrulaması, en az bir arama kalite metrik seti ve açık/kapalı A/B özeti teslim edilecek. Native sayaç yoksa giriş baytı bağımsız ölçü olarak kalacak. Kritik bilgi geri getirilemiyorsa token kazancından ayrı başarısızlık olarak yazılacak.
