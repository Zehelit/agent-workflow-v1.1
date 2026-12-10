# Orca — İnceleme, araştırma ve raporlama planı

2 Aralık 2026 · [İlk kaynak röntgeni](RONTGEN-2026-12-02.md) · [Ortak kanıt ve raporlama protokolü](../INCELEME-PROTOKOLU.md) · [Başlangıç commit’i](https://github.com/stablyai/orca/tree/1e933fbcf0168e02081b9d15167e82e07c3858b4)

## Araştırma soruları

- Ürün Run, Task, Dispatch, worker, terminal, worktree ve host kimliklerini hangi adımda oluşturup bağlıyor? Mevcut çalışma alanı ile yeni alt veya bağımsız worktree’nin sonuçları neler?
- Bir task tekrarlandığında yeni denemenin önceki denemeye bağı nerede tutuluyor? Eksik makbuz, gecikmiş worker ve araç istemcisi zaman aşımında güvenli karar neye dayanıyor?
- İşçi etkinlik, teslim, terminal sonu ve kaynak yok etme durumları nasıl ayrışıyor? Aynı işçi bir sonraki işi ne zaman alabilir?
- Paralel worker-start hangi yüzeylerde gerçekten eşzamanlı? Uzak runtime yerleşimi, eşleşen depo ve doğru host seçimi görünür şekilde nasıl doğrulanıyor?
- Tamamlanma mesajı, posta kutusu FIFO/tüketim, kabul kapısı ve retry devre kesicisinin kendi kanıtları neler?

## Kaynak inceleme rotası

1. Run/Task/Dispatch kimliklerini komut yüzeyi ve koordinatör akışından çıkar. Bir işin hem terminal hem native sohbet yolunu varsa yan yana çiz. [skill-guides/orchestration.md](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/skill-guides/orchestration.md) · [skill-guides/orchestration/references/coordinator-loop.md](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/skill-guides/orchestration/references/coordinator-loop.md) · [src/cli/orchestration/workers/worker-launch-handler.ts](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/src/cli/orchestration/workers/worker-launch-handler.ts)
2. Yerleşim ve makbuzu incele. Yerel ağaca yazmanın nerede gerçekleştiğini ve uzak işin hangi yanıta bağlandığını ayrı anlat. [skill-guides/orchestration/references/placement-and-remote.md](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/skill-guides/orchestration/references/placement-and-remote.md) · [skill-guides/orchestration/references/parallel-start.md](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/skill-guides/orchestration/references/parallel-start.md) · [src/cli/orchestration/dispatches/dispatch-handlers.ts](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/src/cli/orchestration/dispatches/dispatch-handlers.ts)
3. Mesaj ve gate akışını üstten alta izle. Bekleme, FIFO okuma ve tekrar okuma işlemlerinin state değişikliklerini tabloya dök. [skill-guides/orchestration/references/messaging-and-gates.md](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/skill-guides/orchestration/references/messaging-and-gates.md) · [src/cli/orchestration/messages/message-check-handler.ts](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/src/cli/orchestration/messages/message-check-handler.ts)
4. Belirsiz başlatma, geç makbuz, yeniden deneme ve process teardown için test ve rehberden state geçişleri çıkar. [src/cli/orchestration/workers/worker-start-timeout.test.ts](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/src/cli/orchestration/workers/worker-start-timeout.test.ts) · [skill-guides/orchestration/references/recovery-and-cleanup.md](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/skill-guides/orchestration/references/recovery-and-cleanup.md) · [skill-guides/orchestration/references/worker-teardown.md](https://github.com/stablyai/orca/blob/1e933fbcf0168e02081b9d15167e82e07c3858b4/skill-guides/orchestration/references/worker-teardown.md)

## Deney sırası

Geçici Git reposu ve ayrı Orca runtime profili kullan. İşçi A ve B kendi proje işaretlerini yazsın. İşçi C A/B çıktısının hash’lerini doğrulasın. Yalıtılmış sahte sağlayıcıyla hata senaryoları kurulacak. Varsa yalnız deneye ait ikinci local/remote runtime eklenir. Hedef ve bağlı repo kimliği komuttan önce kaydedilir.

| Kimlik | İşlem ve kontrol kolu | Toplanacak kanıt ve kabul ölçütü |
|---|---|---|
| ORC-01 | Mevcut worktree, yeni alt ve yeni bağımsız worktree ile birer kısa iş başlat. | Üç yerleşim makbuzu, gerçek cwd, Git branch, işaret dosyası ve terminal/oturum kimliği. |
| ORC-02 | A/B başlangıçlarını ayrı makbuzlarla eşzamanlı gönder, bağımlı C’yi teslimler gelince başlat. | Zaman örtüşmesi, makbuz başına kimlik ve bağımlı işin gerçekten iki çıktıdan sonra başlaması. |
| ORC-03 | İki mesaj gönder. Durum bakışı, salt peek ve tüketen check yollarını ayrı dene. | Mesaj sırası ve kimlikleri, okunma geçişleri, yeniden okuma ve duplicate teslimden korunma. |
| ORC-04 | Başlama cevabını kes ve işçinin sonradan görüldüğü senaryoyu kur. | Belirsiz makbuz, canlı işçi gözlemi, yeniden açılmayan fiziksel işlem ve ilgili toparlanma komutu. |
| ORC-05 | Bir görevi kontrollü başarısız kılıp deneme zincirini dolana dek test fikstürüyle sürdür. | Aynı Task, farklı Dispatch kimlikleri, önceki başarısız deneme bağı ve devre kesicinin yeni denemeye etkisi. |
| ORC-06 | Bir işçi `worker_done` versin, terminali kalmaya devam etsin. Diğeri sonuç vermeden çıksın. | Task sonucu, Dispatch settle, oturum bitişi ve fiziksel kapanış ayrı ayrı kaydedilmeli. |
| ORC-07 | Uzak runtime’da hazır repo ile yanlış hedef eşleşmesi kollarını dene. | Yanıt veren host, kayıtlı repo/worktree ve bloke olan yol. Canlı ikinci runtime yoksa yerleşim sözleşmesi açık kalır. |
| ORC-08 | Teslimi bağımsız testle doğrula, sonra sağlayıcı ve Orca kayıtlarını eşleştir. | Orca makbuzu, doğrulama sonucu ve varsa native oturum kullanım kaydı. Kapsamı bağlanamayan token satırları işaretlenmeli. |

## Raporlama ve kabul

Kapanışta kimlik diyagramı, üç yerleşim yolunun kanıtı, paralel başlangıç zaman çizelgesi, posta kutusu ve teslim geçişleri, toparlanma/devre kesici ve kalan kaynak tablosu yer alacak. Aynı görevin retry denemeleri birbirinden ayrılacak. Desteklenen ürün yüzeyi, terminal ve uzak runtime sonuçları ayrı kanıt düzeyinde yazılacak.
