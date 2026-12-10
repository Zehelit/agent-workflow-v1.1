# Superpowers — Kaynak ve çalışma röntgeni

3 Aralık 2026 · [Deney planı](INCELEME-ARASTIRMA-RAPORLAMA-PLANI.md) · [İlk röntgen](RONTGEN-2026-12-02.md) · [Kanıt manifesti](kanit/manifest.json)

Superpowers, geliştirme işini planlama, uygulama, inceleme ve kapanış adımlarına bölen bir skill paketi. Ajan başlatma, mesajlaşma, model seçimini uygulama ve paralellik hostta gerçekleşiyor. Paketin Bash yardımcıları görev metni, Git review diff’i ve plan çalışma klasörü üretir. Uygulayıcı ve inceleyici arasındaki kapılar büyük ölçüde modelin izlediği kurallardır. Inline yolun `task-done` betiği başarısız testte ledger’a tamamlanma satırı yazmayı gerçekten engeller. [Subagent-driven development](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/SKILL.md) · [Doğrulama betiği](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/executing-plans/scripts/task-done)

## Sürüm ve ortam

Plan, GitHub `main` ve kararlı `v7.0.2` aynı `22f0b463e7a5e579904dd6211a520321035526f7` commit’ine işaret etti. Windows x64, taşınabilir Git Bash `2.56.1.windows.2`, Node `24.21.0` ve gerçek Codex App Server `0.173.0` kullanıldı. `skills/list` çağrısı beş ilgili skill’i geçici repo içinden buldu ve her dosyanın SHA-256’sı sabit kaynakla eşleşti. Host discovery ve workflow deneyi ayrı. Native workflow deneyinin parent ve child cevapları yerel SSE sağlayıcısında önceden programlandı. Repo, branch, dosya yazımı, commit ve native child thread’ler gerçekti. Kod önerilerinin dosyaya uygulanmasını kontrollü fixture yaptı. Claude Code’un model kullanan upstream entegrasyon testi yerel `claude` çalıştırılabilir dosyası bulunmadığı için açık kaldı. [Kararlı sürüm](https://github.com/obra/superpowers/releases/tag/v7.0.2) · [Native skill envanteri](kanit/skills-observations.json) · [Deney](kanit/workflow-observations.json)

## Skill seçimi ve iş dağılımı

| İş tipi | Kaynaktaki yol | Yürütme ve kabul |
|---|---|---|
| Plan mevcut, görevler bağımlı veya aynı dosyada | `subagent-driven-development` | Kontrol ajanı tek görevin brief’ini, kapsamını ve önceden kaydedilen `BASE` commit’ini hazırlar. Ayrı uygulayıcı, ayrı birleştirilmiş spec ve kalite inceleyicisi, gerektiğinde kontrollü fix turu. Sonraki görev kabulden sonra. |
| Aynı plana tek oturumdan ilerleme | `executing-plans` | Ana ajan uygular. `task-start` görev başlangıcını, `task-done` gerçek test sonucunu ve ledger’ı tutar. Son review ayrı. |
| Etkileri ayrılmış bağımsız araştırma veya onarım | `dispatching-parallel-agents` | Ayrı problem alanlarına aynı anda dispatch, ardından sonuçları kontrol ve entegrasyon. Ortak dosya veya bağımlı akış bölünmez. |
| Birkaç küçük, aynı biçimde değişiklik | SDD batching | Bir kısa brief içinde dosyaları ve değişiklikleri listele. Tek implementer ve tek inceleme. |
| Uygulamadan önce izolasyon ve sonunda teslim | `using-git-worktrees`, `finishing-a-development-branch` | Uygun çalışma alanında Git baseline’ı, doğrulama ve son inceleme. Kullanıcıya uygun teslim seçeneği ve worktree yaşam döngüsü. |

[Paralel skill](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/dispatching-parallel-agents/SKILL.md) · [Batching](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/references/batching.md) · [Worktree](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/using-git-worktrees/SKILL.md)

```mermaid
flowchart TD
    A[Kontrol ajanı planı ve worktree'yi okur] --> B[task-brief ve BASE]
    B --> C[Native implementer ve kısa rapor]
    C --> D[review-package BASE ile HEAD]
    D --> E[Ayrı görev incelemesi]
    E -->|Açık bulgu| F[Fix ve dar kapsamlı yeniden inceleme]
    F --> E
    E -->|Kabul| G[Ledger ve sonraki görev]
    G -->|Plan tamam| H[Final dal incelemesi ve kapanış]
```

`task-brief` gerçek plan dosyasını göreve göre böldü. A’nın brief’i B’nin işaretini, B’ninki A’nın işaretini taşımadı. Native dispatch’te `fork_turns:none` verildiğinde ana geçmiş kontrol işareti hiçbir child isteğine gitmedi. İlk review paketi, birinci görevin iki commit’ini birden içerdi. İlk inceleme fixture’ı bir şartname hatası ve bir ayrı API kalitesi sorunu döndürdü. Düzeltme, yeni bir thread açmadan orijinal implementer adresine `followup_task` olarak ulaştı. Yeniden inceleme yalnız ilk review’dan sonraki fix diff’ini aldı. [Brief kodu](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/scripts/task-brief) · [Review paketi](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/scripts/review-package) · [İlk diff](kanit/first-review.diff) · [Fix diff’i](kanit/followup-review.diff)

Task review bir somut planla ve uygulayıcı raporuyla yürür. Gerçek ve ilerlemeyi etkileyen bulgular fix turuna girer. İlk üç tur mevcut uygulayıcı bağlamını kullanmayı, dördüncü ve beşinci tur yeni ve daha yetenekli uygulayıcıya geçmeyi tarif eder. Beş tur sonrasında kalan bulgular ve kararlar ledger’a yazılır. Son dal incelemesi merge-base’den HEAD’e bakar. Toplu final fix seçeneği ve sonra bir kez dar re-review tarif edilir. Deney bir fix turu ve temiz final verdict yürüttü. Beş turluk gerçek maliyet veya gerçek model inceleme doğruluğu çıkarılamaz. [Fix kuralları](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/references/fix-loop.md) · [Final kuralları](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/references/final-review.md) · [Final diff’i](kanit/final-review.diff)

## Zaman çizelgesi, token ve rol

- **Bağımlı plan.** Uygulayıcı A → ayrı review → aynı uygulayıcıya fix → ayrı re-review → B uygulayıcısı → B review → final review. Altı native child kimliği, yedi child model isteği. B açılmadan önce A’nın bağımsız fonksiyon oracle’ı geçti. B’nin çıktısı `RESULT=6`. Başlatma, sonuç ve model makbuzları ayrı kaydedildi. [Native makbuzlar](kanit/workflow-observations.json)
- **Paralel iş.** İki farklı dosya için iki ayrı native child isteği **656 ms** örtüştü. Birleştirilen commit iki hedef dosyayı taşıdı. Aynı dosyada çakışan üçüncü talebi fixture kontrolü dışarıda bıraktı. Otomatik bir dosya kilidi veya host engeli deneyde çalıştırılmadı. [Paralel iz](kanit/workflow-observations.json)
- **Model ve effort.** Kaynak mekanik işte hızlı, entegrasyonda standart, mimaride ve geniş final review’da güçlü model öneriyor. Deneyin model adı sabit `gpt-6.2-sol`, kullanım verisi sahte. Wire üzerinde mekanik iş, review ve final için sırasıyla `low`, `medium` ve `high` görüldü. Aynı implementer’a fix follow-up’ı onun `low` effort’unu korudu. Model sınıflarının göreve göre başarısını gerçek modellerle kıyaslayan veri yok. [Model seçimi](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/SKILL.md) · [Wire kayıtları](kanit/workflow-observations.json)

| Aynı üç sabit değişiklik | Implementer | Review | Ana istek | Child istek | Sentetik toplam token |
|---|---:|---:|---:|---:|---:|
| Tek brief | 1 | 1 | 6 | 2 | 144 |
| Ayrı brief | 3 | 3 | 14 | 6 | 360 |

Her kol aynı üç dosya için aynı çıktı SHA-256’sını üretti. Toplam, parent geçmişini yerleştiren ilk isteği de içeriyor. Yerel sağlayıcı her cevapta 11 input ve 7 output bildirecek şekilde programlandı. Bu deneydeki **8 ve 20 gerçek protokol isteği**, bağlam/tur çarpanını gösteriyor. **144 ve 360 gerçek abonelik veya model kullanım ölçümü değildir.** [Batch koşumları](kanit/workflow-observations.json)

## Kesinti ve kapanış

A kabulünden sonra yeni shell ledger’ı tekrar okudu. A’nın commit’i ve tamamlanma satırı vardı, ilk açık görev B olarak bulundu. A tekrar dispatch edilmedi. Gerçek sağlayıcı kompaksiyonu veya canlı oturum kaybı bu kontrolde üretilmedi. Inline `task-done`, B’de gerçek testten kod `0` alıp kabul satırı yazdı. Kontrollü sonraki testin kodu `17`, ledger’da o iş için tamamlanma satırı oluşmadı. Fixture branch’inin raporu ana branch’e geçmedi, worktree durdu. Son review ayrıca temel commit’ten HEAD’e uzanan paketi aldı. [Ledger kurtarma](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/references/resuming.md) · [Kapanış doğrulaması](kanit/workflow-observations.json)

## Deney matrisi

| Deney | Sonuç ve sınır |
|---|---|
| SP-01 | `live` brief dosyası ve native child thread. `mock` görev cevabı. Ana sohbet işareti child wire’ında yok. |
| SP-02 | `live` bağımlı native dispatch, farklı reviewer, aynı implementer’da fix follow-up ve Git kabulü. Sıra `mock` fixture kararına dayanıyor. |
| SP-03 | `live` iki gerçek native child isteği 656 ms örtüştü ve entegre dosyalar Git’te görüldü. Çakışan kol `mock` controller seçimi. |
| SP-04 | `live` 2 ve 6 child istek/oturum, eşit dosya checksum’ı. `mock` provider sayaçları. |
| SP-05 | `live` hash’li iki commit’li review paketi, aynı implementer kimliğiyle düzeltme ve yeni diff. `mock` spec/kalite bulgusu ve reviewer kararı. |
| SP-06 | `live` model/effort wire alanı, `mock` cevap. Üç effort görüldü, gerçek farklı model sınıfları `blocked`. |
| SP-07 | `live` yeni shell ile ledger ve gerçek commit geri okuma. Sağlayıcı kompaksiyonu `not_run`. |
| SP-08 | `live` ayrı final reviewer makbuzu, `task-done` içinde başarı ve kod `17` karşı örneği. Gerçek model bitiş kararı ve dış merge `not_run`. |

## Kapanış

Superpowers’un maliyetle ilişkili en somut tercihi, her bağımsız uygulama ve incelemeye yeni bağlam ayırması. Aynı şekilli işleri birleştirme kuralı bunun tekrarını azaltıyor. Sonuç kalitesi ve maliyetin karşılığını değerlendirmek için gerçek modelle eşlenmiş görev ve kullanım kayıtları gerekir. Native keşif beş skill’i buldu. `tar.gz` paketini fixture metadata ile ürettim ve aynı beş skill’in baytlarını arşivden doğruladım. Upstream ZIP suite’i yerel araç koşullarına, Windows sync suite’i 24 hataya takıldı. Helper ve host bootstrap sonuçları ayrıca kaydedildi. [Test özeti](kanit/targeted-tests.json) · [Paket kanıtı](kanit/package-observations.json)

## AGWF için ikinci denetim

- **SP-04.** Ayrı yanıt kimlikleri ve parent görev turu tekrar sayıldı. Tek brief 5 ana ve 2 child yanıtıyla **126** sentetik token kullandı. Ayrı brief 13 ana ve 6 child yanıtıyla **342** sentetik token kullandı. Önceki **144 ve 360** sayıları her iki kolda birer ön hazırlık isteğini de içeriyor. İki kolda üç dosya aynı checksum'ı verdi. İçerik ve inceleme kararları fixture tarafından sabitlendiği için gözlem, çağrı sayısı ve muhasebe sınırıyla sınırlı. [Yeniden hesap](kanit/accounting-and-acceptance-audit.json) · [Ham kayıtlar](kanit/workflow-observations.json) · [Birleştirme kuralı](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/references/batching.md#L3-L11)
- **SP-07 ve SP-08.** `task-done`, inline yürütmede kendisine verilen komutun çıkış koduyla ledger kaydı açıyor. Boş değişiklik ve `bash -c 'exit 0'` ile yaptığım karşı deneyde HEAD sabitken `Task 1: complete` yazdı. Aynı aralığa `review-package` kod `3` ile boş commit aralığı hatası verdi. `resuming.md`, plan adı eşleşen ledger satırlarını yeniden dispatch etmemek için kullanıyor. Devam deneyinde ledger ve commit shell'den okundu. Canlı sağlayıcı oturumunun yeniden bağlanması veya kabul testinin yeniden yürütülmesi ölçülmedi. [Karşı deney](kanit/accounting-and-acceptance-audit.json) · [Task-done kabulü](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/executing-plans/scripts/task-done#L42-L55) · [Review aralık kontrolü](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/scripts/review-package#L35-L41) · [Ledger devam kuralı](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/references/resuming.md#L3-L12)

## İki turlu şüpheci denetim

### Tur 1 — Kaynak ve çağrı zinciri

`review-package` nesnelerin varlığını, ancestor ilişkisini ve commit aralığının boş olmamasını doğruluyor. Paketi yalnız seçilmiş BASE..HEAD aralığından üretiyor. Beklenen dosya listesi ve çalışma dizininin temizliği bu scriptin kabul koşulları arasında yok. Task düzeltme kılavuzu ilk üç turda aynı uygulayıcıyı, son iki turda taze uygulayıcıyla birlikte daha yetenekli model seçimini tarif ediyor. Bu iki değişiklik birlikte yapılırsa etkinin hangisinden geldiği ayrıştırılamaz. Final review'da bütün bulgulara tek fixer ve tek dar re-review seçeneği, önceki M06'nın yanında ayrıca değerlendirilmeli. Kılavuz bir pahalı örnekten söz ediyor, genellenebilir gerçek model oranı vermiyor. İkinci final fix dalgası yerine kalan bulgular kayıt ve kullanıcı kararına taşınabiliyor. [Paket kapsamı](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/scripts/review-package#L35-L63) · [Task fix kuralı](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/references/fix-loop.md#L20-L34) · [Final fix kuralı](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/references/final-review.md#L18-L31)

### Tur 2 — Olumsuz kontrol

Geçici Git deposunda beklenen dosya değişikliğini commit dışında bıraktım. Aynı aralığa ilişkisiz bir dosya commit'i koydum ve bir untracked işaret ekledim. Gerçek Bash helper başarıyla bir paket üretti. İçine ilişkisiz commit girdi, dirty beklenen değişiklik ve untracked içerik girmedi. Nonempty range doğrulaması tek başına güncel görevin review edildiğini ispatlamıyor. Mevcut fixture'daki doğru ilk/fix/final aralıkları kontrollü controller tarafından seçilmişti. Dar diff optimizasyonu uygulanacaksa önce beklenen görev teslimi ile temiz ve doğru HEAD kilitlenmeli. Kalan bulguların tek fixer'da toplanması, gerçek modelde aynı hata yakalama ve toplam fix maliyetiyle karşılaştırılmalı. [Önceki dar diff](kanit/followup-review.diff) · [Kontrollü iş akışı](kanit/workflow-probe.py) · [Helper kodu](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/scripts/review-package)


## 5 Aralık 2026 Windows paketleme ve senkronizasyon tekrarı

Eksik Info-ZIP ve rsync ikilileriyle rsync'in gerekli üç DLL'i, SHA-256 doğrulanmış MSYS2 arşivlerinden geçici test dizinine çıkarıldı. ZIP grubunda ilk deneme Windows Python'a POSIX yol verdi. Windows yol biçimiyle tekrarlandığında ZIP zaman damgası yerel saat nedeniyle üç saat kaydı ve GNU tar sürücü harfini uzak sistem olarak yorumladı. Test sürecinde Windows yol dönüşümü, UTC ve TAR_OPTIONS=--force-local birlikte kullanıldığında ZIP ve tar.gz testlerinde **31/31** geçti. [Yol ve saat kontrolü](kanit/tekrar-2026-12-05/zip-win-paths.log) · [Geçen paket testleri](kanit/tekrar-2026-12-05/zip-utc-force-local.log) · [MSYS2 ZIP paketi](https://packages.msys2.org/packages/zip)

Senkronizasyon seçkisi, Git Bash'in POSIX yolları ve yerel rsync ile **57/57** geçti. Fikstür geçici depolar, taklit gh komutu ve yerel Git taşıması kullandı. Kirli check-out reddi, temiz no-op, kuru önizleme ve linked-worktree kontrolleri geçti. Claude Code CLI bu Windows test ortamında bulunmadığı için Claude içindeki native worktree deneyi açık. [Senkronizasyon kaydı](kanit/tekrar-2026-12-05/sync.log) · [rsync bağımlılık doğrulaması](kanit/tekrar-2026-12-05/dependencies.json) · [MSYS2 rsync paketi](https://packages.msys2.org/packages/rsync)

### Claude Code CLI erişim kontrolü

Anthropic’in Windows x64 npm paketinden **Claude Code 2.1.337** geçici test klasörüne çıkarıldı. Paket SHA-512 değeri kayıtla eşleşti ve Windows Authenticode imzası `Valid` döndü. CLI açıldı. İzole profilde `claude auth status` çıkış kodu `1`, `loggedIn: false` ve `authMethod: none` döndürdü. Model kullanan upstream entegrasyon için Claude Code oturumu gerekiyor. [İkili ve sağlayıcı ön kontrolü](kanit/tekrar-2026-12-05/claude-cli-auth-preflight.json) · [Windows npm dağıtımı](https://code.claude.com/docs/en/setup#install-with-npm) · [Kimlik durumunun sözleşmesi](https://code.claude.com/docs/en/cli-reference)
