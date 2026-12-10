# Context Mode

[2 Aralık 2026 kaynak incelemesi](RONTGEN-2026-12-02.md)

Kota odaklı karşılaştırma · GitHub yıldız taraması · Son varsayılan dal commit’i 29 Kasım 2026

Context Mode büyük araç çıktısını indeksleyip modele daha küçük bir sonuç verebiliyor. Kaynak, Codex dahil host bağlayıcılarını ve tam çıktının yerel arama ile tekrar bulunabildiğini belgeliyor. Depodaki çevrimdışı replay araç çıktısı baytlarını karşılaştırıyor. Token tahmini bayttan türetiliyor. Model turu, teslim başarısı ve abonelik kota farkı canlı karşılaştırma gerektiriyor. [Mimari](https://github.com/mksglu/context-mode/blob/e0335dadb1e3c53f377e8f0881569a54f92100de/docs/how-it-works.md), [benchmark ve replay yöntemi](https://github.com/mksglu/context-mode/blob/e0335dadb1e3c53f377e8f0881569a54f92100de/bench/README.md)

**AGWF ile karşılaştırma.** Ajan sayısı ve görev aynı kalırken büyük araç çıktıları farklı iki biçimde verilebilir. Ölçüm ana ve alt oturumların gerçek input tokenını, cache’i, tekrar arama sayısını ve teslim kalitesini kapsamalı.
