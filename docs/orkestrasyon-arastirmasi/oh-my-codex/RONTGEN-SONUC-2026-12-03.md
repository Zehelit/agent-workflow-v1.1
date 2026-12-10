# Oh My Codex — Orkestrasyon incelemesi ve deney sonuçları

3 Aralık 2026 · Windows, npm 12.2.0, Node 24.21.0, Codex CLI 0.163.0. Varsayılan dal ve kararlı `v0.22.35` etiketi başlangıç commit’iyle aynıydı. Çalıştırılan kaynak `8fb138daeae8d3dc4d3314988eadd18cf3f8372b`. Kaynak kodu geçici depo kopyasında derlendi. CLI ve sağlayıcı ortamı kullanıcının kişisel oturumundan ayrı tutuldu. [Senaryo planı](INCELEME-ARASTIRMA-RAPORLAMA-PLANI.md) · [Sürüm ve koşum manifesti](kanit/manifest.json) · [Sabit kaynak ağacı](https://github.com/Yeachan-Heo/oh-my-codex/tree/8fb138daeae8d3dc4d3314988eadd18cf3f8372b)

## Ürünün rolü ve çağrı zinciri

`omx team` Codex CLI düzeyinde ayrı işçiler, çalışma alanı ve görev durumu yöneten bir ekip çalıştırıcısıdır. CLI komutu önce girdiyi ve gerekiyorsa onaylı plan teslimini çözümler. Görev grafiği hazırsa kullanılabilir iş şeritlerini ve rol dağıtımını hesaplar. Runtime ekibi ve Git worktree’lerini hazırlayıp başlangıç bildirimini iletir. Claim, lease, görev bitişi ve kapanış kararları state katmanında ilerler. `omx session usage` bu zincirin dışında, Codex rollout günlüklerini okuyan bir CLI komutudur. [CLI girişi](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/cli/team.ts#L1794) · [Runtime başlangıcı](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/team/runtime.ts#L3695)

```mermaid
flowchart TD
    CLI["omx team"] --> Gate{"Onaylı plan eşleşiyor mu?"}
    Gate -->|Evet| DAG["PRD, test spec ve DAG"]
    Gate -->|Hayır| Text["Metin tabanlı görev planı"]
    DAG --> Alloc["İşçi sayısı ve rol dağıtımı"]
    Text --> Alloc
    Alloc --> Runtime["Runtime, Git worktree ve terminal"]
    Runtime --> Notify["Gönderim kaydı ve bildirim"]
    Notify --> Claim["İşçi claim ve lease"]
    Claim --> Proof["Görev sonucu ve kabul kanıtı"]
    Proof --> Close["Kapanış ve kaynak kontrolü"]
    Claim -. "Canlı koşumda ayrı kayıt" .-> Usage["Codex oturum günlükleri"]
```

## Plan seçimi, iş dağılımı ve paralellik

| Girdi | Doğrulanan seçim | Kanıt |
|---|---|---|
| Onay kapısından geçmemiş normal çağrı | Eski sidecar ortamda bulunurken `legacy_text`, gerekçe `dag_handoff_not_approved_for_invocation` | OMX-01 yerel planlayıcı |
| Onay kapısından geçmiş ve eşleşen artefaktlar | `team-dag-demo.json` ve `dag_sidecar`, A/B/C/V sırası | OMX-01 yerel planlayıcı |
| Talep 1, 2, 5 ve plan varsayılanı | Etkin işçi sayısı 1, 2, 4 | OMX-02 yerel planlayıcı |
| Talep 1, 2, 5 ve açık CLI sayısı | Etkin işçi sayısı 1, 2, 5 | OMX-02 yerel planlayıcı |

Her kapasite koşulunda iki başlangıç şeridi ve dört yararlı işçi şeridi hesaplandı. Sayılar bu fikstürün grafiğine ait. A ve B tamamlanana kadar C claim alamadı. C tamamlanmadan V de claim alamadı. İki ayrı Git worktree’si aynı ilk commit’ten üretildi, işaret dosyaları yalnız kendi ağaçlarına düştü ve ana repo temiz kaldı. Bunlar plan ve yerel durum kanıtı. Sağlayıcı işçilerinin aynı anda çalışması ölçülemedi. İlk hatalı fikstürde dosya değiştirme tarihinin eski PRD’yi eleyeceğini varsaydım. Kaynak seçimi gömülü zaman damgası ve dosya adı karşılaştırmasını kullanıyor. Fikstürü gerçek sıralama kuralına göre düzelttim ve yeniden çalıştırdım. [Fikstür olayları](kanit/fixture-events.json) · [Kaynakta artefakt sıralaması](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/planning/artifact-names.ts#L92)

## Gönderim, kabul, hata ve kapanış

| Durum | Gözlem | Kanıt |
|---|---|---|
| Gönderim bekliyor | TypeScript yerel yol aynı çağrıyı tek istek kimliğine bağladı. | OMX-04 |
| Native kayıt ve replay | Windows `omx-runtime.exe` ilk isteği `pending` olarak sakladı. Replay çağrısı döndü. Aynı istek kimliğiyle ikinci gönderim CLI çıkış 1 verdi. | OMX-04 |
| Gönderim teslim edildi | Ayrı notified/delivered komutları ve son snapshot tek kaydı `delivered` gösterdi. Fiziksel işçi açılmadı. | OMX-04 |
| Lease ve sahiplik | Etkin lease başka claim’i engelledi. Kontrollü süresi geçmiş lease temizlenince yeni işçi yeni token ve sürümle claim aldı. Önceden tamamlanan iş korundu. | OMX-05 |
| Teslim kabulü | Yalnız “Tests passed” sonucu `invalid_completion_evidence` verdi. Yanlış dosya bağımsız kabulü geçemedi. Doğru dosya, commit ve güncel claim’e bağlı kanıtla iş tamamlandı. | OMX-06 |
| Normal ve zorunlu kapanış | Normal kapanış bekleyen iş varken reddedildi. Kabulden sonra normal kapanış, ayrı fikstürde ise forced kapanış config’i kaldırdı. Fikstür kaynak dosyası korundu. | OMX-08 |

Windows psmux 3.4.0 ayrı bir ad uzayında süreçli pane açtı ve kontrollü kapatıldı. Son `has-session` çıkışı 1, gözlenen pane PID’si de kapanıştan sonra yoktu. Bu psmux’un kendi gözlemi. İzole Codex test ortamı `Not logged in` döndürdü. `omx team` komutunda ayrıca terminal dışı Codex prompt modu `prompt_mode_codex_requires_tty` ile reddedildi. WSL yüklü değildi. Önerilen macOS/Linux ortamındaki davranışa Windows verisiyle hüküm verilmedi. [Runtime olayları](kanit/native-dispatch.json) · [Pane gözlemi](kanit/psmux-observation.json) · [Kapanış sözleşmesi](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/docs/contracts/team-delivery-state-contract.md)

## Oturum sayaçları

`omx session usage --codex-home <izole dizin> --json` iki sentetik rollout dosyasında, canlı ve arşiv kopyalarına yazılmış aynı oturum kimliğini tek saydı. Son geçerli kümülatif snapshot **120 girdi, 50 önbellekli girdi, 25 çıktı ve 145 ham toplam** döndürdü. Önbellek dışı girdi ve çıktı toplamı 95. Muhakeme alanı bu sentetik oturumda bilinmiyor. Ekip lideri ve gerçek iki işçinin sağlayıcı sayaçlarını bağlayan bir canlı örnek oluşmadı. [Sayaç olayları](kanit/fixture-events.json) · [Sayaç sözleşmesi](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/docs/session-usage.md)

## Deney tablosu ve kapanış

| Deney | Kanıt düzeyi | Sonuç ve açık kalan kapsam |
|---|---|---|
| OMX-01 | `mock` | Gerçek derlenmiş planlayıcıda onaylı ve normal yollar ayrıştı. Canlı worker launch koşumu yok. |
| OMX-02 | `mock` | Altı kapasite girdisi ve bağımlılık kapısı gözlendi. Gerçek fiziksel işçilerin süre örtüşmesi `blocked`. |
| OMX-03 | `live` yerel Git | İki gerçek worktree ve ayrı işaret doğrulandı. Ayrı sağlayıcı işçileri `blocked`. |
| OMX-04 | `mock` ve `live` native runtime | Yerel tekrar ayıklaması ve native replay/duplikasyon kontrolü doğrulandı. Fiziksel worker gözlemi `blocked`. |
| OMX-05 | `mock` | Lease kontrollü geriye alındı. Yeni sahiplik ve korunmuş teslim doğrulandı. İki gerçek işçiyle süreç kesme `blocked`. |
| OMX-06 | `mock` | Yanlış sonuç araştırma fikstürünün bağımsız testinde kaldı. OMX'ta marker-only ret ve yapılandırılmış makbuzla tamamlanma görüldü. |
| OMX-07 | `mock` girdi, `live` CLI | İki kopya tek sayıldı. Gerçek iki sağlayıcı işçisine ait mutabakat `blocked`. |
| OMX-08 | `mock` ve `live` psmux | Normal/forced state kapanışı ve ayrı psmux pane kapanışı doğrulandı. Gerçek tek işçi iptali ve bütünleşik ekip kapanışı `blocked`. |

Geniş seçili depo testi 814 vaka çalıştırdı. 529 geçti, 265 başarısız, 20 atlandı. İlk koşumda shell ve native Rust önkoşulları eksikti. Hedefli kontratlarda 61/62 geçti. Kalan test, Git submodule arşivleme hatasının beklenen reddini üretemedi. Portable runtime ve Git shell ile yeniden çalıştırılan toparlanma seçkisinde 8 geçti, 3 başarısız, 1 atlandı. Kalanlar sahte runtime’ın Windows’ta çalıştırılamaması, duplicate-start testinde beklenen reddin gelmemesi ve ready-prompt testinin beklenen aşamadan önce tmux lider pane kapısına takılmasıydı. Geniş setin bütün hataları tek nedene atfedilemez. [Koşum sayıları, kapsamlar ve günlük özetleri](kanit/manifest.json)

**Kapanış durumu.** Sekiz senaryonun kaynak ve yerel deney sonuçları kaydedildi. Uygun izole sağlayıcı oturumu olmadan ölçülemeyen işçi davranışları açıkça işaretlendi. Gerçek rol/model/effort ile çalıştırma, paralel model turu, canlı kullanım farkı ve bütünleşik süreç temizliği için ölçüm oluşmadı. Herhangi bir kişisel hesap bağlantısı veya ayar değişikliği kullanılmadı. [Yeniden çalıştırılabilir fikstür](kanit/fixture.mjs)

## AGWF için ikinci denetim

- **OMX-06 · Kabulün sınırı.** `transitionTaskStatus`, `requires_code_change === true` işlerde güncel claim, süresi dolmamış lease, yapılandırılmış test beyanı, mevcut commit ve temiz worktree denetliyor. Doğrulama komutunu yeniden yürütmüyor. Derlenmiş doğrulayıcıya bilinçli olarak yanlış bir sonuç dosyası ve mevcut olmayan komut için yazılmış sentetik `passed` makbuzu verdim. Makbuz mevcut commit’i döndürdü. Yukarıdaki bağımsız dosya kabulü araştırma fikstüründe yapılan ikinci kontroldür. AGWF için çıkarım, claim ve commit bağı ile bağımsız sonuç kabulünün ayrı şartlar olması. [Durum geçişi](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/team/state/tasks.ts#L228) · [Makbuz doğrulayıcı](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/team/completion-evidence.ts#L33) · [Deney sonucu](kanit/acceptance-audit.json)
- **OMX-02 · Kapasite tahmini.** Başlangıç şeridi, hazır DAG düğümlerinin sıralanmış tam dosya listelerine göre gruplanıyor. `{a,b}` ve `{b,c}` ayrı gruplar sayılabilir. Bu sayım kısmi dosya çakışmasını ölçmüyor. Açık CLI işçi sayısı da normal yararlı şerit tavanını aşabiliyor. AGWF’de işçi sayısı gerekçelendirilirken tahmin, çakışma kontrolü ve gerçek çalıştırma makbuzu ayrı kanıtlanmalı. [Şerit ve işçi hesabı](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/team/repo-aware-decomposition.ts#L142)
- **OMX-04 · Replay makbuzu.** Gözlenen `ReplayRequested`, replay isteğinin kaydıdır. Aynı kimlikle ikinci kuyruğa alma reddedildi ve fixture sonradan `MarkDelivered` çağırdı. Testte işçiye fiziksel yeniden gönderim veya işçinin başlama makbuzu oluşmadı. AGWF’nin belirsiz dispatch uzlaştırmasında ürün içi olay ve native çocuk kimliği iki ayrı koşul. [Rust olay üretimi](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/crates/omx-runtime-core/src/engine.rs#L187) · [Native komut izi](kanit/native-dispatch.json)
- **OMX-07 · Dönem filtresi ve sayaç kapsamı.** `--since` son etkinliği filtreliyor ve seçilen oturumun mevcut kümülatif sayacını getiriyor. Tarih sınırından önceki kullanım da sayıda olabilir. Arşiv kopyalarının tek sayılması, aynı AGWF görevinin parent ve child turlarının tekilleştirildiğini göstermez. J07 için session-cumulative rapor, response kimliği ve tur bağı üzerinden yapılan ölçümden ayrı tutulmalı. [Sayaç sözleşmesi](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/docs/session-usage.md)

## İki turlu şüpheci denetim

### Tur 1 — Kaynak ve çağrı zinciri

`omx team status`, `monitorTeam(..., {readOnly: true})` kullanıyor. Salt okuma, süresi dolmuş claim'i tespit edip ayrı listede bırakıyor. Yazabilen monitor yolu dolmuş claim'i state'te pending'e çeviriyor. Claim işlemi ve klasör lock'u farklı mekanizmalar. Task geri alınabilirken sahibi çökmüş veya doğrulanamayan bir state lock'u `team_lock_recovery_required` ile operatöre bırakılıyor. Salt okuma çıktısını otomatik düzeltme veya eski sürecin fiziksel olarak durması diye değerlendirmek yanlış olur. [CLI çağrı noktası](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/cli/team.ts#L1537-L1538) · [Monitor ayrımı](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/team/runtime.ts#L4843-L4881) · [Lock kararı](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/team/state/locks.ts#L60-L73)

### Tur 2 — Olumsuz kontrol

Derlenmiş `dist/team/state.js` ile geçici dizinde bir işçili takım açıp üç `mode: required, required_parallel_probe: true, skip_allowed_reason_required: true` görevi oluşturdum. Her birini claim edip terminal geçişini çağırdım. Düz metin `missing_delegation_compliance_evidence` ile reddedildi. `Subagent spawn evidence: imaginary session` hiç native işçi başlatmadan `spawned/terminal_result` kaydı oluşturdu. `Subagent skip reason: fixture bypass` aynı ayarla `skipped/terminal_result` olarak kabul edildi. Ürün testinde de native dispatch olmaksızın yazılan marker başarı bekliyor. Bu durum önceki test makbuzu probleminden ayrı, delegasyonun kendisinin nasıl ispatlandığıyla ilgili. Gerçek alt ajan sayısı ancak native makbuz ve kullanım iziyle doğrulanabilir. [Terminal sonucu ayrıştırıcı](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/team/state/tasks.ts#L154-L183) · [Ürün testi](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/team/__tests__/state.test.ts#L1705-L1756)

 
## 5 Aralık 2026 yeniden doğrulama

Windows alt modül arşivleme seçkisinde Missing expected rejection hatası tekrarlandı. Test, belirli bir arşivleme hatasında işlemin reddedilmesini bekliyordu. Olağan iki dosya senaryosunda geçici Git izin profiliyle işçi commit'leri oluştu. Ürün kapanışı için işçi sandbox'ı dışında denetleyici gerekti. [Hedefli TAP](kanit/tekrar-2026-12-05/worktree-submodule.tap) · [Canlı tekrar](CANLI-INCELEME-2026-12-03.md#5-aralık-2026-engel-odaklı-tekrar)

## GPT-6.2 Sol / xhigh canlı teslim denetimi

İki gerçek işçi ayrı worktree'lere bağlı olarak çalıştı ve kendi dosyalarını commit'ledi. Her commit beş bağımsız testten geçti. Ürün, işçi sandbox'ından Git alt sürecini başlatamadı. Aynı teslim sözleşmesi dış denetleyicide iki temiz ve doğrulanmış HEAD'i kabul etti. [Canlı koşum](CANLI-INCELEME-2026-12-03.md#bağımsız-başlatma-ve-teslim-kontrolü)

Son `on-request` koşumunda her işçi kendi terminalinden yerel teslim komutu için izin istedi. İki işçi turu `gpt-6.2-sol / xhigh` olarak doğrulandı ve ayrı çalışma ağaçlarındaki HEAD’lerle eşleşen iki `completed` makbuzu elde edildi. İzin denetimleri ayrı oturumlarda kaydedildi. [İşçi teslimi ve izin kaydı](CANLI-INCELEME-2026-12-03.md#gpt-62-sol--xhigh-tekrarı)
