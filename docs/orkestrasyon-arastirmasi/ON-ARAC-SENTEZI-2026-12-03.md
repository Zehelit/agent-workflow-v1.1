# On orkestrasyon aracının deney sentezi

3 Aralık 2026 · Sabit kaynak revizyonları, yerel ürün deneyleri ve canlı sağlayıcı gözlemleri

**5 Aralık 2026 model kapsamı.** GPT-6.1 Sol koşumları sentezden çıkarıldı. Geçerli canlı kanıtlar [yürütme dizininde](YURUTME-2026-12-03.md#sıralı-canlı-inceleme).

**Üç karar ölçütü öne çıktı.** Ürün kabulü native model tamamlanmasından ayrı izlenmeli. Küçük ve benzer işleri paketlerken tekrar dispatch ve review çağrıları somut biçimde düşebiliyor. Araç veya işçi çıktısını kısaltmak, kritik orta bilgiyi ancak doğru geri okuma yolu korunursa güvenle destekliyor. On aracın mimari ve kaynak kapsamı ortak matriste, burada verilen her sayının görev ve sürüm sınırı kendi raporunda. [Teknik matris](TEKNIK-MATRIS-2026-12-03.md) · [Sıralı yürütme ve raporlar](YURUTME-2026-12-03.md#sıralı-canlı-inceleme)

## Karşılaştırma eksenleri ve kullanılabilir emsaller

| Eksen | Desteklenen bulgu | Karar ve kanıt sınırı |
|---|---|---|
| Ajan ayırma ve bağımlılık | Oh My Codex ve Orca `gpt-6.2-sol / xhigh` ile ayrı worktree'lerde iki işçinin sonuçlarını teslim etti. Orca iki teslimden sonra bağımlı işi `ready` yaptı. Codex++'ta eş iş çiftinin native turları yalnız iki slotta örtüştü. | Native tur, izin incelemesi ve ürün makbuzu ayrı gözlenir. [Oh My Codex](oh-my-codex/CANLI-INCELEME-2026-12-03.md) · [Orca](orca/CANLI-INCELEME-2026-12-03.md) · [Codex++](codex-plus-plus/CANLI-INCELEME-2026-12-03.md) |
| Bağlam aktarımı | Native Codex tam fork kolda geçmiş işareti taşıdı. Context Mode iki büyük log çiftinde yerel araç çıktı temsilini yaklaşık %80 küçülttü. Hermes kısa tesliminde ortadaki işaret dosya üzerinden geri alındı. | Fork, araç stdout, child teslimi ve tekrar okuma dört ayrı maliyet. Aynı sağlayıcı, iş ve izinle test et. [Codex](openai-codex/CANLI-INCELEME-2026-12-03.md) · [Context Mode](context-mode/CANLI-INCELEME-2026-12-03.md) · [Hermes](hermes-agent/CANLI-INCELEME-2026-12-03.md) |
| Teslim ve yeni ana tur | Native Codex'te aynı child turunda araç çağrısı ve final ayrı model yanıtları üretti. T3 Code'da `xhigh` bloklayan teslim mevcut ana turda kaldı, ilk ana turun `QUEUED` ile kapandığı arka plan kolu ikinci ana turu açtı. | Wake ve ürün makbuzu native tur kimliğine bağlanır. [Codex](openai-codex/CANLI-INCELEME-2026-12-03.md) · [T3 Code](t3code/CANLI-INCELEME-2026-12-03.md) |
| Tamamlanma ve dosya güveni | Oh My Codex'in commit ve dosya kanıtı denetimleri kaynak ile sınandı. Rerun kontrollü geç akış hatasında `done` gösterdi ve aynı dosyada son yazan kazandı. Superpowers Git helper ilişkisiz bir commit aralığını kabul edebildi. | Doğru işçi ve dosya kimliği, bağımsız kabul, terminal makbuzu ve kapsamı doğrulanmış diff ayrı katmanlar. [Oh My Codex](oh-my-codex/CANLI-INCELEME-2026-12-03.md) · [Orca](orca/CANLI-INCELEME-2026-12-03.md) · [Rerun](rerun/CANLI-INCELEME-2026-12-03.md) · [Superpowers](superpowers/CANLI-INCELEME-2026-12-03.md) |
| Kesinti ve tekrar | Orca'nın Windows fikstüründe 881 ms'de giden Enter, SQLite yeniden açıldıktan sonra tekrar yazılmadı. Herdr gerçek Codex konuşmasını kaydedilmiş kimlikle sürdürdü. Codex++'ta çıktı borusunu devralan alt süreç teslimi geciktirdi. | Süreç, terminal, task ve native konuşma farklı ömürlere sahip. Kayıp makbuz sonrasında yeni dispatch’den önce önceki çalışmayı uzlaştır. [Herdr](herdr/CANLI-INCELEME-2026-12-03.md) · [Orca](orca/RONTGEN-SONUC-2026-12-03.md#windows-mailbox-çökme-sınırının-yeniden-testi) · [Codex++](codex-plus-plus/CANLI-INCELEME-2026-12-03.md#windows-alt-sürecinde-çıktı-borusu-kontrolü) |
| Aynı biçimde bölünebilen işler | Superpowers’ın gerçek model çiftinde paketleme 19→7 yanıt, 77,031→47,579 sn, her iki kolda 24/24 dış kabul. | Ortak sözleşmeye sahip birkaç küçük işte paketleme adaydır. Heterojen iş, bağımsız hata yakalama oranı ve harcama tekrarı açık. [Canlı paketleme](superpowers/CANLI-INCELEME-2026-12-03.md) |

## Kullanım ölçümünde ortak sınırlar

- Codex [E00 pilotunda](openai-codex/E00-OLCUM-PILOTU-2026-12-03.md) tamamlanmış yanıtlar native ve App Server sayaçlarıyla mutabık. İptal edilen child’ın kullanım alanı eksik kalabiliyor. `response_id` tekilleştirmesi ve `thread_id` ile ölçülen tur bağı gerekli.
- Codex++ ve T3 Code, dış agent'ı komut veya ayrı provider thread olarak çalıştırıyor. Yerel parent toplamı ek çalışmaları kendiliğinden içermiyor. Orca'nın kendi terminal teslimine kadar ayrı gözlemi ve Oh My Codex'in kümülatif session sayacı da aynı ayrımı gerektiriyor.
- Hermes’in gerçek sağlayıcı koşumunda ana CLI 6.489 ham token gösterdi. İki alt oturum eklendiğinde üç oturum toplamı 8.791 ham token oldu. OpenAI Codex’in geç iptal deneyinde iptal öncesindeki tamamlanmış yanıtın 21.486 tokenı iki yüzeyde korundu. Erken iptalde kullanım kaydı bulunmadı. [Hermes oturum muhasebesi](hermes-agent/CANLI-INCELEME-2026-12-03.md#hermes-ana-ajanı-ve-iki-alt-ajanla-gerçek-sağlayıcı-koşumu) · [Codex iptal sınırı](openai-codex/CANLI-INCELEME-2026-12-03.md#xhigh-ile-erken-ve-geç-iptal)
- Cache, koşum sırası, model kataloğu, host ve etkili effort farkı canlı örneklerin mekanizma atfını sınırlar. Ham girdi, cached girdi, çıktı, gerçek süre ve bağımsız kabul birlikte okunmalı. Ayrı sağlayıcı, farklı istemci veya sentetik endpoint sayıları ortak maliyet sıralamasına girmez.

## Son karşılaştırmaya taşınan hipotezler

1. J07’nin dört kolunda tek ajan ve ekip farkı, workflow katmanının kendi hazırlık, dispatch, bekleme, kabul ve tekrar aşamalarına ayrılabilir. Hem aynı işin dış kabulü hem aynı revizyonun fiilen çalıştığı kanıtlanmalı.
2. Açık görevlendirme, tam geçmiş devri ve alt ajan mesajı farklı koşullardır. Bir sonraki native parent isteği her teslim olayına bire bir denk gelmeyebilir. Doğal davranıştan sonra brief, ara mesaj ve toplu teslim ayrı ayrı değiştirilmeli.
3. Git commit, işçi kimliği ve bir terminal durumunun varlığı dış kabulün yerine geçmez. Aynı sonuç kalitesinde maliyeti düşürmek için bağımsız kabul değişmeden tutulmalı.
4. Benzer işleri gruplamak, her küçük parçaya bir işçi ve bir reviewer açmaktan daha az tur üretebilir. Sonuç kabulü aynı kaldığı sürece bu hipotez, bağımsız işe bölme ve review kapsamıyla birlikte test edilebilir.

Sağlayıcı erişimi, yerel test hataları ve geçerli model tekrarları [araç raporlarında](YURUTME-2026-12-03.md#sıralı-canlı-inceleme) izleniyor.
