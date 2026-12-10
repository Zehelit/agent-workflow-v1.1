# Orkestrasyon araçları — Bağımsız proje incelemeleri

[On depo için sıralı araştırma planları](INCELEME-PLANLARI-2026-12-02.md)

2 Aralık 2026 · Bu turun kapsamı ajanların nasıl başlatıldığı, görevlerin nasıl bölündüğü, paralelliğin hangi katmanda gerçekleştiği, işin nasıl sonlandırıldığı ve kullanımın nereden izlenebildiği.

| Proje röntgeni | Katman | İncelenen mekanizma |
|---|---|---|
| [Oh My Codex](oh-my-codex/RONTGEN-2026-12-02.md) | Ekip ve iş akışı | Onaylı görev grafiği, bağımlılık ve işçi sayısı |
| [Codex++](codex-plus-plus/RONTGEN-2026-12-02.md) | Masaüstü yönetimi ve MCP iş kuyruğu | Sağlayıcı CLI’leri, profil başına kuyruk ve eşzamanlılık |
| [OpenAI Codex](openai-codex/RONTGEN-2026-12-02.md) | Native ajan çalıştırıcısı | Alt oturum, geçmiş aktarımı, mesaj ve sayaçlar |
| [Orca](orca/RONTGEN-2026-12-02.md) | Terminal ve worktree orkestrasyonu | İşçi yerleşimi, gönderim makbuzu ve toparlanma |
| [Context Mode](context-mode/RONTGEN-2026-12-02.md) | Bağlam ve araç çıktısı yönetimi | Sandbox yürütme, indeks ve geri çağırma |
| [Hermes Agent](hermes-agent/RONTGEN-2026-12-02.md) | Ajan çalıştırıcısı ve arka plan devri | Çocuk havuzu, ayrı veya toplu teslim |
| [Rerun](rerun/RONTGEN-2026-12-02.md) | Kalıcı ekip arkadaşları ve otomasyon | Geçici alt ajanlar, kalıcı ajan çağrısı ve rutin |
| [Herdr](herdr/RONTGEN-2026-12-02.md) | Ajan farkındalıklı terminal çoklayıcı | Pane, süreç durumu ve terminalden iş gönderme |
| [T3 Code](t3code/RONTGEN-2026-12-02.md) | Çok sağlayıcılı istemci ve yönetilen devir | Native, yönetilen ve bağımsız thread yolları |
| [Superpowers](superpowers/RONTGEN-2026-12-02.md) | Skill tabanlı geliştirme yöntemi | Uygulama, inceleme ve bağımsız iş devri |

Dokuz istek listesindeki deponun tamamı 2 Aralık'ta tekrar okunan 158 yıldızlı GitHub deposunda doğrulandı. Bu adlar için esas alınan Codex++ deposu `BigPizzaV3/CodexPlusPlus`, Rerun deposu `rerun-build/rerun`. İkisi ve OpenAI Codex ilk kez bağımsız aday girdisi aldı. Herdr önceki yedek konumundan ana inceleme kapsamına alındı. Superpowers mevcut aday olduğu için bu turda da kendi dosyası güncellendi. [GitHub yıldızları](https://github.com/Zehelit?tab=stars)

Her dosya sabit bir commit’e ve ilgili kaynak dosyalarına bağlı. Bulgular kaynak incelemesi düzeyinde. Her dosyanın son kısmı mekanizmayı gerçekten gözlemleyecek bir deneyi tarif ediyor. Canlı ajan çalıştırma ve token ölçümü bu turda yapılmadı.

[Önceki aday envanteri](README.md)
