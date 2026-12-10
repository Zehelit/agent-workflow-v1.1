# OpenAI Codex — Native ajan incelemesi ve deney sonuçları

3 Aralık 2026 · Windows. İncelenen plan revizyonu `258e04a50ad3a60f37d3c300fc12dc1a87256842`, gözlenen ana dal `40f961b069b0a64df138a55ab393fc4803b76778`, kararlı `rust-v0.173.0` kaynak revizyonu `fcff6f6317b59220fa4a928b10c8f75cc706960d`. Plan revizyonu ile yeni ana dal arasında incelenen kontrol dosyalarının yedisinde 367 ekleme ve 65 silme vardı. Model kataloğu plan revizyonundan sabitlendi. Yerel testlerde kurulu masaüstü paketinin App Server’ı, doğrulanmış kararlı App Server paketi ve PATH üzerindeki CLI sürümü ayrı kaydedildi. [Sürüm manifesti](kanit/manifest.json) · [Kararlı kaynak](https://github.com/openai/codex/tree/fcff6f6317b59220fa4a928b10c8f75cc706960d)

## İşleyiş ve kanıt sınırı

App Server ana iş için bir thread, her yürütme için turn kimliği verir. Modelin ürettiği `spawn_agent` çağrısı native alt thread’i açar. Alt thread’ler model ve effort alır. Açık kaynakta alt ajan yapılandırması, geçmiş aktarımı, posta kutusu ve çalıştırma kapasitesi ayrı bileşenlerdir. Bu deneylerde uygulama ve alt oturumlar gerçek, model cevapları sabit yerel SSE fikstürüdür. Böylece süreç, kimlik, toparlanma ve kayıt akışı ölçülebilir. Model kalitesi, gerçek token tüketimi ve hesap kotası bu ölçümün dışındadır. [Atama kaynak kodu](https://github.com/openai/codex/blob/fcff6f6317b59220fa4a928b10c8f75cc706960d/codex-rs/core/src/tools/handlers/multi_agents_v2/spawn.rs) · [Posta kutusu](https://github.com/openai/codex/blob/fcff6f6317b59220fa4a928b10c8f75cc706960d/codex-rs/core/src/agent/control/mailbox.rs)

```mermaid
flowchart LR
  U["thread/start ve turn/start"] --> P["Ana model isteği"]
  P --> S["Native spawn ve kapasite"]
  S --> A["Child thread ve çalışma turu"]
  A --> M["Message veya terminal çıktı"]
  M --> P
  A --> J["Response ID ve kullanım kaydı"]
  P --> J
```

## Çalıştırılan deneyler

| Deney | Kanıt düzeyi | Sonuç |
|---|---|---|
| CDX-01 | `live` istemci + `mock` model | PATH CLI 0.163.0, Desktop CLI 0.173.0-alpha.4.1 ve kararlı App Server 0.173.0 içinde `collaboration` araçları model isteğinin `additional_tools` alanında gözlendi. Desktop’ta legacy denemesi de v2 araçlarını gösterdi. O ayarla v1’in çalıştığı söylenemez. |
| CDX-02 | `live` thread + `mock` model | Önceki turdaki tekil işaret temiz `validation` girdisinde yoktu. Tüm geçmişi alan `pricing` model girdisinde vardı. İki ayrı alt oturum kimliği kaydedildi. |
| CDX-03 | `live` native sınır + `mock` model | `max_threads = 1` iken ikinci çocuk `agent thread limit reached` ile reddedildi. İlk çocuk tamamlandıktan sonra `pricing` açıldı. Ayrı v2 denemesinde `max_depth = 1` varken `/root/validation/nested` için makbuz ve yerel modele gelen istek gözlendi. Bu gözlem v2 yüzeyinde. Legacy handler’daki derinlik denetiminin fiilen çalıştığı bu deneyle doğrulanmadı. |
| CDX-04 | `live` thread + `mock` model | Masaüstü paketi iki alt oturumu açtı ve ikisi tamamlandı. Native çalışma aralıkları **0,415 saniye** örtüştü. Başlangıç kaydı `gpt-6.2-sol / medium`, iki kaynak kodu bağımsız işlev testiyle doğrulandı. |
| CDX-05 | `live` native mesaj + `mock` model | `validation` ara mesaj çağırdı ve iki model cevabı üretti. `pricing` doğrudan teslim ederek bir cevap üretti. Gönderici ve alıcı yapısal kayıtta görüldü. Ana tur beklerken ve örnek bir model isteği sürerken iki kol da tamamlandı. Ana turun girdisine giren mesaj gövdesi açılmadı. |
| CDX-06 | `live` kesme ve follow-up + `mock` model | `pricing` çalışırken kesildi ve `turn_aborted` kaydedildi. `validation` tamamlandı. Follow-up sonrasında aynı `validation` thread kimliğinde yeni turn kimliği açıldı ve ikinci teslim geldi. Fiziksel süreç başına PID ölçülmedi. |
| CDX-07 | `live` sayaç kaydı + `mock` değer | Aynı iki kaynak modülü tek ajan ve iki alt ajan kollarında dış işlev testini geçti. Native kayıt kimlikleri tekilleştirildi. Ana thread arşivlendikten sonra okunan sayaç listesi ilk liste ile eşleşti. |
| CDX-08 | `live` App Server ve Git | Ayrı Git worktree’sinde açılan bağımsız thread farklı kimlik ve cwd taşıdı. Ana thread’in çocuk başlangıç listesinde yer almadı. Desktop UI’nın worktree düğmesi bu kolda kullanılmadı. |

Kaydedilen `wait_agent` isteklerinden 850 ms, bu sürüm ve fixture ayarında en az 10.000 ms’ye yükseltildi. Slot açılması ile bu bekleme politikasının etkisi ayrı yorumlanmalı. Ara mesaj kollarında iki child aynı oturumları korurken ana ajanın sonraki model girdisine hangi `agent_message` kimliklerinin girdiği gözleniyor. Ara mesajın doğal olarak neden seçileceğini sabit SSE fikstürü açıklayamaz. [Native olaylar, araç şemaları ve sayaçlar](kanit/native-observations.json)

## Sayaç mutabakatı

| Koşum | Tekil model yanıtı | Girdi | Cache | Çıktı | Ham toplam |
|---|---:|---:|---:|---:|---:|
| Desktop, tek ajan | 1 | 11 | 3 | 7 | 18 |
| Desktop, iki alt ajan | 6 | 66 | 18 | 42 | 108 |
| Kararlı App Server, iki alt ajan | 6 | 66 | 18 | 42 | 108 |

Yerel sağlayıcı her yanıtta bilerek aynı sayaçları verdi. Tablo bunun yanıtlara ve oturumlara doğru yazıldığını sınar. Modelin harcadığı token ve fiyat katsayısı çıkarılamaz. [Kullanım protokolü](https://github.com/openai/codex/blob/fcff6f6317b59220fa4a928b10c8f75cc706960d/codex-rs/app-server-protocol/src/protocol/v2/thread_usage.rs) · [Replay uygulaması](https://github.com/openai/codex/blob/fcff6f6317b59220fa4a928b10c8f75cc706960d/codex-rs/app-server/src/request_processors/token_usage_replay.rs)

**Kapanış.** Sekiz senaryo ve 14 bağımsız App Server gözlem kaydı denetlendi. Ürünün native yolları döngü içi gerçek model kullanılmadan yürütüldü. Açık kaynak derleme testleri, gerçek model kolu ve masaüstü UI üzerinden aynı işin canlı ölçümü mevcut kanıtla açık kalıyor. [Yeniden çalıştırılabilir loopback fikstürü](kanit/native_fixture.py)

## AGWF için ikinci denetim

- **CDX-05 · Bir alt ajan turu birden fazla yanıt içerebilir.** İki ara mesaj kolunda da `validation` için iki farklı `response_id` aynı `turn_id` altında kaldı. İlk yanıtın çıktısı `send_message` araç çağrısı, ikincisi nihai teslim. `pricing` bir turn ve bir response kullandı. Parent her iki ara mesaj kolunda ve mesaj içermeyen takım kontrolünde dört model yanıtı üretti. Bu veri, ara mesajın çocukta ek model dönüşü yaratabildiğini gösteriyor. Bu örneklerde parent için fazladan çağrı sayısı gözlenmedi, doğal model kararının nedeni de ölçülmedi. J07 teşhisinde bir child’ın iki response’u varsa önce turn kimliği ve ilk yanıtın araç çağrısı kontrol edilmeli. [İstek ve tur mutabakatı](kanit/request-vs-turn-audit.json)
- **CDX-05 ve CDX-06 · Bekleme ve yeni tur ayrımı.** `wait_agent` posta kutusu etkinliği, kullanıcı girdisi veya timeout ile sonlanabilir. Beyan edilen bir `done` ya da belirli bir çocuğun durumu için mutabakat gerekir. Ara mesaj döngü içi aynı child turn’de kalabildi, `followup_task` ise aynı thread’de yeni turn açtı. Bunları aynı tür yeniden çalıştırma olarak saymak aşama maliyetini yanlış yere yükler. [Wait handler](https://github.com/openai/codex/blob/fcff6f6317b59220fa4a928b10c8f75cc706960d/codex-rs/core/src/tools/handlers/multi_agents_v2/wait.rs) · [Native kayıt](kanit/native-observations.json)
- **CDX-07 · Ham ve önbellek dışı hesap.** Örnek tekli koşuda `11 − 3 + 7 = 15`, iki alt ajanlı koşuda `66 − 18 + 42 = 90` önbellek dışı girdi + çıktı var. Bunlar yapay sayaçlı tekil response toplamları. Reasoning, output içindeki alt alan. Aynı toplamın arşivden yeniden okunması yeni harcama değildir. AGWF defterinde `root_turn_id`, child `thread_id`, `turn_id`, `response_id`, aşama ve araç dönüşü ayrı tutulmalı. [Sayaç fişleri](kanit/request-vs-turn-audit.json)

## İki turlu şüpheci denetim

### Tur 1 — Kaynak ve çağrı zinciri

MultiAgentV2 `spawn_agent` ayrıştırıcısında boş veya atlanmış `fork_turns`, `all` varsayılanına gidiyor. `none` temiz dal seçiyor. Pozitif sayısal string eski girdilerle uyumluluk için kabul ediliyor fakat `FullHistory` dalına giriyor. Örneğin `"1"` son bir tura sınır koymuyor. Eski `fork_context` alanı v2'de reddediliyor. Fazla context'i ölçerken brief metninden önce wire'da fiili fork seçeneği kontrol edilmeli. [Ayrıştırıcı](https://github.com/openai/codex/blob/fcff6f6317b59220fa4a928b10c8f75cc706960d/codex-rs/core/src/tools/handlers/multi_agents_v2/spawn.rs#L201-L238)

### Tur 2 — Olumsuz kontrol

Mevcut loopback fikstürünü geçici kopyada iki hazırlık turuyla çalıştırdım. Birinci tur benzersiz marker taşıdı, ikinci tur farklı metin taşıdı. Üçüncü turda kararlı App Server 0.173.0, `validation` için `fork_turns:"none"`, `pricing` için `fork_turns:"1"` aldı. Durum completed. Birinci hazırlık turunun markeri pricing'in ilk sağlayıcı girdisinde vardı, validation'da yoktu. Yapay model ve yerel protokolle sınanan davranış, sayı yazarak bağlamı kısaltma varsayımını çürüttü. Pozitif sayaçla gerçek kısmi geçmiş desteği kanıtlanmadı. [Yeniden kullanılan deney giriş noktası](kanit/native_fixture.py) · [Önceki all ve none koşulları](kanit/native-observations.json)


## 5 Aralık 2026 yeniden doğrulama

Gerçek sağlayıcıyla ekip ve iptal deneyi tekrarlandı. Ekip kabulü ve iki child kimliği yeniden doğrulandı. Kesilen pricing yanıtı için kullanım makbuzu yoktu ve ara mesajın gövdesi kayıtta opak kaldı. [Canlı tekrar](CANLI-INCELEME-2026-12-03.md#5-aralık-2026-iptal-ve-ara-mesaj-tekrarı)

App Server 0.174.0 ile ek canlı deney, kullanım olayı öncesi ve sonrası iptali ayrı sınadı. İlkinde kullanım kaydı yoktu. İkincisinde ilk tamamlanmış `gpt-6.2-sol / xhigh` yanıtının kullanım kaydı iptal sonrasında hem native hem App Server yüzeyinde kaldı. [Erken ve geç iptal](CANLI-INCELEME-2026-12-03.md#xhigh-ile-erken-ve-geç-iptal)
