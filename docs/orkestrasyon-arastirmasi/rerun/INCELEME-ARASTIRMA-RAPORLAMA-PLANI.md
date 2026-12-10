# Rerun — İnceleme, araştırma ve raporlama planı

2 Aralık 2026 · [İlk kaynak röntgeni](RONTGEN-2026-12-02.md) · [Ortak kanıt ve raporlama protokolü](../INCELEME-PROTOKOLU.md) · [Başlangıç commit’i](https://github.com/rerun-build/rerun/tree/8a0b679396ef200f01410ed60c247236ec28545c)

## Araştırma soruları

- Bir coworker kendi işini ne zaman geçici bir çocuğa, ne zaman başka bir kayıtlı coworker’a veriyor? İki yol için model, effort, araç, bellek, erişim ve çalışma dizini kalıtımı çıkarılacak.
- Bir toplu çağrıda en fazla kaç işlem gerçekten çalışıyor? Geçici çocuklar aynı dosyaları görüyor mu ve ortak dosya düzenlemesi kim tarafından önleniyor?
- Çocuk bittikten sonra geçici kimlik, oturum, çalışma alanı ve yazdığı dosyaların hangisi kalıyor?
- Bir kısmi teslim, ebeveyn durdurması veya yanıt hatasında nasıl yaşatılıyor? Ebeveynin iptali başka bir kalıcı ajanın zaten başlayan işini etkiliyor mu?
- Schedule/webhook bağımsız iş açarken insan onayı ve çalışma sonrası devam nasıl tutuluyor? Kullanım satırlarının hangi run’a ait olduğu nasıl doğrulanıyor?

## Kaynak inceleme rotası

1. `delegate_tasks` şemasını, havuz, oturum üretimi, çalışma alanını ödünç alma ve geri verme ve sonuç toplama koduna kadar izle. Kalıtım ve sınır iddialarını gerçek testlere dayandır. [apps/engine/src/tools/builtin/delegate.ts](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/delegate.ts) · [apps/engine/src/tools/builtin/delegate.test.ts](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/delegate.test.ts)
2. `call_agent` ile kayıtlı coworker’a geçişi ve bekleme bayrağını incele. Kimlik, ara sonuç aktarımı ve çağrı zinciri politikası için testleri sınıflandır. [apps/engine/src/tools/builtin/call-agent.ts](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/call-agent.ts) · [apps/engine/src/tools/builtin/call-agent.chain.test.ts](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/call-agent.chain.test.ts)
3. Durdurma ve kısmi sonuçların hangi sırayla kaydedildiğini çalışma döngüsü testleriyle çıkar. [apps/engine/src/tools/builtin/sub-run-watch.ts](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/tools/builtin/sub-run-watch.ts) · [apps/engine/src/runtime/loop.settle.test.ts](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/runtime/loop.settle.test.ts) · [apps/engine/src/runtime/partial-results.ts](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/runtime/partial-results.ts)
4. Zamanlayıcı, insan onayı ve kullanım kayıtları için run/thread bağlantılarını çiz. Olası ürün planı farkı gözlenirse ayrı satır aç. [apps/engine/src/runtime/scheduler.ts](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/runtime/scheduler.ts) · [apps/docs/agents/automations.mdx](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/docs/agents/automations.mdx) · [apps/docs/agents/human-in-the-loop.mdx](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/docs/agents/human-in-the-loop.mdx) · [apps/engine/src/db/repos/usage-runs.ts](https://github.com/rerun-build/rerun/blob/8a0b679396ef200f01410ed60c247236ec28545c/apps/engine/src/db/repos/usage-runs.ts)

## Deney sırası

Yerel, geçici workspace ve sahte sağlayıcı kullan. Bir ana coworker, iki kalıcı coworker ve yeterli sayıda geçici alt görev oluştur. Çocukların dosya yollarını ve işlem sürelerini ayırt etmek için ayrı işaretler kullan. Webhook yalnız loopback’e gider. Onay senaryosu sahte onay ve etkisiz işlemle sınırlıdır.

| Kimlik | İşlem ve kontrol kolu | Toplanacak kanıt ve kabul ölçütü |
|---|---|---|
| RRN-01 | Tek geçici alt görev ve beş görevli grup oluştur. | Başlama/bitiş, havuzun gözlenen tavanı, görev sırası ve sonuçların hangi sırada döndüğü. |
| RRN-02 | Kalıcı coworker’ı beklemeden ve bekleyerek çağır. | Parent ve child session kimlikleri, ayarlar, ebeveynin ne zaman ilerlediği ve teslim türü. |
| RRN-03 | Geçici child’a ebeveyn çalışma alanındaki sentetik dosyayı okutup kendi çıktısını yazdır. | Gerçek cwd, beklenen dosya, geçici child temizlendikten sonra artefaktın durumu. |
| RRN-04 | Başlatma hatası, kalıtım ve tekrar delegasyon durumlarını sahte sağlayıcıyla kur. | Ajan model/effortu, izin verilen araçlar, yeniden devir denemesinin sonucu ve workspace’in sahibine dönmesi. |
| RRN-05 | Üç görevden biri bitince ebeveyni durdur. Diğer iki görevi farklı aşamada tut. | Durdurma sebebi, kısmi sonuçların korunması, kalan işlemler ve yanlış başarı kaydı olmaması. |
| RRN-06 | Tek seferlik ve yinelenen rutin ile yerel webhook başlat. Bir kolda aynı coworker’ın aktif işi olsun. | Ayrı run/thread, next fire, aktif iş çakışması politikası ve yinelenen olay kimliği. |
| RRN-07 | Rutin çalışırken yerel onay iste ve ardından ayrı bir istemciden cevapla. | Bekleme ve devam durumları, run/thread bağlantısı, onay verilene kadar oluşmayan fikstür etkisi. |
| RRN-08 | Aynı işte geçici çocuk, kalıcı ajan ve rutin kollarının kullanım kayıtlarını eşleştir. | Run/child kimliği, ölçülen token veya sağlayıcı toplamı ve kapsam dışı olaylar. |

## Raporlama ve kabul

Üç çalıştırma biçiminin rol/bağlam ve çalışma alanı matrisi, işçi havuzu diyagramı, durdurma ve kısmi çıktı sırası, rutin/insan onayı durumları ve kullanım kaydı örneği teslim edilecek. Her olay geçici çocuk, kalıcı coworker veya rutin run’ı olarak tanımlanmalı. Model tarafı canlı doğrulanmadıysa sonuç yalnızca test fikstürüne bağlanacak.
