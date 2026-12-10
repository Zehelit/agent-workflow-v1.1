# Codex++ — İnceleme, araştırma ve raporlama planı

2 Aralık 2026 · [İlk kaynak röntgeni](RONTGEN-2026-12-02.md) · [Ortak kanıt ve raporlama protokolü](../INCELEME-PROTOKOLU.md) · [Başlangıç commit’i](https://github.com/BigPizzaV3/CodexPlusPlus/tree/f14c28d8804b503c6fa07f7661c07f765a04e5d7)

## Araştırma soruları

- Bir Codex sohbetinden MCP aracına, profil seçiminden dış CLI’ya kadar çağrıyı kim sahipleniyor? Uygulamaya eklenmiş konfigürasyon, araç keşfi ve aracın gerçek çağrılması hangi ayrı gözlemlerle kanıtlanıyor?
- Sınır hangi kimliğe uygulanıyor? Aynı kayıtlı profil ve farklı profiller, ayrı MCP süreçleri, yönetici UI ve yeniden açılan süreçler kuyruk davranışını nasıl değiştiriyor?
- Profil ayarları hangi sağlayıcılarda model, oturum devamı, çalışma dizini ve düşünme düzeyini etkiliyor? Ürün yönlendirme ve dış CLI’nın fiili ayarlarını ayrı doğrula.
- Kuyruğun dolması, çalışan veya bekleyen işin iptali, çalışma süresi aşımı ve kuyruk sahibinin kaybında hangi durum ve yan etkiler kalıyor?
- Ağ geçidi sayaçları ile görev kimliğinin ilişkisi nerede kopuyor? Kullanımın ağ geçidinden geçmeyen CLI’larda nasıl kanıtlanacağı belirlenecek.

## Kaynak inceleme rotası

1. Ürün rehberinin MCP kayıt, araç keşfi ve yerel yenileme ayrımını yönetici komutuna kadar izle. Yönetici ekrandaki durumu hangi backend kaynağından çiziyor, belgeye bağla. [docs/agent-collaboration.md](https://github.com/BigPizzaV3/CodexPlusPlus/blob/f14c28d8804b503c6fa07f7661c07f765a04e5d7/docs/agent-collaboration.md) · [apps/codex-plus-manager/src-tauri/src/agent_collaboration_commands.rs](https://github.com/BigPizzaV3/CodexPlusPlus/blob/f14c28d8804b503c6fa07f7661c07f765a04e5d7/apps/codex-plus-manager/src-tauri/src/agent_collaboration_commands.rs)
2. MCP girişinden submit, wait, get ve cancel yoluna git. Zaman aşımı, çalışma dizini ve konfigürasyon önceliğini sağlayıcı başına tabloya dök. [crates/codex-plus-core/src/agent_collaboration/mcp.rs](https://github.com/BigPizzaV3/CodexPlusPlus/blob/f14c28d8804b503c6fa07f7661c07f765a04e5d7/crates/codex-plus-core/src/agent_collaboration/mcp.rs) · [crates/codex-plus-core/src/agent_collaboration/executor.rs](https://github.com/BigPizzaV3/CodexPlusPlus/blob/f14c28d8804b503c6fa07f7661c07f765a04e5d7/crates/codex-plus-core/src/agent_collaboration/executor.rs)
3. Çekirdek profil sınırı, kuyruk sözleşmesi, kiralar ve süreç sahipliğini testlerle eşleştir. Frontend varsayılanlarının backend ile hangi durumda ayrışabileceğini kaydet. [crates/codex-plus-core/src/agent_collaboration/mod.rs](https://github.com/BigPizzaV3/CodexPlusPlus/blob/f14c28d8804b503c6fa07f7661c07f765a04e5d7/crates/codex-plus-core/src/agent_collaboration/mod.rs) · [crates/codex-plus-core/src/agent_collaboration/queue_owner.rs](https://github.com/BigPizzaV3/CodexPlusPlus/blob/f14c28d8804b503c6fa07f7661c07f765a04e5d7/crates/codex-plus-core/src/agent_collaboration/queue_owner.rs) · [crates/codex-plus-core/tests/all/agent_collaboration_queue.rs](https://github.com/BigPizzaV3/CodexPlusPlus/blob/f14c28d8804b503c6fa07f7661c07f765a04e5d7/crates/codex-plus-core/tests/all/agent_collaboration_queue.rs)
4. Ağ geçidindeki kullanım arka ucunu ayrı incele. Token, cache, fiyat tahmini ve yerel üçüncü taraf CLI çıktısı arasındaki bağı sahte kayıtlar ve gerçek oturum kimliğiyle kontrol et. [crates/codex-plus-core/src/gateway/usage.rs](https://github.com/BigPizzaV3/CodexPlusPlus/blob/f14c28d8804b503c6fa07f7661c07f765a04e5d7/crates/codex-plus-core/src/gateway/usage.rs)

## Deney sırası

Geçici profil kökü ve kurulum sınırı oluştur. Rust/Node sürümü, sağlayıcı CLI yolları ve hangi profillerin kullanılabilir olduğunu yaz. Öngörülebilir CLI fikstürünün işlem kimliği, çalışma dizini ve stdin alımı raporlanır. Hızlı işler ve tutulan bir çalışma işareti kullanılarak kuyruk gözlenebilir. Kullanıcıya ait aktif Codex profili ve oturumları deneyin hedefi değildir.

| Kimlik | İşlem ve kontrol kolu | Toplanacak kanıt ve kabul ölçütü |
|---|---|---|
| CXP-01 | Bir geçici yönetici/MCP profilinde kayıt geçişini başlat. Hazır ve eksik CLI kollarını ayır. | Konfigürasyon farkı, araç listesi, sürüm ve gerçek çağrı dönüşü. UI’daki keşif durumu tek başına başarılı işi kanıtlamaz. |
| CXP-02 | Aynı profile A/B/C ver. Eşzamanlılık 1 ve 2 ayarlarında tekrarla. | Task ID, süreç PID, sıra ve zaman aralığı. Sıra ve anlık kapasite çekirdek kaydıyla uyuşmalı. |
| CXP-03 | Kısa bir iş çalışan halde bekleme kuyruğunu tavana kadar doldurup bir iş daha ver. İkinci profili ayrı gözle. | Bekleyen ve çalışan sayılarını ayır. Fazla talebin çekirdekte yeni kayıt üretip üretmediğini ve profil bağımsızlığını kararlaştır. |
| CXP-04 | Aynı dizine iki kısa görev gönder, ardından farklı worktree’lerle tekrarla. | Dizin uyarısı, fiziksel cwd ve işaret dosyaları. Eşzamanlılık ayarı kendi başına dosya izolasyonu sayılmaz. |
| CXP-05 | Bir bekleyen ve bir çalışan işi ayrı iptal et. Zaman aşımını yerel test mekanizmasıyla tetikle. | Kuyruk ilerleme sırası, süreç çıkışı, slotun boşalma zamanı ve kalmış dosyalar. |
| CXP-06 | Kuyruk sahibi geçici MCP sürecini kontrollü kapat, başka süreçten açılan işi ayır. | Kira ve sahip süreç kimlikleri, hangi işin failed olduğu, yeni sahibin sıraya tekrar katılma zamanı. |
| CXP-07 | Aynı kısa girdiyi kullanılabilir iki CLI profiline yönlendir. Birinde ayarları varsayılana bırak, diğerinde açık model seç. | İstenen ve gözlenen model ayrı sütunlarda, CLI argv ve task/oturum eşlemesi. Kimlik doğrulama engeli açıkça kaydedilir. |
| CXP-08 | Ağ geçidi üzerinden tek kontrollü çağrı ve doğrudan CLI çağrısı yap veya eşdeğer test fişi kullan. | Ağ geçidi satırı, görev kimliği, sağlayıcı oturum sayaçları ve kapsama girmeyen çağrılar. |

## Raporlama ve kabul

MCP→kuyruk→CLI akış diyagramı, profil sınırları, sağlayıcı/işletim sistemi destek tablosu, süreç kiraları, iptal ve sayaç kapsam tablosu üretilecek. Kullanılan CLI ve test mekanizması her satırda belli olacak. Bir görevin kapasiteyi ne zaman aldığı ve gerçekten ne zaman bıraktığı yürütme zaman çizelgesine bağlanacak. Sekiz senaryonun kanıtı, özellikle ürün kurulumu ile çalıştırma başarısını ayıracak.
