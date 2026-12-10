# Oh My Codex — İnceleme, araştırma ve raporlama planı

2 Aralık 2026 · [İlk kaynak röntgeni](RONTGEN-2026-12-02.md) · [Ortak kanıt ve raporlama protokolü](../INCELEME-PROTOKOLU.md) · [Başlangıç commit’i](https://github.com/Yeachan-Heo/oh-my-codex/tree/8fb138daeae8d3dc4d3314988eadd18cf3f8372b)

## Araştırma soruları

- `omx team` hangi kullanıcı girdisini ekip başlatma onayı kabul ediyor? Onaylı PRD, test spec, sidecar ve gömülü DAG’dan hangisi hangi sırada okunuyor? Geçersiz veya alakasız bir planın sessizce kullanılıp kullanılmadığı ortaya çıkarılacak.
- Açılışta istenen, yararlı, ayrılan ve gerçekten çalışan işçi sayıları nerede ayrışıyor? Doğrulama için ayrılan işçi ve kullanıcı tarafından açıkça verilen N bu hesabı nasıl etkiliyor?
- Bağımlılık ve iş sahipliği dosya durumuna nasıl yazılıyor? İşçi panede görünse bile henüz teslim almamış bir görevi kimin yeniden alabileceği izlenecek.
- Yerel süreç, CLI oturumu, tmux pane’i, görev ve state içindeki işçi kimliği nasıl bağlanıyor? Windows, WSL ve başka backend için ayrı destek kanıtı toplanacak.
- Bir işçinin tamamlanması, kabul kanıtı ve ekip kapanışı hangi koşullarda ayrışıyor? İşçinin çıktısı ile `omx session usage` kaydı bağlanabiliyor mu?

## Kaynak inceleme rotası

1. `omx team` girişinde argümanlar, onay araması ve eski metin yolunu çıkar. PRD ve test-spec eşleşmesini bir karar tablosuna yerleştir. [src/cli/team.ts](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/cli/team.ts) · [docs/contracts/repo-aware-team-dag-decomposition.md](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/docs/contracts/repo-aware-team-dag-decomposition.md)
2. DAG ayrıştırıcısı, kullanılabilir işçi hesabı, doğrulayıcı rezervi ve bağımlılık sırasını takip et. Her dalı örnek dosya adı, beklenen `decomposition_source` ve test adıyla bağla. [src/team/repo-aware-decomposition.ts](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/team/repo-aware-decomposition.ts) · [src/team/__tests__/repo-aware-decomposition.test.ts](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/team/__tests__/repo-aware-decomposition.test.ts)
3. Runtime ve durum dosyaları üzerinden claim, lease, gönderim, posta kutusu, toparlanma ve kapanışa uzanan çağrı haritasını çıkar. Kaybolan makbuz ve yanlış sahiplikte hangi işlemlerin güvenle tekrarlanabildiğini belgeye bağla. [src/team/runtime.ts](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/team/runtime.ts) · [src/team/state/dispatch.ts](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/team/state/dispatch.ts) · [src/team/state/dispatch-recovery.ts](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/team/state/dispatch-recovery.ts) · [docs/contracts/team-delivery-state-contract.md](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/docs/contracts/team-delivery-state-contract.md)
4. Oturum sayaçlarının son snapshot’ı nasıl seçtiğini ve yansıtılmış günlükleri nasıl ayıkladığını kaynak ve testten çıkar. Alt oturum bağlantısının hangi kanıtla kurulacağını işaretle. [src/cli/session-usage.ts](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/cli/session-usage.ts) · [src/cli/__tests__/session-usage.test.ts](https://github.com/Yeachan-Heo/oh-my-codex/blob/8fb138daeae8d3dc4d3314988eadd18cf3f8372b/src/cli/__tests__/session-usage.test.ts)

## Deney sırası

İki yalıtılmış çalışma kopyasında A ve B bağımsız modülleri, bunları birleştiren C ve salt okunur V doğrulaması olacak. A ile B farklı dosyalara yazar. C kabul edilmeden V kapanmaz. Her iş kısa PID/oturum ve görev kimliği döndürür. Önce repo testleri ve sahte başlatıcı, sonra desteklenen ortamda gerçek ürün yüzeyi kullanılır. CLI sürümü, tmux/WSL varlığı ve Windows yol dönüşümü koşum kaydına yazılır.

| Kimlik | İşlem ve kontrol kolu | Toplanacak kanıt ve kabul ölçütü |
|---|---|---|
| OMX-01 | Aynı onaylı PRD/test-spec’e bir geçerli sidecar ve bir eski sidecar koy. Onaylı çağrı ile serbest metin çağrısını ayrı temiz kopyada çalıştır. | Seçilen plan dosyasını, DAG kaynağını, seçilmeyen artefaktı ve işlem çağrısını kaydet. Onaysız çağrı eski sidecar’ı almamalı. |
| OMX-02 | A/B→C→V grafiğinde 1, 2 ve gereğinden fazla işçi iste. Varsayılan ve açık işçi sayısını ayır. | Kullanılabilir iş, seçilen işçi sayısı, terminal işlemleri ve doğrulayıcı rezervinin aynı tabloda ilişkisi kurulmalı. C’nin iki öncül bitmeden başlamadığı zaman kaydından görülmeli. |
| OMX-03 | A ve B için farklı çalışma dizinleri iste, her işçiye bir işaret dosyası yazdır. | Gerçek çalışma dizini, worktree kimliği, Git status ve süreç kimliği. İzolasyon varsa yanlış dizinde işaret oluşmamalı. |
| OMX-04 | İlk işçi hazır olmadan görev gönder, ardından aynı teslimin makbuzunu gözlemle. Sahte başlatıcıyla makbuz cevabını kes. | Gönderim öncesi ve sonrası state, teslim makbuzu ve deneme kimliği. Belirsizlikte ikinci fiziksel işçi oluşup oluşmadığı kanıtlanmalı. |
| OMX-05 | Bir işçinin lease’i geçsin veya kontrollü durdurulsun, diğer çalışmaya devam etsin. | Lease, claim, işçi/iş kimliği ve kapanış sırası. Sağ kalan işçi ve kabul edilmiş çıktı korunmalı. |
| OMX-06 | İşçi başarı bildirsin fakat çıktı kabul testi kasıtlı olarak bir kez başarısız olsun. | İşçi bitişi, doğrulama hatası, varsa yeniden atama ve ekip kapanışı ayrı durumlar olarak görülmeli. |
| OMX-07 | Aynı oturum günlüğünü canlı ve arşiv kopyasına koy, eski ve yeni kümülatif sayaç ekle. Ardından gerçek iki işçi kaydı varsa eşleştir. | Kopya bir kez sayılmalı ve son geçerli sayaç seçilmeli. Lider ve işçilerin toplamı için eşleştirilemeyen oturumlar ayrıca sayılmalı. |
| OMX-08 | Normal bitiş, tek işçi iptali ve ekip kapanışını ayrı izole çalışmada uygula. | Kalan süreç, pane, state ve worktree envanterini al. Hangi kapanışın hangisini koruduğu açıkça raporlanmalı. |

## Raporlama ve kabul

Teslimde onay/plan seçimi karar tablosu, gerçek takım yerleşimini gösteren süreç diyagramı, işçi sayısı ve bağımlılık zaman çizelgesi, makbuz/lease toparlanma tablosu ve oturum sayaç mutabakatı bulunacak. Her çalıştırma yolunda desteklenen platform ve komut ile makbuzun kanıt düzeyi yazılacak. `omx team status` ile tamamlanmış bağımsız test sonuçları eşleştirilecek. Kapanış için sekiz senaryonun her birinde revizyon, sonuç ve kanıt durumu bulunmalı. Plan kaynakları CLI ve runtime test zinciriyle eşleşmeli.
