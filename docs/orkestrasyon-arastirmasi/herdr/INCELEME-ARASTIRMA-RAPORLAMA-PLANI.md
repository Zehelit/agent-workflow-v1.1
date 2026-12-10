# Herdr — İnceleme, araştırma ve raporlama planı

2 Aralık 2026 · [İlk kaynak röntgeni](RONTGEN-2026-12-02.md) · [Ortak kanıt ve raporlama protokolü](../INCELEME-PROTOKOLU.md) · [Başlangıç commit’i](https://github.com/herdrdev/herdr/tree/e8d7d9705a7a2c89cef4dd42079379f05685af87)

## Araştırma soruları

- Arka plan server, client, named session, workspace, tab ve pane kimlikleri birbirine nasıl bağlanıyor? Yerel ve uzaktaki aynı isimli ajanlar nasıl ayrılıyor?
- Hangi sağlayıcıda durum ekran algılama ile, hangisinde native entegrasyonla geliyor? `idle`, `working`, `blocked`, `done` ve `unknown` durumlarının gerçek anlamı ne?
- Ajan prompt’unun terminale kabulü, native model turunun başlaması ve sonucun tamamlanması hangi üç kanıtla ayrılıyor?
- Birden çok pane aynı anda çalıştığında iş dağıtımını kim yapıyor? Terminal çalışma dizini ve worktree hangi katmanda ayarlanıyor?
- Client detach, server yeniden açma, pane kapanması ve sağlayıcı oturumu devamı aynı kalıcılık davranışını mı gösteriyor?

## Kaynak inceleme rotası

1. Dağıtım rehberi ve skill’deki kullanıcı akışını CLI/API şema çağrılarıyla eşleştir. Bir promptun yazılması, Enter, working ve settled durumlarının sözleşmesini adım adım çıkar. [distribution/agent-guide.md](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/distribution/agent-guide.md) · [skills/herdr/SKILL.md](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/skills/herdr/SKILL.md) · [src/api/schema/agents.rs](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/api/schema/agents.rs)
2. Agent ve pane event API’si, abonelik ve server wait davranışına geç. Görüldü ve tamamlandı ayrımının client veya server durumuna bağlı olduğu yerleri işaretle. [src/api/event_hub.rs](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/api/event_hub.rs) · [src/api/wait.rs](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/api/wait.rs) · [src/api/subscriptions.rs](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/api/subscriptions.rs) · [src/api/server/subscription_socket_tests.rs](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/api/server/subscription_socket_tests.rs)
3. Restore/attach belgeleri ve uygulama kaynaklarını oku. Native entegrasyon ve sağlayıcının çalıştığı platform kanıtını ayrı listele. [src/agent_resume.rs](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/agent_resume.rs) · [docs/next/website/src/content/docs/session-state.mdx](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/docs/next/website/src/content/docs/session-state.mdx) · [docs/next/website/src/content/docs/agents.mdx](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/docs/next/website/src/content/docs/agents.mdx)

## Deney sırası

İşletim sistemi ve terminal backend’i kaydedilerek ayrı isimli Herdr oturumu açılır. Makine ayarları ve kişinin açık pane’leri deney dışında kalır. İlk geçişte sentetik terminal çıktılarını ve kısa çalışan komutları kullan. Canlı sağlayıcı varsa her pane’den benzersiz çıktı/CLI oturum kimliği üret. Terminal bildirimlerini işlevsel çıktı doğrulamasıyla ilişkilendir.

| Kimlik | İşlem ve kontrol kolu | Toplanacak kanıt ve kabul ölçütü |
|---|---|---|
| HDR-01 | Aynı isimli işaretleri iki named session ve iki workspace’te oluştur, CLI’dan seç. | Pane/workspace/session kimlikleri ve yanlış hedefin çalışmaması. |
| HDR-02 | İki boş pane’de ayrı sağlayıcı oturumu veya CLI fikstürü aç, eşzamanlı kısa işler ver. | Fiziksel iki PID, cwd ve çalışma örtüşmesi. Pane sayısı ile native subagent sayısı ayrı. |
| HDR-03 | `agent prompt --wait` uygulamasında normal etkinlik, giriş gönderilmiş ama başlamamış iş ve zaman aşımı oluştur. | Terminale yazım, working olayı, stalled/timeout ve ayrı native bitiş. Eski terminal çıktısı yeni cevap sayılmamalı. |
| HDR-04 | Tanınan bir yerel onay işareti, normal bitiş ve tanınmayan bir durumu ayrı fikstürle üret. | Durum, detector kaynağı, ekran örneği ve yanlış pozitifler. |
| HDR-05 | Bir pane idle durumuna dönerken içinde ayrı arka plan süreci kalsın. | Herdr settled olayı ve hâlâ çalışan PID; gerçek iş kabulü için gereken ikinci gözlem. |
| HDR-06 | Client detach/reattach ve geçici server restart’ı ayrı uygula. | Pane kimliği, süreç canlılığı, shell geçmişi ve sağlayıcının native session restore kanıtı. |
| HDR-07 | Worktree’li ve ortak cwd’li iki pane işini karşılaştır. | Git branch, cwd, işaret dosyalarının konumu ve beklenmeyen yazı. |
| HDR-08 | CLI/API olay akışını yerel sağlayıcı kullanım kaydıyla eşleştir. | Gerçek sağlayıcı oturum kimliği, sayacı ve bulunamayan kayıt. Herdr terminal olayı sağlayıcı tokenı yerine kullanılmaz. |

## Raporlama ve kabul

Terminal yerleşimi ve event akışı, sağlayıcı durum/detector matrisi, prompt başlangıcı ve kabul kanıtı, platform ve restore sınırları, pane düzeyinde zaman çizgisi ve kapanış envanteri yer alacak. Sadece Herdr state’inden elde edilen durumlarla native sağlayıcıdan teyit edilen durumlar işaretlenecek. Uzak makine mevcut ise ayrı bir ek raporda aynı kimlik ve geri bağlanma senaryosu tekrarlanacak.
