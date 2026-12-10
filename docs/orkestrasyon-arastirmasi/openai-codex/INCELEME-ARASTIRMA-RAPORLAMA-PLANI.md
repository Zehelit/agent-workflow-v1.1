# OpenAI Codex — İnceleme, araştırma ve raporlama planı

2 Aralık 2026 · [İlk kaynak röntgeni](RONTGEN-2026-12-02.md) · [Ortak kanıt ve raporlama protokolü](../INCELEME-PROTOKOLU.md) · [Başlangıç commit’i](https://github.com/openai/codex/tree/258e04a50ad3a60f37d3c300fc12dc1a87256842)

## Araştırma soruları

- CLI/App Server’da açılan ana tur modelden hangi alt ajan araçlarını görüyor? Araç sürümü, özellik bayrağı, rol, model ve çalışma platformu buna nasıl etki ediyor?
- Açılan oturum hangi bağlamı kopyalıyor? Temiz, kısmi veya mevcut geçmiş seçeneklerinin gerçek kapsamı ne? İstenen rol/model ile görülen çalışma ayarı hangi olayda bağlanabiliyor?
- Bir çocuk açılabilecek zaman, derinlik, etkin slot ve daha önce açılmış oturum sayısı hangi katmanlarda belirleniyor? Yeni child ile aynı child’a follow-up ayrı sayılacak.
- Ajan mesajı hangi durumda alıcının bekleyen turuna girer veya ayrı yanıt doğurur? Bekleme dönüşü, child finali, kesme ve oturumu yeniden açma durumları birbirinden nasıl ayrılır?
- CLI ve açık kaynak App Server kanıtı masaüstü paketinin kurulu sürümüyle nerede eşleşir? Token kayıtları hangi bağlamda turn/thread/account toplamı gösterir?

## Kaynak inceleme rotası

1. Legacy ve v2 araç kayıtlarını, tool spec ve istemciye açık API yüzeylerini ayrı fişle. Araç isimleri, tool çağrısı argümanları ve hangi yüzeyde hangi bayrak/modelin gereken koşulları sağladığı tek matriste bulunacak. [codex-rs/core/src/tools/handlers/multi_agents.rs](https://github.com/openai/codex/blob/258e04a50ad3a60f37d3c300fc12dc1a87256842/codex-rs/core/src/tools/handlers/multi_agents.rs) · [codex-rs/core/src/tools/handlers/multi_agents_v2.rs](https://github.com/openai/codex/blob/258e04a50ad3a60f37d3c300fc12dc1a87256842/codex-rs/core/src/tools/handlers/multi_agents_v2.rs) · [codex-rs/core/src/tools/handlers/multi_agents_spec.rs](https://github.com/openai/codex/blob/258e04a50ad3a60f37d3c300fc12dc1a87256842/codex-rs/core/src/tools/handlers/multi_agents_spec.rs)
2. Child yapılandırması, fork, spawn ve derinlik kontrolleri çağrı sırasına yerleştirilecek. Tool sonucu ile native thread kimliği arasında sağlayıcı/istemci ayarı ile thread lineage’ı birleştiren kayıt bulunacak. [codex-rs/core/src/tools/handlers/multi_agents_v2/spawn.rs](https://github.com/openai/codex/blob/258e04a50ad3a60f37d3c300fc12dc1a87256842/codex-rs/core/src/tools/handlers/multi_agents_v2/spawn.rs) · [codex-rs/core/src/agent/control/spawn.rs](https://github.com/openai/codex/blob/258e04a50ad3a60f37d3c300fc12dc1a87256842/codex-rs/core/src/agent/control/spawn.rs) · [codex-rs/core/src/config/mod.rs](https://github.com/openai/codex/blob/258e04a50ad3a60f37d3c300fc12dc1a87256842/codex-rs/core/src/config/mod.rs)
3. Mailbox, send, wait, completion, follow-up ve interrupt yollarını aynı diyagramda çiz. Negatif ve yarış sınırlarını testlerden çıkar. [codex-rs/core/src/agent/control/mailbox.rs](https://github.com/openai/codex/blob/258e04a50ad3a60f37d3c300fc12dc1a87256842/codex-rs/core/src/agent/control/mailbox.rs) · [codex-rs/core/src/tools/handlers/multi_agents_v2/send_message.rs](https://github.com/openai/codex/blob/258e04a50ad3a60f37d3c300fc12dc1a87256842/codex-rs/core/src/tools/handlers/multi_agents_v2/send_message.rs) · [codex-rs/core/tests/suite/agent_message_wake.rs](https://github.com/openai/codex/blob/258e04a50ad3a60f37d3c300fc12dc1a87256842/codex-rs/core/tests/suite/agent_message_wake.rs)
4. App Server kullanım protokolü, replay katmanı ve hesap testi üzerinden her sayaç kapsamını kaydet. Geçerli kayıtları ana turun çocuklarıyla ayrı eşleştir. [codex-rs/app-server-protocol/src/protocol/v2/thread_usage.rs](https://github.com/openai/codex/blob/258e04a50ad3a60f37d3c300fc12dc1a87256842/codex-rs/app-server-protocol/src/protocol/v2/thread_usage.rs) · [codex-rs/app-server/src/request_processors/token_usage_replay.rs](https://github.com/openai/codex/blob/258e04a50ad3a60f37d3c300fc12dc1a87256842/codex-rs/app-server/src/request_processors/token_usage_replay.rs) · [codex-rs/app-server/tests/suite/v2/account_thread_usage.rs](https://github.com/openai/codex/blob/258e04a50ad3a60f37d3c300fc12dc1a87256842/codex-rs/app-server/tests/suite/v2/account_thread_usage.rs)

## Deney sırası

Yalıtılmış geçici repo ve kontrollü App Server oturumu kullan. İki küçük farklı Python modülü aynı doğrulayıcıyla denenecek. Bir iş mesaj üretsin, bir iş doğrudan son yanıt versin. Hermetik App Server testlerinden başlanacak. Canlı geçişte sürüm, model, effort, özellik bayrağı ve gerçek tool şeması ölçüm başına kaydedilecek.

| Kimlik | İşlem ve kontrol kolu | Toplanacak kanıt ve kabul ölçütü |
|---|---|---|
| CDX-01 | Mevcut CLI build’i ve kullanılan App Server için araç listesi/şeması çıkar. Yerel kaynak ve kurulu istemci sürümlerini ayır. | Nesne alanları, özellik bayrağı, izinli root/child araç adı ve sürüm haritası. |
| CDX-02 | Geçmişe zararsız ayırt edici işaret koy. Aynı child görevini temiz ve devralınan bağlamla başlat. | Native lineage, child girişinin görünür kısımları ve işaretin bulunup bulunmadığı. Önceki talimat içeriği arşive taşınmadan doğrulanmalı. |
| CDX-03 | Düşük kapasite ve derinlikte fazla çocuk iste. Sonra slotu tamamlanma/iptalle boşalt. | Gerçek açılan çocuklar, verilen hata ve slotun geri açıldığı olay. Ardışık ve eşzamanlı sınır ayrımı. |
| CDX-04 | Bağımsız iki çocuğu tek ana turda aç ve zaman çizelgesini çıkar. Rol/model/effortu ikisi için native metadata ile kontrol et. | Çakışan child çalışma aralığı ve terminal durum, çıktıdaki iki farklı işaret ve geçerli ayar kaynağı. |
| CDX-05 | Bir child ara mesaj, diğeri tek final versin. Ana ajanın aktif ve bekleyen olduğu kolları ölç. | Gönderim makbuzu, alıcı olayı, yeni yanıt/turn ID ve görülebilen içerik sınırı. Opak gövde için içerik iddiası yazma. |
| CDX-06 | Uzun süren child’ı kes, diğer child’ı bırak. Bir bitmiş child’a follow-up gönder. | PID/oturum, terminal sebep ve ana tur eşlemesi. Follow-up aynı kimliği mi kullanıyor, kayıtla belirle. |
| CDX-07 | Bir ve iki ajan kolunda aynı küçük teslimi üret. Sonra kayıt replay veya arşiv durumunda sayaç mutabakatı yap. | Yanıt kimliği, input/cache/output, ana/çocuk toplamı, tekrar edilen kayıt ve ölçülemeyen alan. |
| CDX-08 | Aynı işi ayrı top-level çalışma alanında açan istemci yolu erişilebilir ise kısa karşı örnek oluştur. | Child ilişkisi ile bağımsız sohbet/worktree bağlantısı ayrı kanıtlanmalı. |

## Raporlama ve kabul

Araç/sürüm matrisi, child açma ve mesaj akış diyagramı, temiz ve fork edilen bağlam karşılaştırması, erişim/derinlik sınırları, yerel ve ürün sürümleri ayrımı, native sayaç mutabakatı ve seçilmiş log olayları teslim edilecek. Gerçek paralellik ancak zaman aralıkları örtüşürse kabul edilecek. Kullanım tahmini ile gerçek sağlayıcı kaydı ayrı yazılacak. Sekiz deneyin her biri için gözlem düzeyi ve kanıt durumu bulunacak.
