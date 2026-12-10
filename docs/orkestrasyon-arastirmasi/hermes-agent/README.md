# Hermes Agent

[2 Aralık 2026 kaynak incelemesi](RONTGEN-2026-12-02.md)

İlk kaynak incelemesi · GitHub yıldız taraması · Son varsayılan dal commit’i 29 Kasım 2026

`delegate_task` temiz bağlamlı, ayrı terminal oturumlu çocuklar açıyor. Toplu yürütme paralel çalışabiliyor. Uygun arka plan oturumunda varsayılan olarak sonuçları birleştirip ana ajana toplu teslim ediyor. Bağımsız teslim etkinse biten görevler veya gruplar ana ajanı ayrı ayrı uyandırabiliyor. Çocukların tur sınırı yapılandırılıyor ve sınırda kesilen sonuç kısmi olarak işaretleniyor. [Delegasyon ve tamamlanma sözleşmesi](https://github.com/NousResearch/hermes-agent/blob/38aee037f613836bcfbf51dcd597aac24eaa29d3/website/docs/user-guide/features/delegation.md)

**AGWF ile karşılaştırma.** Aynı çocuklar ve aynı paralel iş yüküyle, sonuçları tek mesajda toplamanın ana ajan tur sayısı ve entegrasyon süresine etkisi incelenecek. Çocukların model işi ile sonuç bildiriminin ana ajanda tetiklediği iş ayrı ölçülebilir.
