# Open GSD Core

İlk kaynak incelemesi

`execute-phase` planları bağımlılıklara göre dalgalar halinde işler. Orkestratör yürütmeyi uzman alt ajanlara verir. Yürütme yolu hosta bağlıdır. Örneğin Codex dalında, oturum sona erdiğinde planın `SUMMARY` belgesi ve ilgili commit’ler de kontrol edilir. Depo 29 Kasım’da aktifti. Daha yüksek yıldızlı `gsd-build/get-shit-done` ayrı ve arşivlenmiş bir depo. [Faz yürütme akışı](https://github.com/open-gsd/gsd-core/blob/ad8d607f5fdeb83dda4332e007152000d87b90f1/gsd-core/workflows/execute-phase.md), [GSD arşivi](https://github.com/gsd-build/get-shit-done)

**AGWF ile karşılaştırma.** Dosyadan yeniden oluşturulan görev bağlamı, kabul edilmiş bağımlılıklar ve sonuç kanıtı yakın karşılaştırma noktaları. Ayrıntılı incelemede faz başına açılan oturum sayısı, plan belgesi boyutu, eşzamanlı dalga koşulları ve eksik tamamlanma sinyalinde ek tur sayısı izlenecek.
