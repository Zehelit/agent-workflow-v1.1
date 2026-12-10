# T3 Code — İnceleme, araştırma ve raporlama planı

2 Aralık 2026 · [İlk kaynak röntgeni](RONTGEN-2026-12-02.md) · [Ortak kanıt ve raporlama protokolü](../INCELEME-PROTOKOLU.md) · [Başlangıç commit’i](https://github.com/pingdotgg/t3code/tree/6fce38c9423b9cf0c69c70a7def06ba1e747d608)

## Araştırma soruları

- Aynı sağlayıcı ve model, farklı sağlayıcı, ek effort, özel izin, worktree veya arka plan gereği olduğunda çağrı nasıl seçiliyor?
- Native çocuk, yönetilen child thread, üst seviye sohbet ve remote handoff ne zaman ayrı kimlikler alıyor? Hangi state yalnızca T3’te, hangisi sağlayıcıda bulunuyor?
- Yönetilen işin `next` alanı ve modelin tekrar sorgulamasını sınırlayan talimatlar gerçek yürütmede nasıl karşılık buluyor?
- İptal nerede bağlanıyor? İstek kimliği tekrarı, istemci kopması, desteklenmeyen rota ve kota engelinde hangi görevler kalıyor?
- Sağlayıcı adapteri ortak olay formatına neleri aktarıyor? Token, işçi ve ebeveyn thread eşleşmesi hangi yüzeyde gözlenebilir?

## Kaynak inceleme rotası

1. Kullanıcı talebi ve sağlayıcı talimatından araç rotasına git. Yönlendirme kararlarını opsiyon, mod ve yerleşim tercihine göre tabloya al. [packages/provider-core/src/server/orchestrationInstructions.ts](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/packages/provider-core/src/server/orchestrationInstructions.ts) · [packages/provider-core/src/server/orchestrationInstructions.test.ts](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/packages/provider-core/src/server/orchestrationInstructions.test.ts) · [apps/server/src/mcp/delegatedTaskModes.ts](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/delegatedTaskModes.ts)
2. MCP şeması ve handler’dan gerçek servis ve çağıran scope’una geç. Capability, delegate, status ve cancel yollarında hangi kimliklerin zorunlu olduğunu kaydet. [apps/server/src/mcp/toolkits/orchestrator/tools.ts](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/toolkits/orchestrator/tools.ts) · [apps/server/src/mcp/toolkits/orchestrator/handlers.ts](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/toolkits/orchestrator/handlers.ts) · [apps/server/src/mcp/OrchestratorMcpService.ts](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/OrchestratorMcpService.ts)
3. Codex adapter, worktree/checkpoint ve yerel sürecin kapanış davranışını testlerle bağla. Native olay ile T3 projeksiyonunu aynı olay akışında karşılaştır. [apps/server/src/orchestration-v2/Adapters/CodexAdapterV2.ts](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/orchestration-v2/Adapters/CodexAdapterV2.ts) · [apps/server/src/orchestration-v2/Adapters/CodexAdapterV2.test.ts](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/orchestration-v2/Adapters/CodexAdapterV2.test.ts) · [apps/server/src/orchestration-v2/CheckpointCaptureService.ts](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/orchestration-v2/CheckpointCaptureService.ts)
4. Yerel iptal ve erişilebilir remote yönlendirme yollarının sınırlarını ayrı çiz. [apps/server/src/mcp/TaskCancelUsageLimit.integration.test.ts](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/mcp/TaskCancelUsageLimit.integration.test.ts) · [apps/server/src/peer/RemoteDelegation.ts](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/peer/RemoteDelegation.ts) · [apps/server/src/peer/handoff/ThreadHandoff.ts](https://github.com/pingdotgg/t3code/blob/6fce38c9423b9cf0c69c70a7def06ba1e747d608/apps/server/src/peer/handoff/ThreadHandoff.ts)

## Deney sırası

Yerel demo proje ve iki kontrollü sağlayıcı instance tanımı kullan. Testkit ile yöntem kararları ve hataları çalıştır. Gerçek sağlayıcılara ayrılan koşumda aynı kısa görev, eşdeğer model/effort ve aynı kabul testi kullanılır. Rota farkı gereken senaryoda istem ve fiili ayar, kullanıcının izin verdiği sağlayıcılarla ayrı kaydedilir.

| Kimlik | İşlem ve kontrol kolu | Toplanacak kanıt ve kabul ölçütü |
|---|---|---|
| T3C-01 | Aynı sağlayıcı, başka sağlayıcı, ek ayar ve worktree koşullarını sırayla değiştir. | Seçilen araç, capability dönüşü, asıl adapter ve thread türü. |
| T3C-02 | Eşdeğer işi native child, yönetilen child ve bağımsız sohbet olarak başlat. | Ürün ve sağlayıcı kimlikleri, parent bağları, gerçek cwd ve ayrı işaret dosyaları. |
| T3C-03 | Yönetilen iki kısa işi birlikte başlat. Birinin tamamlanmasını geciktir. | Handle, `next`, işçi örtüşmesi, bildirim sayısı ve kontrol çağrıları. |
| T3C-04 | Bir görevi erken iptal et, bir görevi kendi bitimine bırak. Aynı isteği tekrar gönderme koşulunu ayrıca sınayarak fiziksel süreç sayısını gözle. | Task ID, cancel akışı, sağlayıcı terminal durumu ve varsa kimlik temelli tekrar önleme. |
| T3C-05 | Eksik sağlayıcı, desteklenmeyen model ve kota engelini testkit ile üret. | Türkçe karşılığı anlaşılır hata, oluşturulmayan veya geride kalan thread, sessiz rota değişimi olup olmadığı. |
| T3C-06 | Worktree’ye ayrılan aday ve ortak çalışma alanlı adayda aynı işaret yolu kullan. | Hangi fiziksel checkout’a ne yazıldığı, kapanınca ne korunduğu ve checkpoint kapsamı. |
| T3C-07 | İki yalıtılmış runtime varsa remote iş açma ve mevcut thread handoff’u ayrı dene. | Kaynak/hedef ortam, doğru repo, ayrı oturum kimliği ve native oturum sürekliliği gözlemi. |
| T3C-08 | Native ve yönetilen kollar için adapter olayları ile yerel kullanım kayıtlarını mutabık kıl. | Parent-child zinciri, response/account kapsamı, cache ve eksik sayaçlar. |

## Raporlama ve kabul

Sekiz senaryonun ekinde route karar ağacı, kimlik eşleme tablosu, T3/sağlayıcı olay biçimi, aynı modelin fiili metadata doğrulaması, iptal ve hata matrisi, worktree çıktı testi ve uzak yol koşulları bulunacak. Arayüzde görünür başarı, gerçek adapter makbuzu ve bağımsız kabul testine bağlanmalı.
