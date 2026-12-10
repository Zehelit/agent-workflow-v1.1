# Oh My Codex Windows canlı incelemesi

> **5 Aralık 2026 kapsam kararı.** Bu belgedeki `gpt-6.1-sol` koşumları tarihsel kayıt olarak tutuluyor. Bunlardan çıkarılan görev kabulü, süre, token ve model davranışı sonuçları değerlendirme kapsamı dışında. Yeni model koşumları kendi ayar ve kanıtlarıyla belgelenir.

## GPT-6.2 Sol / xhigh tekrarı

Oh My Codex, geçici Codex CLI `0.174.0` ile iki işçi pane'i açtı ve başlangıçta `gpt-6.2-sol / xhigh` seçtiğini yazdı. Terminal, çalıştırmayı fikstür dışındaki bir konuşmanın ekranına yöneltti. İki test pane'i hemen kapatıldı. Geçici worktree'lerde native model yanıtı, görev başlangıcı, commit veya ürün teslimi oluşmadı. Bu Windows başlatma yolunda canlı teslim açık. [İzole başlangıç ve kapanış kaydı](kanit/xhigh-2026-12-05/startup.json) · [Worktree denetimi](kanit/xhigh-2026-12-05/audit.json) · [Model kataloğu](../openai-codex/kanit/model-katalogu-2026-12-05/tasinabilir.json)

### Bağımsız başlatma ve teslim kontrolü

`--no-daemon` işçileri doğru geçici dizine getirdi. İlk bağımsız deneme klasör güveni ekranında kaldı. Windows yol biçimiyle yalnız fikstürün Git kökü ve işçi worktree'sine verilen süreç içi güven ayarı, sonraki denemede iki yeni native oturum açtı. Her iki kayıtta model `gpt-6.2-sol`, effort `xhigh`. İki işçi kendi tek dosyasını commit'ledi ve iki temiz HEAD toplam **10/10** bağımsız davranış testini geçti. [Güven ekranında kalan koşum](kanit/xhigh-2026-12-05/embedded-trust-gate.json) · [Çalıştırıcı](kanit/xhigh-2026-12-05/omx_bridge.ps1) · [İşçi kayıtları](kanit/xhigh-2026-12-05/worker-before-controller.json)

İşçi sandbox'ında ürünün Node tabanlı kabul denetimi `spawnSync git EPERM` verdi. Aynı named profilde Git doğrudan çalıştı. Node içinden Git çağrısı tam ikili yoluyla da `EPERM` verdi. Dosya ve commit üretimi tamamlanınca takılan işçi turları durduruldu. Geçerli claim'ler ve işçilerin kendi HEAD'leriyle ürünün gerçek `transition-task-status` API'si denetleyiciden çağrıldı. İki ürün kaydı da **2/2 `completed`** ve `verified_head` işçi commit'iyle birebir eşleşti. Bu Windows sandbox yolunda işçinin kendi kapanış çağrısı açık. [Git süreç kontrolü](kanit/xhigh-2026-12-05/git-node.json) · [Ürün makbuzları](kanit/xhigh-2026-12-05/product-receipts.json) · [Son denetim](kanit/xhigh-2026-12-05/delivery.json)

### İşçinin kendi terminalinden teslim

Yeni geçici takımda `on-request` ile aynı iki işçi `gpt-6.2-sol / xhigh` çalıştı. Her işçi commit ve 5/5 dış kabulden sonra kendi terminalinden `fixture_finish.py` için tek izinli çağrı yaptı. Codex, iki çağrı için ayrı `codex-auto-review / low` oturumları kaydetti. Her iki işçinin native turu kapandı ve **2/2 `completed`** makbuzu ayrı işçi HEAD'lerini doğruladı. Bu koşumda denetleyici görev durumuna yazmadı. İşçiler sırasıyla 15 ve 13 model yanıtı üretti. İki izin incelemesi buna ek. [İşçi ve kullanım kaydı](kanit/xhigh-2026-12-05/worker-delivery-approved.json) · [Ürün makbuzları](kanit/xhigh-2026-12-05/worker-delivery-receipts.json) · [Başlatıcı](kanit/xhigh-2026-12-05/omx_leader-on-request.ps1)

## Tarihsel koşumlar

3 Aralık 2026 · `v0.22.35` kaynak `8fb138d` · Windows ve psmux `3.4.0`

İki gerçek Codex CLI işçisiyle iş dağıtımı, ayrı worktree, native model çağrısı ve iki doğru dosya üretimi gözlendi. İlk doğrulanabilir koşumda iki görev de OMX’ta `in_progress` kaldı. Codex’in `workspace-write` sandbox’ı her worktree içindeki dosya yazımına izin verdi, ancak Git’in ortak `.git/worktrees/…/index.lock` dosyasının yazımını engelledi. Bu yüzden başarılı dosya testi ile tamamlanmış ürün tesliminin sonuçları ayrıştı. [Önceki kaynak röntgeni](RONTGEN-SONUC-2026-12-03.md) · [Canlı native ve görev kanıtı](kanit/e00-live-2026-12-03/independent-cli.json)

## Birinci tur ve çalıştırma yolu

| Etap | Gözlem | Kanıtın sınırı |
|---|---|---|
| `omx team 2:executor` ve masaüstü ikilisi | İki pane ve worktree oluştu. Başlatma ve tetikleme makbuzları görüldü. İlk denemelerde worker’ın pane yolu ile Codex’in oturum yolu uyuşmadı. Ayrı `--cd` kontrolünde de worker istemcisi geçici test dışında bir konuşma açtı. Test pane’leri kapatıldı. | Masaüstü harici bir çalışma alanına bağlı oturum davranışıyla karşılaşıldığı için bu etaptan dış kabul ve güvenilir team usage çıkmadı. |
| Standalone CLI `0.163.0`, `gpt-6.2-sol` | İki worker, test worktree’lerinde native istemciyle açıldı. İkisi de sağlayıcıdan `model_not_in_accessible_catalog` aldı. Bağımsız kontrol, ana kullanıcı ayarındaki model adıyla aynı reddi verdi. | İstemci sürümüyle kullanılan model kataloğu eşleşmelidir. |
| Standalone CLI `0.163.0`, `gpt-6.1-sol / medium` | Model kataloğunda bu model ve effort gözlendi. Açık worktree yolu ve `workspace-write` ile her worker kendi dosyasını yazdı, iki task claim’i oluştu ve iki native oturum hedef dizinlerle eşleşti. | Farklı model ve harici CLI kullanıldı. Bu koşum doğrudan Codex E00 ile eşlenmiş tüketim kıyası oluşturmaz. |

Normal takım çağrısı **`legacy_text`** seçti. Plan onayı olmadığından `dag_handoff_not_approved_for_invocation` yazıldı. Görev metni iki ayrı uygulama dosyası tarif etse de OMX ilk görevi `Implement`, ikinciyi `Test` kalıbıyla oluşturdu. Aynı metni taşıyan iki görev, çalışan işçiler tarafından sabit dosya sözleşmesine göre yorumlandı. Onaylı DAG kapasitesi ve bağımlı C/V’nin gerçek sağlayıcıyla çalışması bu koşumun kapsamı dışında kaldı. [İlk iki pane başlangıç ve dağıtım izi](kanit/e00-live-2026-12-03/team-delivery.jsonl) · [Task şablonu örneği](kanit/e00-live-2026-12-03/task-2.json)

## Ayrı dosya kabulü ve tüketim

| Worker | Dosya kabulü | Git ve ürün durumu | Native yanıt | Ham girdi | Cache girdi | Çıktı | Cache dışı girdi + çıktı |
|---|---:|---|---:|---:|---:|---:|---:|
| `worker-1` | `validation.py` 5/5 | Seed HEAD, dosya untracked, `in_progress` | 14 | 388.919 | 322.048 | 2.983 | 69.854 |
| `worker-2` | `pricing.py` 5/5 | Seed HEAD, dosya untracked, `in_progress` | 11 | 287.052 | 257.536 | 2.870 | 32.386 |
| Kayıt toplamı | 10/10 | İki worker da Git index izni engeli bildirdi | 25 | 675.971 | 579.584 | 5.853 | 102.240 |

İki native başlangıç arasında 5 ms vardı. `worker-2` native turu tamamlanırken `worker-1` hâlâ yanıt üretiyordu. İlk worker’da bu kayda alınan native başlangıç için terminal olay yok. Toplamlar yalnızca kaydedilen tekil yanıtları kapsıyor. Kurulum, başarısız model erişim denemeleri ve önceki worktree uyuşmazlığı denemeleri bu tabloya eklenmedi. Ürün görev kabulü gerçekleşmediği için **kabul başına tüketim tanımsız**. Dış test, boş ve negatif girdileri de içeren beş deterministik örnekle her dosyayı ayrı çalıştırdı. [Native muhasebe ve dış kabul](kanit/e00-live-2026-12-03/independent-cli.json) · [Kanıt doğrulayıcısı](kanit/audit_live_workers.py)

## İkinci tur ve kapanış

İkinci geçerli koşumda aynı worker başlatma yöntemi, görev, model ve effort kullanıldı. Çağrıya yalnızca geçici deponun Git metadata dizini için `--add-dir` eklendi ve zaten kullanılan taşınabilir OMX runtime yolu terminal ortamında da verildi. İki worker bu kez native turlarını tamamladı ve iki dosya yine 5/5 dış testten geçti. İkisi de aynı ortak `index.lock` izin hatasını bildirdi. İki worktree'nin HEAD'i seed commit'inde kaldı ve iki OMX durumu `in_progress` olarak kaldı. Bu kontrol, ek dizin argümanının bu çalıştırma biçiminde commit engelini çözmediğini gösterir. Kullanım farkı için kontrollü bir A/B yorumuna elverişli değildir. [Git metadata kontrolü](kanit/e00-live-2026-12-03/git-metadata-control.json)

| İkinci koşumun kayıt kapsamı | Değer |
|---|---:|
| Native yanıt | 17 |
| Ham girdi | 442.713 |
| Cache girdi | 371.072 |
| Çıktı | 5.081 |
| Cache dışı girdi + çıktı | 76.722 |
| Native tur örtüşmesi | 94,384 sn |
| Bağımsız dosya kabulü | 10/10 |
| Commit'e bağlı OMX kabulü | 0/2 |

**Güçlü taraf.** Worktree, worker pane'i, görev claim'i ve native session ayrımı aynı gerçek koşumda bağlanabildi. İki dosya doğru çalışma kopyalarına yazıldı ve doğru sonucu verdi. **Gözlenen zayıflık.** Windows terminal yolunda ürünün commit’e bağladığı kabul, Codex’in gerçek Git metadata yazım yetkisine de bağlı. Modelin bitirmesi, dosyanın testten geçmesi ve ürünün görevi kapatması farklı olaylar. Named test pane'leri kapatıldı ve ilgili PID'lerin sona erdiği doğrulandı. **Açık kapsam.** Desteklenen başka bir terminal ortamında uçtan uca commit ve makbuz, canlı onaylı DAG ile bağımlı işler ve çalışan worker'ın lease kaybından sonra tekrar dispatch'i bu Windows örneklerinde doğrulanamadı. Bu senaryoların yerel kontrat kanıtı kaynak röntgeninde kalır. [Lease ve terminal makbuzu kontrolleri](RONTGEN-SONUC-2026-12-03.md#iki-turlu-şüpheci-denetim)

## 5 Aralık 2026 engel odaklı tekrar

Aynı iki dosya görevi `v0.22.35`, psmux `3.4.0` ve bağımsız Codex CLI `0.163.0` ile `gpt-6.1-sol / medium` kullanılarak tekrarlandı. Doğrudan App Server Git ön kontrolü önce masaüstünden miras kalan kayıtlı Core ayarıyla başlatma hatası verdi. Yalnızca test alt sürecinde bağımsız Windows sandbox moduna geçildi. Standart `workspace-write` ile `git add` 128 döndü. Geçici worktree ve Git dizinlerine açık yazma izni veren adlandırılmış profilde aynı işlem 0 döndü ve dosya index'e alındı. [Git ön kontrolü](kanit/tekrar-2026-12-05/preflight.json) · [Başlatma profili](kanit/tekrar-2026-12-05/omx_bridge.ps1)

İlk yeniden başlatmada değiştirdiğim görev metni iki görevi aynı işçiye atadı. Koşumu kapattım ve önceki kısa görev dağıtımına döndüm. Son geçerli koşumda iki işçi ayrı worktree'lerde kendi tek dosyalarını commit'ledi. Her iki temiz HEAD **5/5** dış davranış testini geçti. Native ve JavaScript ürün yolları işçi sandbox'ından teslim sırasında alt süreç başlatma hatasına takıldı. Bir önceki yardım betiği yalnızca API zarfını denetlediği için başarısız iç sonucu başarı gibi yazmıştı. Son sürüm hem iç sonucu hem gerçek Task kaydını doğruluyor. [İşçi teslimi öncesi kayıt](kanit/tekrar-2026-12-05/worker-before-controller.json) · [Doğrulayıcı](kanit/tekrar-2026-12-05/omx_finish.py)

Test denetleyicisi iki gerçek işçi commit'ini ve geçerli görev claim'lerini kullanarak ürünün JavaScript `transition-task-status` çağrısını her worktree'de yeniden yürüttü. Dosya kabulü, commit kimliği ve iki ürün kaydı **2/2 `completed`** olarak doğrulandı. Yardımcı harici çağrı üretmedi. İşçilerin kayıtlı 22 model yanıtında cache dışı girdi ve çıktı toplamı 74.967 tokendı. İşçinin sandbox içinden kendi teslimini kapatması açık kaldı. [Son teslim kayıtları](kanit/tekrar-2026-12-05/delivery.json) · [Yardımlı ilk tekrar](kanit/tekrar-2026-12-05/assisted-delivery.json)
