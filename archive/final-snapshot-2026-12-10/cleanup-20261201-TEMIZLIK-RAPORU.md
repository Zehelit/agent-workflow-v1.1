
# AGWF yerel temizlik raporu

**Tarih:** 1 Aralık 2026, İstanbul  
**Kaynak:** `C:\Users\Doruk\Desktop\agent-workflow`, yerel `main`, `3dfd957aea4a799e97eeb38fdc9d8365aac4d860`  
**Temiz aday:** `C:\Users\Doruk\Desktop\agent-workflow-cleanup-20261201\candidate`

## Kapsam ve sonuç

Kaynakta 6.006 dosya, 1.759 klasör ve bir Windows junction incelendi. İlk aşamada 6.003 dosyanın baytları kopyada karşılaştırıldı. Sürmekte olan başka bir incelemenin eklediği üç dosya daha sonra okunup aday envanterine katıldı. Son aday, yeni tarihsel özet dahil 3.073 dosya içeriyor.

Kaynağın Git metadata’sında 1.876 yol ayrıca envantere alındı. Aday bağımsız bir yerel Git kopyası. Paylaşılan Git obje dizini, ana depoya bağlı worktree ve yapılandırılmış remote bulunmuyor. Aday Git nesne bağlantı kontrolü geçti.

| Karar | Dosya sayısı |
| --- | ---: |
| İçeriği aynı SHA-256 ile korunan ZIP ve manifestlerden doğrulanan açılmış paket fazlalığı | 2.370 |
| Goal ve hesap protokolü ile ilişkisi bulunmayan üretilmiş TypeScript şema çıktısı | 437 |
| Geçici Python ortamı dosyası | 74 |
| Boş ve bağımsız tanı çıktısı | 46 |
| Kaynak betiği kalan Python bytecode önbelleği | 6 |
| Benzersiz bulguları yeni tarihsel belgeye aktarılan eski ara kayıt | 1 |
| **Adaydan kaldırılan özgün dosya** | **2.934** |

**1.056 klasör** de adaydan çıkarıldı. Dosya içeriği olarak aday **45,49 MiB’den 18,94 MiB’ye** indi. Azalma **26,54 MiB**. Windows Çöp Kutusu veriyi koruduğu için bu değer diskte o anda boşalan alanı ölçmez.

Windows Çöp Kutusu’na gönderilen toplu paketin içindeki 2.936 özgün dosyanın tamamı orada yeniden hash’lendi. Kaynak rapor zincirinde bulunan iki Ekim belgesi bağımlılık kontrolü sonrasında adayda aynı hash’lerle geri tutuldu. Böylece adaydan kaldırılan net özgün dosya sayısı 2.934 oldu. Çöp Kutusu’nda toplu öğenin adı `recycle-payload-agwf-cleanup-20261201`. Geçici okuma bağlantısının ana projeyi hedeflediği saptandı. Junction bilgisi kaydedildi ve bağlantının kendisi adayda oluşturulmadı.

## Belgeler ve kanıtlar

- 22 Ekim ara koşumunun özgün test sayıları, hata kodları, kaynak pini ve watcher duruş gözlemleri yeni [tarihsel özete](../candidate/docs/history/2026-10-22-windows-interim-findings.md) aktarıldı.
- Kullanım rehberlerindeki dokuz çevirinin telemetri kurtarma bağlantısı kendi dilindeki başlığa bağlandı.
- 1.731 yerel Markdown bağlantısı incelendi. Temizlik kaynaklı yeni bozuk bağlantı görülmedi. Önceden var olan 139 bağlantı, çoğunlukla tarihsel çalışma çıktılarında ve kısmi kanıt kopyalarında duruyor. Konumları [bağlantı doğrulamasında](link-validation.json) listeleniyor.
- P0 ve P1.5’in plan, kabul raporu ve bağlantılı kanıt zincirindeki **306 dosya** kaynakla SHA-256 üzerinden eşleşti. Tarihsel bir `.jsonl` dosyasında satır bazlı JSON ayrıştırma sorunu vardı. Ham dosya ve diğer iki NUL ayrımlı Git yol listesi korundu. [Biçim incelemesi](format-notes.txt)

## Testler

| Sınama | Beklenen ve gözlenen sonuç | Kanıt |
| --- | --- | --- |
| Çekirdek test takımı | Başlangıçta ve temizlikten sonra 343/343 geçti. İki çalışmada da aynı sayıda test keşfedildi. | [Başlangıç](baseline-core.log) · [Son](final-core.log) |
| Depo araçları | Başlangıçta ve temizlikten sonra 125/125 geçti. | [Başlangıç](baseline-tooling.log) · [Son](final-tooling.log) |
| Tekrar üretilebilir derleme | İki bağımsız build aynı manifest ve ZIP SHA-256 değerini üretti. Manifest, bu çalışma öncesinde yayımlanmış yerel paketle de eşleşti. | [Build kaydı](build-and-install.json) |
| Yalıtılmış kurulum ve pasif kontrol | Kurulum iş akışını başlatmadı. Aday komut satırı doğru manifesti ve bağımlılıkları doğruladı. | [Kurulum](install.json) · [Pasif kontrol](validate-install.json) |
| Yalıtılmış watcher | Gerçek Codex kota makbuzuyla `CONTINUE`, sağlıklı örnek ve doğrulanmış canlı süreç. Duruşta `absent` ve `explicit_stop`. | [Başlangıç](isolated-watcher-start.json) · [Doğrulanmış çıkış](isolated-watcher-final.json) |
| Checkpoint geri yükleme | Dosya ve silme kaydı doğru geri yüklendi. Değiştirilmiş checkpoint reddedildi. Ayrıca çekirdek test takımı kapsamındaydı. | [Hedefli test](targeted-checkpoint-restore.log) |
| Git ve Markdown | Yerel Git nesne bağlantıları ve CRLF satır sonunu hesaba katan diff kontrolü geçti. Dokuz çeviri bağlantısı düzeldi. Yeni bozuk bağlantı sıfır. | [Git sonucu](candidate-git-fsck.log) · [Bağlantılar](link-validation.json) |

Aday manifestinin tam SHA-256 değeri `d2eed106e91524d418d03ccef8ed8b0ddc697943b93a102288a3d4a6cf181917`. Çekirdek koşumlarında Python bazı süreç nesneleri için `ResourceWarning` yazdı. Uyarıdaki PID’ler koşumların sonunda kontrol edildi ve hiçbiri çalışmıyordu. [Süreç doğrulaması](watcher-warning-pids.json)

## Koruma kontrolleri

- Ana projede ilk envanterde bulunan dosyaların içeriği eşleşti. Başka bir çalışmanın eklediği üç araştırma dosyası ayrıca raporlandı. Git `HEAD`, index, yapılandırma, stash ve worktree kayıtları eşleşti. Codex’in `refs/codex/turn-diffs/` kayıtları ve bunlara ait nesnelerde eşzamanlı hareket görüldü.
- P1.5 için işlem kapsamı salt okunur Git ve envanter sorgularıydı. İlk P1.5 hash taraması bir günlük yazımıyla çakıştı. Gözlenen `HEAD` ve Git durum çıktıları eşleşti. P1.5’in tüm canlı günlükleri için sabit bir başlangıç hash’i bulunmuyor.
- Kurulu seçici ve AGWF sürüm deposu için işlem öncesi ve sonrası bütün dosya envanterleri eşleşti. Kurulum sınaması yalnız adayın yanındaki özel test dizinine yazdı.
- GitHub sorgusu veya işlemi yapılmadı. Aday kopyanın Git remote’u boş. Canlı masaüstü otomatik Goal devamı ve pilot kapsamı bu yerel temizlik çalışmasından ayrı.

## Kanıt dosyaları

- [Öğe bazında karar listesi](per-path-review.csv) ve [ayrıntılı envanter](per-path-review.json)
- [Çöp Kutusu makbuzu](recycle-receipt.json) ve [makbuz yolundan alınan içerik hash’leri](recycle-payload-confirmed.json)
- [Taşınan içeriğin eşlemesi](content-moves.json) ve [çeviri bağlantısı düzeltmeleri](translation-link-fixes.json)
- [Kabul denetimi](completion-audit.json), [Git metadata envanteri](git-metadata-review.json) ve [kaynak koruma farkları](git-observed-changes.json)

