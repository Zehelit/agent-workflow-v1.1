# Superpowers

[2 Aralık 2026 kaynak incelemesi](RONTGEN-2026-12-02.md)

İlk kaynak incelemesi

Superpowers geliştirme yöntemini skill’ler üzerinden uygular. İncelenen `subagent-driven-development` akışı yeni bağlamlı bir uygulayıcıya iş verir ve çıktı için kapsam ve kod kalitesi incelemesi tarif eder. Bu akış eşzamanlı birden fazla uygulayıcı açılmaması gerektiğini söylüyor. Ayrı `dispatching-parallel-agents` skill’i, ortak durum veya sıra bağımlılığı bulunmayan işlerin paralel devrini tarif ediyor. Rolün gerektirdiği muhakemeye göre model seçimi de açıkça ele alınıyor. [Uygulama ve inceleme akışı](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/SKILL.md), [paralel görev devri](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/dispatching-parallel-agents/SKILL.md)

**AGWF ile karşılaştırma.** İkisi de temiz bağlamla kısa görev devri, ana ajan değerlendirmesi ve bağımsız incelemeye elverişli. Öncelikli sorular, hangi işlerin ana ajanda kaldığı, bir teslim için kaç uygulayıcı ve reviewer turu açıldığı ve iş başına model seçiminin yeniden çalışmayı nasıl etkilediği.
