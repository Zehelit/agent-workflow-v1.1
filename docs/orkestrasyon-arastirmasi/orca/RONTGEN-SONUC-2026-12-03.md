# Orca — Orkestrasyon incelemesi ve deney sonuçları

3 Aralık 2026 · Windows x64, Node 24.21.0, pnpm 12.18.0, Vitest 5.1.0. Kaynak testlerinin başlangıç revizyonu `1e933fbcf0168e02081b9d15167e82e07c3858b4`. Taşınabilir uygulama deneyi hash’i doğrulanan `v1.4.287` paketi ve `2b532cbb78828706c43415fb5052adddca152c19` kaynak sürümüne ait. Plan revizyonu ile kararlı sürüm arasında orkestrasyon CLI/runtime yollarında 36 dosya değişti. Çalışma disposable Git fixture ve loopback’e bağlı ayrı Orca profiliyle yapıldı. [Deney planı](INCELEME-ARASTIRMA-RAPORLAMA-PLANI.md) · [Kararlı paket](https://github.com/stablyai/orca/releases/tag/v1.4.287) · [Yerel CLI kanıtı](kanit/portable-observation.json)

## Kimlikler ve akış

Run bir görev ve posta kutusu kapsamı. Task iş tanımı. Dispatch o işi belirli işçiye ve konuma verme denemesi. İşçi yerel veya uzak runtime’da bir çalışma alanına veya terminale bağlanabiliyor. Normal kapanışta Task sonucu, Dispatch settle, agent/terminal durumu ve fiziksel süreç sona erme kanıtı ayrı. Run açmak tek başına yerleştirme veya zamanlama başlatmıyor. [Koordinasyon kaynak rehberi](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/skill-guides/orchestration.md) · [Süreç kapanışı](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/skill-guides/orchestration/references/worker-teardown.md)

```mermaid
flowchart LR
  C["Koordinatör terminali"] --> R["Run ve inbox"]
  R --> T["Task ve bağımlılıklar"]
  T --> D["Dispatch ve girişim makbuzu"]
  D --> W["Yerel veya uzak çalışma alanı"]
  W --> M["Worker sonucu veya escalation"]
  M --> R
  D --> L["Ayrı liveness ve release kanıtı"]
```

## Gerçek paket davranışı

Paket kurucusu çalıştırılmadan doğrulanıp geçici dizine çıkarıldı. Portatif launcher ilk denemede durum beklemesinde zaman aşımına uğradı. Paketteki CLI JavaScript girişi, ayrı `ORCA_USER_DATA_PATH` ve açık uygulama yolu ile gerçek Electron runtime’ı loopback’e bağladı. Pairing devre dışıydı. Gerçek Git repo kaydı ve terminal oluşturma çalıştı. Terminal kimliği sağlanmadan `run-create` çağrısı `no_active_sender_terminal` verdi. Yalnız deney için açılan terminalin kimliğiyle çalışmalar ve görevler yaratılabildi.

- **Yerleşim ve iş çıktıları.** Orca CLI aynı başlangıç HEAD’inden bir alt ve bir üst seviye worktree oluşturdu. Git üç kayıt gösterdi. Alt worktree’nin lineage alanı doluydu. İki ayrı Orca terminalinde yalnız kendi checkout’una sonuç yazan kısa süreçler açıldı. PID’ler farklıydı ve çalışma aralıkları **3,583 saniye** örtüştü. İşlevsel kontrol iki işaretin doğru checkout’a düştüğünü ve ana depoya düşmediğini doğruladı. Bu yol `terminal create` üzerinden. Üç farklı `worker-start` makbuzunun karşılığı yalnızca plan ve kaynakta açık.
- **Posta kutusu.** Aynı Run’a iki farklı mesaj gönderildi. Salt `peek` ikisini FIFO sırasında döndürdü. İlk tüketen okuma aynı iki mesaj kimliğini döndürdü. Sonraki tüketen okuma ve son `peek` boştu. Ayrı runtime kayıtlarında sentetik mesajlar dışında kullanıcı içeriği işlenmedi.
- **Yerel kapanış.** Deney koordinatör terminalinin kapatma makbuzu ve ardından alınan terminal listesi saklandı. Terminal kapatma ile Dispatch settle ayrımı, bu pakette iki farklı yüzey olarak kaldı.

[Git, süreç ve mesaj kayıtları](kanit/portable-observation.json)

## Deney matrisi

| Deney | Kanıt düzeyi | Sonuç ve açık kalan kapsam |
|---|---|---|
| ORC-01 | `live` yerel CLI ve Git, `source` worker yerleşimi | Mevcut repo ve terminal, alt ve üst seviye worktree oluşumu gözlendi. Üç yerleşimin model işçisiyle makbuz zinciri açık. |
| ORC-02 | `live` terminal süreci ve Task kaydı | İki checkout marker’ı ve tekrarlarda 3,583 ile 3,633 sn örtüşme doğrulandı. İki bağımlı iş tamamlanmadan C `pending` kaldı. İki gerçek model Dispatch’i ve bunlara bağlı C’nin otomatik başlaması açık. |
| ORC-03 | `live` CLI/runtime | İki farklı sıra ve kimlik, salt peek ve tüketim doğrulandı. |
| ORC-04 | `mock` kaynak testi | Gerçek CLI kodu yerel taşıma fikstüründe kayıp cevaptan sonra özgün makbuzu aldı. Tam ürün içinde ikinci fiziksel worker’ın açılmaması ayrı gözlem ister. |
| ORC-05 | `source` | Aynı retry zincirinde üç başarısız başlangıç devre kesiciyi tetikliyor. Pakette üç denemeyle uçtan uca doğrulanması açık. |
| ORC-06 | `live` yerel terminal, `mock` worker sözleşmesi | Fiziksel terminal kapatma gözlendi. Worker sözleşmesi kontrollü `worker_done` için doğru pane otoritesini, yabancı pane reddini ve tekrarlı terminal sonucu doğruladı. Sağlayıcıyla süreci açık tutma ve sonuçsuz çıkış çift senaryosu açık. |
| ORC-07 | `source` ve `live` yerel olumsuz kontrol | Kayıtsız uzak hedef `invalid_argument` ile reddedildi. Bağlı uzak makineyle canlı olumlu deney erişilebilir değildi. |
| ORC-08 | `live` yerel çıktı | İki ayrı terminalin çıktısının konumu ve PID/zaman aralığı bağımsız doğrulandı. Sağlayıcı kullanım kimliği ve token gözlemi oluşmadı. |

Altı hedefli kaynak dosyasında **77 test geçti, 1 test başarısız oldu, 1 test atlandı**. Başarısız mailbox crash-recovery vakası kabul edilmiş Enter’ın tekrar oynatılmamasını sınarken bir kayıt bekledi ve boş liste aldı. Aynı vakanın Windows geçici dizin temizliği `EPERM` verdi. Bu kaynak revizyonu ve ortam için gerçek bir başarısızlık. Taşınabilir paketteki basit FIFO deneyinin başarısı bu çökme senaryosunu kapsamaz. Ayrı iki CLI dosyasına daraltılan koşum **7 geçti, 1 atlandı**. [Seçili test sonuçları](kanit/test-results.json) · [Kayıp başlangıç cevabı testi](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/src/cli/orchestration/workers/worker-start-timeout.test.ts) · [Toparlanma ve devre kesici sözleşmesi](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/skill-guides/orchestration/references/recovery-and-cleanup.md) · [Yerel deney çalıştırıcısı](kanit/portable_probe.py)

Kapanış denetimindeki tamamlayıcı **18 kaynak testi geçti**. Yetkili worker sonucu belirsiz başlangıçtan sonra kabul edildi. Yetkisiz pane sonucu görevi tamamlamadı veya bağımlılığı serbest bırakmadı. Test kolları eski assignment onarımını ve model bekleme bildirimini de doğruladı. [Worker kontrat testleri](kanit/worker-contract-tests.json) · [Kanıt manifesti](kanit/manifest.json)

**Kapanış durumu.** Sekiz senaryonun yerel ve kaynak kanıtı kontrol edildi. Bu incelemede bağlı ikinci Orca runtime ve izole, oturum açmış işçi sağlayıcısı bulunmadığı için model Dispatch’leri, işçi devre kesicisinin uçtan uca davranışı ve gerçek sağlayıcı sayaç mutabakatı açık kaldı. Çalışma sırasında iki geçici runtime kapatıldı. Yerel süreç ve dosya kanıtı [paket gözleminde](kanit/portable-observation.json) yer alıyor.

## AGWF için ikinci denetim

- **ORC-05 · Devre kesici kapsamı düzeltildi.** Üç olayın herhangi birer durdurma olması yeterli değil. Belgelenen sınır, aynı `--retry-of` zincirine ait üç başarısız başlatma. İşçinin rapor ettiği normal başarısızlık o başlatma sayacını ilerletmez. `stop_unknown`, fiziksel sürecin sona erdiğini ispatlamaz ve yeni denemeden önce `worker-show` ile makbuz incelenmelidir. Kullanıcının tekrar yetkisi, eski zinciri sessizce sıfırlamak yerine aynı Task’ın açıkça yeniden ele alınmasına bağlanır. [Yeniden deneme sözleşmesi](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/skill-guides/orchestration/references/recovery-and-cleanup.md#L19) · [Task kabul kapısı](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/src/main/runtime/orchestration/db/tasks/task-start-claim.ts#L70)
- **ORC-02 ve ORC-06 · DAG kaydı hazır işin otomatik yürütülmesini kanıtlamıyor.** `pending` bağımlı görev ve yetkili raporun release koşulu gözlendi. Bir child tesliminden sonra başka model işçisinin kendiliğinden açıldığı bu koşumda görülmedi. Worker kontratında yanlış pane raporu, doğru assignee görünen kimliği taşısa bile bağımlılığı açamadı. AGWF için işe yarayan örnek, terminal adresi veya ekrana düşmüş metin yerine görev, attempt ve process/pane kimliğine bağlı kabul. [Worker kontratları](kanit/worker-contract-tests.json) · [Koordinatör rehberi](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/skill-guides/orchestration.md)
- **ORC-04 · Yeniden okuma ve yeniden eylem.** Aynı request ID bir makbuzu yeniden oynatmak için kullanılır. Fiziksel işçi lifecycle’ındaki yeni istek veya açık retry, ayrı yetki ve ayrı kimlik gerektirir. Makbuzun gelmemesi halinde bu ayrım tekrar spawn riskini azaltır. [Teardown ve request kimliği](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/skill-guides/orchestration/references/worker-teardown.md#L50)

## İki turlu şüpheci denetim

### Tur 1 — Kaynak ve çağrı zinciri

Worker Dock'taki `wake` terimi bir başka maliyet sınırını gizliyor. `WorkerDockDelegationWake` mail transaction'ı açıkken veritabanı başına tek timer ile bekliyor. Commit sonrası yalnız mevcut mesajların kaynaklarını birleştirip veri görünümünü invalidate ediyor ve topology değişikliği bildiriyor. Rollback ile kaybolan mail normal yolda tetiklenmiyor. SELECT hata verirse kaynakları yeniden okutabilmek için fallback bildirim var. Bu yol model turu veya bağımlı iş başlatmıyor. İncelenen kaynakla kullanılan kararlı sürüm arasında bu dosyada fark çıkmadı. [Commit ve fallback](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/src/main/runtime/orchestration/dock/worker-dock-delegation-wake.ts#L75-L122) · [Wake hedefi](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/src/main/runtime/orchestration/dock/worker-dock-delegation-wake.ts#L171-L196)

### Tur 2 — Hata enjeksiyonu ve teslim sınırı

`vitest run src/main/runtime/orchestration/dock/worker-dock-delegation-wake.test.ts --maxWorkers=1 --reporter=dot` ile 6 test geçti. SQLite commit görünürlük sorgusu yapay olarak hata verdiğinde kaydedilmiş handoff sonradan bulunabildi. Hatalı listener kardeş akışlara engel olmadı. Kırık transaction-state kontrolünde pending wake'ler bırakılıp spin durduruldu. Ayrı worker testinde yabancı pane önce gelince bağımlıyı açamadı. Böylece yerel topoloji uyandırma, yetkili terminal teslimi ve yeni sağlayıcı isteği ayrı ayrı ele alınmalı. [Yeniden çalıştırılan hata testi](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/src/main/runtime/orchestration/dock/worker-dock-delegation-wake.test.ts#L127-L198) · [Sahiplik test kaydı](kanit/worker-contract-tests.json)


## 5 Aralık 2026 yeniden doğrulama

İki gerçek işçi, başlangıçta verilen teslim sözleşmesiyle iki ayrı koşumda sonradan takip girdisi gerektirmeden görevlerini kapattı. Windows mailbox testindeki ilk tekrar, yeniden başlatmadan önceki 500 ms beklentisinde kaldı. Windows gecikmesini kapsayan sonraki fikstürde yeniden açma ve replay kontrolleri geçti. [Canlı kapanış ve hata kaydı](CANLI-INCELEME-2026-12-03.md#5-aralık-2026-işçi-teslimi-tekrarı)

### Windows mailbox çökme sınırının yeniden testi

Sabit kaynak revizyonu 1e933fbc üzerinde Orca, Windows yerel PTY'ye mailbox bildirimi yazdıktan sonra Enter için metnin işlenme süresini de bekliyor. Önceki fikstür 500 ms'de duruyordu. Yeni fikstürün doğal Windows kolunda 126 karakterlik metin 0 ms'de, tek Enter sahte saatin 881 ms noktasında yazıldı. Ürün ayarının 500 ms'ye sabitlendiği kontrol kolunda Enter tam 500 ms'de geldi. PTY yazma geri çağrısı ilk veritabanını kapattı. Yeniden açılan SQLite satırı `ENTER_ATTEMPTED` durumundaydı. Yeni runtime her iki kolda da 4.000 ms içinde bildirim metnini ve Enter'ı yeniden yazmadı. Bağlı mailbox mesajı okuyabildi. Repaint kontrolü de geçti. Toplam **3/3**. Test Electron ile PTY'yi taklit ediyor ve gerçek SQLite dosyasını yeniden açıyor. [Test raporu](kanit/windows-crash-2026-12-05/test-report.json) · [Zaman izi](kanit/windows-crash-2026-12-05/run.log) · [Fikstür](kanit/windows-crash-2026-12-05/crash-timing.fixture.ts) · [Windows gönderim gecikmesi](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/src/main/runtime/orchestration/terminal-authority/write-orchestration-pointer-pty.ts#L61-L75)
