# Orca

[2 Aralık 2026 kaynak incelemesi](RONTGEN-2026-12-02.md)

İlk kaynak incelemesi

Stably AI’ın Orca’sı farklı sağlayıcıların ajanlarını ortak bir ortamda çalıştırıyor. Orkestrasyon rehberi mevcut çalışma alanı, yeni alt worktree ve yeni bağımsız worktree ile görev devrini tarif ediyor. `dispatch_id` üzerinden mesajlaşma, `worker_done` ile sonuç bildirme ve işçi durumu belirsizleştiğinde inceleme adımları var. [Depo](https://github.com/stablyai/orca/tree/e5ee3b575033b32075e156ffd0fff9907d231b40), [Orca orkestrasyon rehberi](https://github.com/stablyai/orca/blob/e5ee3b575033b32075e156ffd0fff9907d231b40/skill-guides/orchestration.md)

**AGWF ile karşılaştırma.** AGWF’nin dosya sahipliği ve native alt oturumları ile Orca’nın çalışma alanı ayrımı ve işçi mesajlaşması karşılaştırılacak. Farklı görevlerin paralel bölünmesi ile aynı görevin birden fazla ajana yarış için verilmesi, farklı tüketim ve çıktı profillerine sahip senaryolar olarak ölçülmeli.
