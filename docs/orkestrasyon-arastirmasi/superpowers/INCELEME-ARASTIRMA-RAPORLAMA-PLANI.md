# Superpowers — İnceleme, araştırma ve raporlama planı

2 Aralık 2026 · [İlk kaynak röntgeni](RONTGEN-2026-12-02.md) · [Ortak kanıt ve raporlama protokolü](../INCELEME-PROTOKOLU.md) · [Başlangıç commit’i](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7)

## Araştırma soruları

- Planı kim okuyor, görev brief’i nasıl kuruluyor ve temiz alt ajan bağlamına hangi dosya ve kabul koşulları gidiyor? Skill talimatı ile hostun gerçekten uyguladığı sınır ayrı kaydedilecek.
- Uygulayıcı, görev inceleyicisi ve son inceleyici aynı değişikliğe hangi kanıtla bakıyor? İtiraz çözme, düzeltme turu ve ilerleme kaydının otoriteleri neler?
- Ayrı paralel görev skill’i hangi bağımsızlık koşullarında kullanılıyor? Plan içindeki sıralı uygulama ve aynı şekilli küçük işleri toplamak hangi farklı mekanizmalar?
- Model seçimi ve takip turları kararları nerede veriliyor? Talep edilen role/model ile hostun fiili araç seçimi nasıl doğrulanacak?
- Worktree, plan ledger, review paketi ve kompaksiyon sonrası toparlanma, sanal durumdan gerçek dosya ve commit’e nasıl bağlanıyor?

## Kaynak inceleme rotası

1. `subagent-driven-development` kararını yürütme planı ve worktree skill’iyle bağla. Uygulayıcı prompt’u, task brief script’i ve bekleme kurallarını sıraya koy. [skills/subagent-driven-development/SKILL.md](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/SKILL.md) · [skills/subagent-driven-development/implementer-prompt.md](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/implementer-prompt.md) · [skills/subagent-driven-development/scripts/task-brief](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/scripts/task-brief) · [skills/using-git-worktrees/SKILL.md](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/using-git-worktrees/SKILL.md)
2. Review paketi, görev inceleyici ve fix loop üzerinden şartname/kalite kabulü, itiraz ve son onay için girdi ve artefaktları çıkar. [skills/subagent-driven-development/scripts/review-package](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/scripts/review-package) · [skills/subagent-driven-development/task-reviewer-prompt.md](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/task-reviewer-prompt.md) · [skills/subagent-driven-development/references/fix-loop.md](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/references/fix-loop.md) · [skills/subagent-driven-development/references/final-review.md](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/references/final-review.md)
3. Paralel görev devri, küçük işi gruplama ve kesinti sonrası dönme akışını ayrı dallarda incele. Depodaki testin host, script veya model davranışından hangisini sınadığını ayır. [skills/dispatching-parallel-agents/SKILL.md](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/dispatching-parallel-agents/SKILL.md) · [skills/subagent-driven-development/references/batching.md](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/references/batching.md) · [skills/subagent-driven-development/references/resuming.md](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/references/resuming.md) · [tests/claude-code/test-subagent-driven-development-integration.sh](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/tests/claude-code/test-subagent-driven-development-integration.sh)

## Deney sırası

Aynı geçici Git repo için iki plan oluştur. Birinde bağımlı A→B ve ayrı gözden geçirme adımları, diğerinde farklı dosyalarda iki bağımsız hata olsun. Üç aynı şekilli küçük değişiklik ayrı bir gruplama senaryosu. Reponun mevcut script testlerini ve hostta gerçekten erişilebilen skill sürümünü başta kaydet. Her kolda salt test edilen dalda değişiklik üretilir.

| Kimlik | İşlem ve kontrol kolu | Toplanacak kanıt ve kabul ölçütü |
|---|---|---|
| SP-01 | Planı ve seçilmiş bağlamı bir uygulayıcıya ver. Ana sohbet geçmişinde bağımsız işaret tut. | Hazır brief, native tool call, child bağlamında gereken ve dışarıda kalacak veri. |
| SP-02 | A→B planını uygula, A henüz kabul almamışken B’nin başlangıcını izle. | Uygulayıcı ve inceleyici farklı oturum kimlikleri, A kabulü ve B’nin gerçek başlangıç sırası. |
| SP-03 | İki bağımsız hata için paralel skill’i kullan. Paylaşılan dosyaya dokunan üçüncü işi kontrol kolu yap. | Native atama anları, çalışma örtüşmesi, ayrılan dosya kapsamı ve entegrasyon diff’i. |
| SP-04 | Üç aynı şekilli küçük işi tek brief’te ve ayrı brief’lerde kıyasla. | Açılan oturum, model yanıtı, review sayısı, kabul ve yeniden iş. Token varsa host hesabıyla göster. |
| SP-05 | İnceleyiciye bir şartname hatası ve ayrı kalite sorunu içeren kontrollü commit ver. | Review paketi hash’i, bulgular, düzeltme turu, yeniden review ve kabul durumu. |
| SP-06 | Basit düzeltme ve mimari görev için önerilen model sınıfını incele, seçilen hostta fiili ayarı kaydet. | İstenen model, gerçek model/effort ve destek yoksa açıklama. |
| SP-07 | A kabulünden sonra oturumu kes veya kompaksiyonu simüle et. Ledger’dan yeniden başlat. | Worktree, commit, görev durumu, tekrar kullanılmayan teslim ve sıradaki açık görev. |
| SP-08 | Son review ve bitiş iş akışını uygula. Alternatif kolda bilinçli bir doğrulama engeli bırak. | Test sonucu, son review oturumu, kapanış durumu ve kalması gereken çalışma alanı. |

## Raporlama ve kabul

Uygulama ve review role şeması, skill seçimi karar tablosu, gerçek dispatch/inceleme zaman çizelgesi, model ve context fişleri, plan ledger örneği ve kesinti sonrası kalan iş listesi hazırlanacak. Prompt düzeyi talimatlar script testinden ve host davranışından ayrı etiketlenecek. Her sekiz senaryo için bağımsız çıktı kabulü veya açık engel kaydedilecek.
