# Superpowers canlı paketleme ve görev incelemesi

3 Aralık 2026 · Superpowers `v7.0.2`, `22f0b46` · Codex App Server `0.173.0-alpha.4.1` · `gpt-6.2-sol / medium`

Superpowers’ın sabit `batching.md` kuralı gerçek Codex native implementer ve reviewer’larla sınandı. Üç bağımsız modül tek uygulayıcı ve bir reviewer ile ya da dosya başına ayrı birer uygulayıcı ve reviewer ile üretildi. Her iki kolda **24/24 bağımsız davranış testi** geçti. Birleştirilmiş yol **7**, ayrı yol **19** model yanıtı üretti. [Canlı model ve kabul kayıtları](kanit/live-batch-2026-12-03.json) · [Çalıştırıcı](kanit/live_batch_probe.py)

| Ölçü | Bir paket | Üç ayrı iş |
|---|---:|---:|
| Implementer + reviewer | 1 + 1 | 3 + 3 |
| Ana + child yanıtı | 5 + 2 | 13 + 6 |
| Ham girdi | 156.512 | 428.485 |
| Cache girdi | 111.360 | 381.184 |
| Çıktı | 1.097 | 1.414 |
| Cache dışı girdi + çıktı | 46.249 | 48.715 |
| Süre | 47,579 sn | 77,031 sn |
| Dış kabul | 24/24 | 24/24 |

Ölçüm yalnız görev düzeyindeki iş ve review aşamalarını içeriyor. Model çıktısı yapılandırılmış teslimle alındı ve bağımsız doğrulayıcı sınır, alt sınır ve üst sınır girdilerini her modülde yokladı. Kuralın gerçek içeriği modele verildi, tam skill yaşam döngüsü ve final branch review’u bu canlı çiftte çalıştırılmadı. Paketleme bu örnekte **12 yanıt**, **29,452 sn** ve **2.466 cache dışı girdi + çıktı** azalttı. Üç iş aynı biçimdeydi, paket kolu önce koştu ve ayrı kol daha sıcak cache gördü. Oranlar bu iki koşuma ait, farklı kapsam ve cache altında bağımsız tekrar gerekir. [Pinned paketleme kuralı](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/skills/subagent-driven-development/references/batching.md)

**Güçlü taraf**, benzer küçük işlerde bağımsız implementer/reviewer ayrımını korurken bağlam başlangıcı ve teslim sayısını azaltması. **Kapsam sınırı**, bu başarılı iki kol kör reviewer’ın kusuru yakalama oranını ölçmez. Önceki gerçek Git negatif kontrolünde `review-package` ilişkisiz ancak geçerli commit aralığını kabul etti, dirty hedef değişikliği ve untracked dosyayı dışarıda bıraktı. Bu yüzden bağımsız review’da görev dosyaları ve temiz, doğru HEAD ayrıca doğrulanmalı. [Yanlış commit karşı kontrolü](RONTGEN-SONUC-2026-12-03.md#iki-turlu-şüpheci-denetim)


## 5 Aralık 2026 paket ve Windows senkronizasyonu

Daha önce ortam hatası veren paket grubu **31/31**, Windows senkronizasyon grubu **57/57** geçti. Bu yerel seçimler paket içeriği, yeniden üretilebilir arşiv ve Git çalışma ağacı davranışını doğruladı. Canlı paketleme deneyi yukarıdaki model ve görev kapsamında kaldı. [Paket testi](kanit/tekrar-2026-12-05/zip-utc-force-local.log) · [Senkronizasyon testi](kanit/tekrar-2026-12-05/sync.log)

Claude Code 2.1.337 geçici klasörden çalıştırıldı. İzole profil oturum açılmadığını döndürdü. Kullanılabilir Claude hesabı olmadığı için modelin native worktree aracını seçtiği entegrasyon deneyi açık. [CLI hazırlığı ve oturum durumu](RONTGEN-SONUC-2026-12-03.md#claude-code-cli-erişim-kontrolü)
