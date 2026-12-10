# DeepSeek Harness

İlk kaynak incelemesi · GitHub yıldız taraması · Son varsayılan dal commit’i 28 Kasım 2026

Alt ajan sistemi, devam ettirilebilir yerel oturumları ve harici çalıştırmaları ortak bir yaşam döngüsü üzerinden yönetiyor. Ağaç düzeyindeki slot havuzu, başlangıç ve duruş aşamalarındaki çocukları ve oturumu açık ama boşta olan çocukları da hesaba katabiliyor. Model çağrısına bağlı sonuçlar ana ajana teslim edilebiliyor. Workflow veya kod üzerinden bekleyen çağıran için ayrıca sonuç alma yolu var. [Alt ajan mimarisi](https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/docs/subsystems/subagent.md), [mesajlaşma, bekleme ve kapasite araçları](https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/subagent/tool-subagent-control/README.md)

**AGWF ile karşılaştırma.** Yeni oturum ile devam eden oturumun bağlam maliyeti, hangi çocukların kapasitede sayıldığı ve sonucun ayrı ana ajan turu gerektirip gerektirmediği karşılaştırılacak.
