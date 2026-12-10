# Oh My Codex

[3 Aralık 2026 deney sonuçları ve ortam sınırları](RONTGEN-SONUC-2026-12-03.md)

[2 Aralık 2026 kaynak incelemesi](RONTGEN-2026-12-02.md)

İlk kaynak incelemesi · GitHub yıldız taraması · Son varsayılan dal commit’i 26 Kasım 2026

`omx team`, Codex CLI işçilerini ayrı worktree’lerde çalıştırabiliyor. Depo, onaylı plan ve test eşleşmesi bulunan işlerde görev bağımlılıklarını grafiğe dönüştüren bir hazırlık sözleşmesi tanımlıyor. Bu yolda istenen işçi sayısı, aynı anda yürütülebilecek iş sayısına göre azaltılabiliyor. Proje macOS ve Linux üzerindeki Codex CLI yolunu öneriyor. Native Windows ve Codex App için destek düzeyi README’de sınırlı. [Çalıştırma kılavuzu](https://github.com/Yeachan-Heo/oh-my-codex/blob/cfe486210749386678b564fbd696cce2cae72ad9/README.md), [görev bağımlılığı ve işçi sayısı sözleşmesi](https://github.com/Yeachan-Heo/oh-my-codex/blob/cfe486210749386678b564fbd696cce2cae72ad9/docs/contracts/repo-aware-team-dag-decomposition.md)

`omx session usage`, yerel Codex kayıtlarından oturumun kümülatif token sayaçlarını okuyor. Cache girdisini ve muhakeme tokenlarını incelemeye yarıyor. AGWF’nin yanıt başına kayıt yönteminin yanında oturum toplamı referansı olarak değerlendirilebilir. Alt oturumların ana işe bağlanması ve 5 saatlik kota farkı ayrıca ölçülmeli. [Oturum kullanım sözleşmesi](https://github.com/Yeachan-Heo/oh-my-codex/blob/cfe486210749386678b564fbd696cce2cae72ad9/docs/session-usage.md)

**AGWF ile karşılaştırma.** Aynı Codex ailesi üzerinde işçi tahsisi, işçi başına bağlam, gerçek çağrı sayısı ve bağımlılıklar öne çıkıyor. CLI takımı ile AGWF’nin Codex App alt oturumları için ölçümler, çalıştırma ortamı eşleştirilerek yorumlanmalı.
