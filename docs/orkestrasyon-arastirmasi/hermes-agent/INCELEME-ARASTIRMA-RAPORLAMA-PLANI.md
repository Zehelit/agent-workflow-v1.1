# Hermes Agent — İnceleme, araştırma ve raporlama planı

2 Aralık 2026 · [İlk kaynak röntgeni](RONTGEN-2026-12-02.md) · [Ortak kanıt ve raporlama protokolü](../INCELEME-PROTOKOLU.md) · [Başlangıç commit’i](https://github.com/NousResearch/hermes-agent/tree/d29f66638e99036b51c6f0fd566b9e443ce0201f)

## Araştırma soruları

- `delegate_task` host ve çağıranın rolüne göre hangi durumda arka planda handle, hangi durumda çağrı içinde sonuç döndürüyor?
- Varsayılan çocuk modeli, görev başına model rotası, araç seti, proje bağlamı ve terminal sahipliği nasıl belirleniyor? Ebeveyn geçmişi ile yönerge dosyalarının kapsamı ayrı çıkacak.
- Paralel havuz, iç içe devir, çocuk tur sınırı ve çalışma süresi aynı yapılandırmayı mı kullanıyor? Kapasite dolunca reddedilen, senkronlaşan ve kısmi dönen işler ayrılacak.
- Sonuçlar toplu, grup bazında veya bağımsız teslim edildiğinde ana ajan kaç kez uyanıyor? Bir gateway restart’ı ve kuyruk dolması teslimi nasıl etkiliyor?
- Çocuğun terminal süreci, kullanıcı onay isteği, iptal ve tekrar başlama durumlarında hangi kaynaklar korunuyor?

## Kaynak inceleme rotası

1. Dokümandaki yüzey ve route sözleşmesini config ile eşleştir. Girdi şemasından model ve araç rotasına, oradan çocuk bağlamı ve çalışma dizinine kadar izle. [website/docs/user-guide/features/delegation.md](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/website/docs/user-guide/features/delegation.md) · [agent/subagents/config.py](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/config.py) · [agent/subagents/spawn.py](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/spawn.py) · [agent/subagents/worktree.py](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/worktree.py)
2. Toplu ve arka plan yürütme kodunda havuz genişliği, derinlik, bağımlılık ve grup iletilerini belirle. Slot dolduğunda kontrolün geri dönüşünü testlere bağla. [agent/subagents/batch.py](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/batch.py) · [agent/subagents/background.py](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/background.py) · [tests/agent/subagents/test_delegate_batch_validation.py](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/tests/agent/subagents/test_delegate_batch_validation.py)
3. Kalıcı ve geçici teslim, yeniden oynatma ve isteğe bağlı toparlanma seçeneklerini birbirinden ayır. Bir teslimin ana ajanı gerçekten yeniden çalıştırıp çalıştırmadığına karar veren host katmanını belirle. [agent/subagents/results.py](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/results.py) · [agent/subagents/auto_resume.py](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/agent/subagents/auto_resume.py) · [tests/gateway/test_api_delegation_delivery_contract.py](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/tests/gateway/test_api_delegation_delivery_contract.py) · [tests/hermes_cli/test_cli_async_delegation_delivery.py](https://github.com/NousResearch/hermes-agent/blob/d29f66638e99036b51c6f0fd566b9e443ce0201f/tests/hermes_cli/test_cli_async_delegation_delivery.py)

## Deney sırası

Geçici Hermes profilinde süreleri farklı A, B, C görevleri ve bağımsız kabul işareti kullan. A ile B aynı grup, C ayrı grup olarak seçilebilir. Model harcamasından önce sağlayıcı kontrolü için mevcut testlerin sahte sağlayıcı yollarından başla. CLI, gateway ve API varyantlarının anlık bildirim yeteneğini kaydet. İnsan onayı için yerel ve etkisiz bir onay fikstürü kullan.

| Kimlik | İşlem ve kontrol kolu | Toplanacak kanıt ve kabul ölçütü |
|---|---|---|
| HER-01 | Tek işi one-shot ve sonradan mesaj alabilen oturumda ver. | Bekleyen çağrı veya erken handle, child oturum ID ve teslim alanı. |
| HER-02 | A/B/C’yi birlikte aç. Düşük çocuk tavanı ve dar derinlikle negatif kontrol yap. | Havuz örtüşmesi, tavan ihlali davranışı, child’ın yeniden görev açma sonucu ve başlayan gerçek tur sayısı. |
| HER-03 | Aynı grubu varsayılan toplu, bağımsız ve iki gruplu seçenekle çalıştır. | Her child bitişi, teslim birimi, ana turn ID ve başlama zamanı. Gruplamanın yürütmeden bağımsız etkisi ortaya konmalı. |
| HER-04 | Hazır sonuç varken bir gateway/istemciyi geçici olarak kapat ve yeniden aç. | Kalıcı olay, kabul veya replay, yinelenen teslim ve ana model turu ayrımı. |
| HER-05 | Çocuğu tur veya süre sınırına getir. Kullanılabilir kısmi çıktı verip vermediğini doğrula. | Durum, son çalışan tur, kısmi çıktı ve geçerli neden. |
| HER-06 | Arka planda child süreci ve yerel onay isteyen iş aç, sonra birini iptal et. | Terminal süreçlerinin sahipliği, onay hedefi, iptal sonrası kalan çocuk ve süreçler. |
| HER-07 | Varsayılan sağlayıcı ile açık model rotasında aynı zararsız alt işi yap. Bir geçersiz rota dene. | İstenen ve gözlenen route, kaynak ve model metadatası, yanlış fallback olup olmadığı. |
| HER-08 | Aynı A/B/C grubunda ayrı ve toplu teslimin token maliyetini çalıştırıcı/sağlayıcı izinden ölç. | Çocuk toplamı, ana yeniden açılma, cache ve kalite. Sayaç yoksa sonuç teslim sayısına sınırlandırılacak. |

## Raporlama ve kabul

Host × çalışma/teslim biçimi, çocuk başlatma ve temiz bağlam şeması, havuz ve grup zaman çizelgesi, terminal sahipliği ile iptal tablosu ve tekrar teslim matrisi hazırlanacak. Bildirim alan istemci, teslimi kabul eden Gateway ve yeni model yanıtı ayrı durum olarak kayda geçecek. Model ve araç seti politikası gözlenen ayarlarla eşleştirilecek.
