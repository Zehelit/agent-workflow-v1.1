# Herdr — Kaynak ve çalışma röntgeni

3 Aralık 2026 · [Deney planı](INCELEME-ARASTIRMA-RAPORLAMA-PLANI.md) · [İlk röntgen](RONTGEN-2026-12-02.md) · [Kanıt manifesti](kanit/manifest.json)

Herdr ajan CLI’ları için terminal çalışma alanı yöneticisi. Ayrı ajan süreçlerini pane’lerde çalıştırır, giriş iletir, terminal ve entegrasyon olaylarından durum çıkarır, layout’u kaydeder. Bir işi alt işlere bölme kararını kullanıcı veya Herdr komutlarını kullanan ajan verir. Ayrı pane, ayrı süreç ve altında çalıştırılan sağlayıcının native subagent’ı üç farklı ölçüdür. [Ajan otomasyonu](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/docs/next/website/src/content/docs/agent-automation.mdx)

## Sürüm ve ortam

Kaynak planı ve gözlenen varsayılan `master` ucu `e8d7d9705a7a2c89cef4dd42079379f05685af87`. Canlı terminal deneyinde kullanılan Windows x64 ZIP, kararlı `v0.9.5` etiketi `2ecf19a92fc3a7fff75b6ce3655ef04f4625ec01` ile yayımlanmış. Arşivin SHA-256’sı doğrulandı. Kararlı etiket ile `master` arasında `src/` altında 121 dosya farkı var. Paket deneyleri kararlı sürüme, kaynak anlatımı plan revizyonuna bağlı. İki named session, `XDG_CONFIG_HOME` ve `XDG_STATE_HOME` ile ayrılan tek kullanımlık Windows yapılandırmasında ve ConPTY backend’inde açıldı. Normal kullanıcı ajanı veya dış model sağlayıcı başlatılmadı. [Paket sürümü](https://github.com/herdrdev/herdr/releases/tag/v0.9.5) · [Kaynak farkı](https://github.com/herdrdev/herdr/compare/v0.9.5...e8d7d9705a7a2c89cef4dd42079379f05685af87) · [Windows derleme işi](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/.github/workflows/build-artifacts-manual.yml)

## Çağrı ve kimlik akışı

```mermaid
flowchart TD
    A[CLI veya bağlı TUI] --> B[Yerel named session veya seçili uzak makine]
    B --> C[Sunucu IPC ve oturum kapsamı]
    C --> D[Workspace ve tab, pane ve terminal kimliği]
    D --> E[ConPTY ya da PTY foreground süreç]
    E --> F[Terminal ekranı veya ajan state raporu]
    F --> G[Durum ve abonelik olayları]
    F --> H[wait filtresi ve settled yanıtı]
```

Simge olarak aynı `w1:p1` iki bağımsız named session’da farklı süreçleri işaretledi. Aynı oturumdaki ikinci workspace `w2:p1` aldı. İki işin ayrı Windows PID’si, kendi `cwd`’si ve **iki saniyeden fazla örtüşen** çalışma aralığı dosya işaretleriyle doğrulandı. `worktree create` gerçek Git checkout’u oluşturdu ve pane içindeki çalışan işlem yeni dizini bildirdi. Uzak profil seçicisi makine ve named session kapsamını ekler. Uzak SSH eşleşmesi bu makinede çalıştırılmadı. [Yerel kayıt](kanit/portable-observations.json) · [Uzak erişim](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/docs/next/website/src/content/docs/persistence-remote.mdx)

`pane run` girişin kuyruğa alındığını bildiriyor. `agent prompt --wait`, tanınan foreground ajanı doğruluyor, metin ve Enter yazıyor, çalışmayan durumdan geldiyse yeni `working` veya `blocked` etkinliği arıyor. Beş saniye içinde etkinlik görülmezse `agent_prompt_stalled`, daha kısa kullanıcı sınırında `timeout` dönebiliyor. Bekleme, belirli bir sağlayıcıya ait turn kimliğini izlemediği için `idle`, `done` veya `blocked` sağlayıcı cevabının kanıtı sayılmıyor. Özel entegrasyon raporu listede `FixtureReporter` olarak göründü, ancak `agent prompt` bunu tanınan foreground ajanı olarak kabul etmedi ve `agent_not_ready` verdi. Bilinen süreç adına sahip zararsız bir Node fikstürüyle normal çalışma, stalled ve timeout yolları ayrı gözlendi. [Prompt doğrulaması](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/app/api/agents.rs) · [Abonelik ve wait](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/api/wait.rs) · [Yerel kayıt](kanit/portable-observations.json)

## Durum kaynağı ve sağlayıcı sınırı

| Sağlayıcı ve kanal | Kaynaktaki işlev | Deney |
|---|---|---|
| Codex, Claude Code, Copilot, Hermes ve Cursor | Foreground algılama + ekrandaki manifest. Entegrasyonlar desteklenen oturum devam komutunu sağlar. | Codex manifesti üç sentetik görüntüde gerçek Windows binary ile çalıştırıldı. Sağlayıcı modeli yok. |
| OpenCode, Pi, Kimi, Kilo | Entegrasyon ayrıca lifecycle state rapor edebilir. Rapor yetkili olduğunda ekran sınıflandırmasının önüne geçebilir. | `source`. Bu sağlayıcıların kendi uygulaması ayrı çalıştırılmadı. |
| OMP ve MastraCode | State sözleşmesi entegrasyona bağlı. | `source`. |
| Amp, Kiro CLI, Maki, Gemini CLI, Cline | Dokümanda ekran temelli state yolu. Gemini CLI ve Cline için test kapsamı daha sınırlı. | `source`. |
| Kendi raporlayan ajan veya eklenti | `pane report-agent` state, sequence, oturum kimliği ve geçerli resume argv iletebilir. | `live` Herdr API ve `mock` kaynak. Eski raporları sıralama veya gerçek sağlayıcı devamı ayrıca test edilmedi. |

[Ajan destek matrisi](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/docs/next/website/src/content/docs/agents.mdx) · [Entegrasyon şeması](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/api/schema/agents.rs) · [Ekran kanıtı](kanit/screen-observations.json)

Boş shell pane’leri `unknown`. Bilinen Codex manifestiyle kuralsız metin `idle` fallback’ine düştü. Sentetik `Allow command?` metni `live_strong_blocker` ile `blocked`, `Running fixture (2s)` metni `screen_working_fallback` ile `working` oldu. Doğrudan lifecycle raporuyla `blocked` durumuna alınan pane’e yeni prompt gönderme denemesi `agent_blocked` döndü. Başarıyla `done` dönen arka plan fixture’ında ayrı alt PID hâlâ canlıydı. [Paket deneyleri](kanit/portable-observations.json)

## Kapanma ve kalıcılık

Kontrollü server stop, kaynak named session içindeki eski reporter PID’sini kapattı. Tekrar başlatınca aynı pane, tab, workspace kimlikleri ve cwd’ler geri geldi. `terminal_id` değerleri değişti. İkinci named session çalışır kaldı. Ayrı bir deneyde terminal istemcisini kapatıp tekrar bağlanınca pane’in terminal kimliği ve iş PID’si korundu. Windows PTY üzerinden simüle edilen kısayol istemciyi kapatmayınca yalnız fikstür istemcisini sonlandırarak transport kopuşu üretildi. Paket deneyinde sağlayıcı resume’u kapalıydı. Ekran geçmişi ayrı opt-in. Native ajan oturumu için sağlayıcının resume entegrasyonu veya raporlanmış uygun resume komutu gerekiyor. [Oturum ve yeniden açma](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/docs/next/website/src/content/docs/session-state.mdx) · [Oturum devam kodu](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/agent_resume.rs) · [Yerel restart kaydı](kanit/portable-observations.json) · [Yeniden bağlanma kaydı](kanit/detach-observations.json)

## Deney matrisi

| Deney | Sonuç ve sınır |
|---|---|
| HDR-01 | `live` iki named session, aynı etiket ve aynı kısa pane kimliği. Çalışma dizinleri ve çıktı dosyalarıyla yönlendirme bağımsız doğrulandı. |
| HDR-02 | `live` iki ayrı Windows PID, örtüşen gerçek çalışma süresi. `mock` iş yükü ve sıfır native model isteği. |
| HDR-03 | `live` `done`, `agent_prompt_stalled` ve `timeout`. Custom raporlayıcı `agent_not_ready` negatif kontrolü. `mock` model terminali. |
| HDR-04 | `live` CLI manifest üç sentetik ekranı sınıflandırdı, shell `unknown`, bilinen manifest fallback `idle`, approval ekranı `blocked`. |
| HDR-05 | `live` `done` yanıtı sonrası arka plan PID’si canlı. Gerçek sağlayıcı alt ajanın davranışı açık. |
| HDR-06 | `live` istemci transport kopuşu ve yeniden bağlanmada aynı pane, terminal ve PID. Server stop/restart’ta eski PID sonlandı, pane düzeni geri döndü. Native sağlayıcı restore açık. |
| HDR-07 | `live` aynı dosya sistemi içinde bağımsız Git worktree ve branch. Worktree pane süreci kendi cwd’sini yazdı. |
| HDR-08 | `source` state, terminal ve olay kimliğini verir. Sağlayıcı model/token eşleşmesi `blocked`, sentetik süreçte sağlayıcı isteği yok. |

## Kapanış

Herdr aynı anda çalışan gerçek terminal süreçlerine erişim ve durum takibi sağladı. Token maliyeti için terminal olayının yanında sağlayıcı oturum kimliği ve kullanım kaydı gerekiyor. Windows kararlı paket gerçek süreç, prompt, Git ve layout deneylerine izin verdi. Kaynak derleme Zig `0.16.0`, Rust `1.96.1` ve yerel MSVC ile ilk seferde simdutf/STL derleme hatasına takıldı. CI’nin desteklediği `LIBGHOSTTY_VT_SIMD=false` seçeneğiyle derleme tamamlandı. **51 hedefli Rust testi geçti.** Bu derlenmiş kaynakla ayrı çalıştırmada ilk iki prompt `agent_not_ready` verdi. Arka plan PID’si ve blocked reddi yine gözlendi. Bir kaynak ve bir paket koşumu arasındaki ilk hazırlık farkının sebebi bu deneyde izole edilmedi. Sıradaki aday T3 Code. [Rust testleri](kanit/targeted-tests.log) · [Kaynak binary kaydı](kanit/source-observations.json)

## AGWF için ikinci denetim

- **HDR-03 · Yerleşim kimliği ve etkinlik birebir aynı şey değil.** Bekleme başlangıçtaki `terminal_id` ve eldeki ajan kimliğini kontrol eder. Çalışmayan bir ajana prompt gönderildiğinde etkinlik kapısı ayrıca başlangıçtaki `state_change_seq` değerinden daha yeni olay arar. Zaten `working` durumundaki hedef için biten etkinlik gönderilen prompt’a ait olmayabilir. Bir pane’in yeniden bağlanma ve restart kimlik farkı da bunu pratikte gösteriyor. AGWF açısından kısa yaşam döngüsü işareti, beklenen native turn ve çıktı kabul makbuzuyla ilişkilendirilirse kullanılabilir. [Wait kimlik ve sequence koşulu](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/api/wait.rs#L537) · [Restart kaydı](kanit/portable-observations.json)
- **HDR-06 · Atlanan kopma sözleşmesi.** Olay hub’ı 512 olay tutuyor. Abone tutulmuş geçmişin gerisinde kaldığında `events_lost` dönüyor ve `session.snapshot` ile yeniden eşleme gerekiyor. Abonelikler arası ve snapshot’a göre koşulsuz bir global sıra varsayılamıyor. Önceki 51’lik suite içinde geçmiş kaybının ilk durumdan veya kısmi akıştan önce raporlanması ve yavaş abonenin diğer istemcileri kesmemesi zaten test edilmişti. AGWF’de bağlantı kopuşundan sonra olayları körlemesine tekrar uygulamak yerine yeni native envanteri okumak için aynı gerekçe geçerli. [Halka tamponu](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/api/event_hub.rs#L19) · [Geçmiş kaybı dönüşü](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/api/subscriptions.rs#L326) · [Abonelik testleri](kanit/targeted-tests.log)

## İki turlu şüpheci denetim

### Tur 1 — Kaynak ve çağrı zinciri

Yerleşimin geri yüklenmesi ve native oturum için resume komutu üretilmesi ayrı. Codex launch argv'sinden kalıcı kayıt, tam iki argüman `resume <session_id>` olduğunda ve tanınan ajan Codex olduğunda çıkarılıyor. Başka argüman biçiminden veya son oturumu seçen flag'den aynı kimlik kanıtı edinilmiyor. Ayrı resmi durum bildirimi desteklenen kimliği sağlayabiliyor. Resume planner resmi kaynak ve ajan eşleşmesini kontrol edip Codex için `codex resume <id>` argv'si oluşturuyor. Komut planı, seçilen provider'ın aynı konuşmayı gerçekten geri yüklediğinin veya aynı turun devam ettiğinin kanıtı değil. [Durum ve launch kimliği](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/agent_resume.rs#L116-L150) · [Resume planı](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/agent_resume.rs#L199-L214)

### Tur 2 — Yeniden koşum ve restart kıyası

Derlenmiş Herdr test binary'sinde `agent_resume::tests --test-threads=1` filtresi 11 testi geçirdi. Noncanonical Codex launch'ında açık oturum kimliğinin saklanmaması, desteklenen source, argv ve başarısız restore sonrasında devam zamanlaması kapsandı. Portable gözlemde TCP istemcisi yeniden bağlandığında aynı pane ve PID korunabildi. Server restart'ında eski PID sonlandı ve düzen döndü. Bu iki olay dizisinde gerçek sağlayıcı conversation veya token kullanımı yok. Restart sonrasında aynı işe devam iddiası, kaydedilmiş native session ile yeni native turn ve doğrulanmış çıktı üzerinden ayrıca kurulmalı. [Kaynak testleri](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/src/agent_resume.rs#L420-L446) · [Restart gözlemi](kanit/portable-observations.json) · [İstemci kopma deneyi](kanit/detach-observations.json)


## 5 Aralık 2026 yeniden doğrulama

Önceki ham terminal giriş hatası, taslak yerleştikten sonra Enter gönderilen tekrarda oluşmadı. Kaynaktan derlenen ikili de gerçek Codex oturumunda hazır bulundu ve aynı konuşmayı restart sonrası sürdürebildi. [İki giriş yolu için canlı tekrar](CANLI-INCELEME-2026-12-03.md#5-aralık-2026-terminal-gönderimi-tekrarı)

İzole Windows testinde Herdr’ın resmi Codex hook’u, sentetik `SessionStart` girdisindeki doğru oturum kimliğini canlı pane API’sine aktardı. Eşleşmeyen kimlik etkisiz kaldı. Sonraki deney gerçek Codex CLI’nin `SessionStart` olayından aynı bilgiyi otomatik kaydetti ve yeniden başlatma sonrası aynı konuşmaya iki tur yazdı. `--no-daemon` ekleyen test başlatıcısı ve yerel programlı sağlayıcı kullanıldı. [Hook, kimlik ve yeniden başlatma](CANLI-INCELEME-2026-12-03.md#windows-codex-hook-ve-oturum-kimliği)
