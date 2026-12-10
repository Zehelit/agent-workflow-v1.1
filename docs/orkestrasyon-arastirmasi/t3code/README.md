# T3 Code

[2 Aralık 2026 kaynak incelemesi](RONTGEN-2026-12-02.md)

İlk kaynak incelemesi

T3 Code’un incelenen sağlayıcı talimatı native alt ajan, yönetilen `delegate_task` ve üst seviye bağımsız thread’i ayrı işlemler olarak ele alıyor. Ayarlara bağlı olarak aynı sağlayıcıda native görev devri kullanılabiliyor. Başka sağlayıcı, istenen ek ayar, ayrı worktree veya arka plan işi için yönetilen görev devri tanımlanıyor. Talimat yönetilen işte tekrar tekrar durum sorgulamak yerine aracın bir sonraki adımını izlemeyi ve gereksiz işi iptal etmeyi istiyor. [Depo](https://github.com/pingdotgg/t3code/tree/826ca1d231e5e76087bdcdb2cd51aad66546be37), [sağlayıcı orkestrasyon talimatı](https://github.com/pingdotgg/t3code/blob/826ca1d231e5e76087bdcdb2cd51aad66546be37/packages/provider-core/src/server/orchestrationInstructions.ts)

**AGWF ile karşılaştırma.** Native ve yönetilen görev devirlerinin hangi noktada ayrıldığı, her yolun açtığı oturumlar, bağımsız çalışma alanı koşulları ve bekleme/iptal maliyeti incelenecek. Talimatta yazan davranış, gerçek çalıştırma zincirindeki ölçümden ayrı kaydedilecek.
