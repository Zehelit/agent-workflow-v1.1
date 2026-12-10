# AGWF orkestrasyon araştırması ve aday listesi

**2 Aralık 2026 · Güncel proje turu.** [Bağımsız proje incelemeleri ve güncel aday listesi](PROJE-INCELEMELERI-2026-12-02.md)

AGWF için güncel başlangıç noktası [1 Aralık 2026 röntgeni](agwf/RONTGEN-2026-12-01.md). Aday listesi ve tarihsel karşılaştırma kayıtları aşağıda.

29 Kasım 2026 · Aday seçimi ve GitHub yıldız taraması

Araştırma, AGWF’de subagent kullanımının getirdiği ek tüketimi ve aynı kalitedeki bir sonuca daha az tüketimle ulaşılıp ulaşılamayacağını inceliyor. Bu turda güncel yerel AGWF’nin görev devri, paralellik, doğrulama ve kota mekanizmaları incelendi. Diğer projelerin klasörlerinde ilk kaynak okuması, adaylık gerekçesi ve ayrıntılı inceleme soruları bulunuyor. [AGWF röntgeni](agwf/RONTGEN.md)

AGWF’nin derin incelemesinde altı gerçek Codex alt oturumu, tarihsel kota beklemesi ve güncel kaynak testleri birlikte değerlendirildi. [AGWF orkestrasyon ve kota kanıtı](agwf/KOTA-VE-ALT-AJAN-KANITI.md)

GitHub API üzerinden `Zehelit` hesabındaki 154 yıldızlı depo tarandı. Superpowers, T3 Code ve Orca zaten aday listesinde vardı. Altı yeni proje ve iki dar kapsamlı kota karşılaştırması eklendi. Yeni seçimlerin sekizi de aktif depolarda ve varsayılan dalın son commit’i 20–29 Kasım 2026 aralığında. Her klasörde incelenen kaynaklar commit’e bağlı. [GitHub yıldız listesi](https://github.com/Zehelit?tab=stars)

## Seçilen projeler

| İnceleme sırası | Proje | İlk incelenecek mekanizma | GitHub yıldızı¹ |
|---|---|---|---:|
| 1 | [Oh My Codex](oh-my-codex/README.md) | Codex işçileri, bağımlılığa göre işçi sayısı, oturum token sayaçları | 33,9 bin |
| 2 | [Superpowers](superpowers/README.md) | Yeni bağlam, iş başına model seçimi, uygulama ve bağımsız incelemenin sırası | 329 bin |
| 3 | [Oh My Pi](oh-my-pi/README.md) | Ajan başına kullanım, istek bütçesi, rol ve effort seçimi | 40,1 bin |
| 4 | [Open GSD Core](open-gsd-core/README.md) | Dosyaya dayalı bağlam devri, bağımlılık dalgaları, yürütme ve doğrulama | 11,9 bin |
| 5 | [Oh My OpenAgent](oh-my-openagent/README.md) | Rol bazlı yönlendirme, arka plan sırası, model ve sağlayıcıya göre eşzamanlılık tavanı | 71,2 bin |
| 6 | [ECC](ecc/README.md) | Bağlam bütçesi, model seçimi ve aşamalı uzman devri | 313 bin |
| 7 | [T3 Code](t3code/README.md) | Native alt oturum, başka sağlayıcıya görev devri, arka plan işi ve iptal | 83,1 bin |
| 8 | [Orca](orca/README.md) | Aynı çalışma alanında veya ayrı worktree’de çalışan işçiler, mesajlaşma ve sonuç toplama | 144 bin |
| 9 | [Hermes Agent](hermes-agent/README.md) | Alt oturum tur sınırı ve paralel sonuçları tek mesajda veya ayrı olaylarla teslim | 267 bin |
| 10 | [DeepSeek Harness](deepseek-harness/README.md) | Yerel ve harici çocuklar, ağaç düzeyinde kapasite ve sonuç iletimi | 288 bin |
| 11 | [gstack](gstack/README.md) | Aşamalı plan incelemesi, faz başına çağrı ve harcama kaydı | 143 bin |
| 12 | [DeerFlow](deerflow/README.md) | Kodlama ve araştırmayı kapsayan hiyerarşik görev devri, alt oturum geçmişi ve checkpoint | 85,9 bin |
| 13 | [OpenAI Symphony](symphony/README.md) | Issue başına ayrı çalışma, kuyruk, eşzamanlılık, yeniden deneme ve tüketim gözlemi | 28,2 bin |

¹ GitHub API’nin 29 Kasım 2026’da döndürdüğü yuvarlanmış yıldız sayıları. Bunlar benimsenme göstergesi. Adayların sırasını AGWF’ye aktarılabilecek mekanizmalar ve kaynakların incelenebilirliği belirliyor. Etkin kodu incelemek için 64,1 bin yıldızlı arşivlenmiş GSD deposu yerine ayrı ve aktif Open GSD Core deposu seçildi. [Arşivlenen GSD deposu](https://github.com/gsd-build/get-shit-done), [Open GSD Core](https://github.com/open-gsd/gsd-core)

**Başlangıç karşılaştırması.** Aynı Codex istemcisinde ana ajan, doğrudan native subagent ve AGWF akışı ayrı koşullar olarak karşılaştırılabilir. Codex burada AGWF’nin kullandığı çalıştırma ortamıdır. Claude Code’un native subagent ayarları, farklı bir hostta tur sınırı ve bağlam denetimi için referanstır. Claude Agent Teams’in paylaşılan iş listesi ve bağımsız oturumları, proje işçilerinin birbirine mesaj attığı model için referanstır. [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents), [Claude Code subagents](https://code.claude.com/docs/en/sub-agents), [Claude Code Agent Teams](https://code.claude.com/docs/en/agent-teams)

## Kota için dar kapsamlı karşılaştırmalar

| Proje | Ölçülecek fark | GitHub yıldızı¹ |
|---|---|---:|
| [Context Mode](context-mode/README.md) | Büyük araç çıktısını indeksleme ve özetleme, modele giren gerçek token ve sonuç kalitesi | 34,6 bin |
| [mu](mu/README.md) | Rol, model ve effort kararını küçük karar modeline devretmenin kendi maliyeti ve toplam etkisi | 624 |

**Yedekler.** Herdr, terminal pane’leri üzerinden ajanlara görev gönderme ve bekleme için T3 Code ve Orca’ya ek referans. Ponytail, tek ajanla daha küçük değişikliklerin token ve kalite etkisini ölçmek için deney tasarımı kaynağı. OpenCode, Oh My OpenAgent’ın eklediği davranışları ayırt etmek için altyapı kaynağı. BMAD Method, aşamalı teslim ve dışarıdan yönetilen otonom işçi için ek örnek. Gas Town, çok sayıda ajan ve çalışma alanı arasında koordinasyon için ek örnek. LangGraph, görev grafiği tasarımı için kaynak. [Herdr ajan protokolü](https://github.com/herdrdev/herdr/blob/e8d7d9705a7a2c89cef4dd42079379f05685af87/distribution/agent-guide.md), [Ponytail benchmark](https://github.com/DietrichGebert/ponytail/blob/ebd8654c2c627f721eb8f9c0d1bd4090a29f9e10/benchmarks/README.md), [OpenCode ajanları](https://opencode.ai/docs/agents/), [BMAD işçi döngüsü](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/docs/build/autonomous-development-loops.md), [Gas Town](https://github.com/gastownhall/gastown), [LangGraph](https://github.com/langchain-ai/langgraph)

## Proje röntgenlerinin ortak soruları

1. Görevi kim böler, ajanı hangi koşulda açar ve çocuğa hangi bağlamı verir?
2. Bir işle ilgili anlık ve toplam ajan sayısı, paralellik, tur sayısı ve yeniden deneme nasıl sınırlandırılır?
3. Aynı dosyaya yazan işler, bağımlılıklar, doğrulama, iptal ve yarıda kalan iş nasıl ele alınır?
4. Ajan başına token, model ayarı, cache, geçen süre ve sonuç kalitesi nerede gözlenebilir?
5. Hangi mekanizma AGWF ile doğrudan kıyaslanabilir ve farkı ölçmek için hangi deney gerekir?
