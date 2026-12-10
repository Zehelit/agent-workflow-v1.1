# J07 eşdeğer görev token karşılaştırması

**2 Aralık 2026 güncellemesi.** İki AGWF koşumu da tamamlandı. [Dört koşumun karşılaştırması ve bulgular](SONUC-2026-12-02.md) · [Birleştirilmiş ölçüm kaydı](j07-dort-kol-2026-12-02.json)

[Aşama bazında token tüketimi ve verimlilik değerlendirmesi](TOKEN-MALIYETI-2026-12-02.md)

[Ara mesajların olay sırası ve tekrar koşumu durumu](ARA-MESAJ-INCELEMESI-2026-12-02.md)

29 Kasım 2026 · **Kısmi sonuç** · İki doğrudan Codex referansı tamamlandı

Aynı kargo fiyatı görevi, aynı dosya iskeletleri ve harici yedi kabul testiyle yürütüldü. Her iki referansta `gpt-6.2-sol` ve `medium` kullanıldığı `turn_context` kayıtlarından doğrulandı. Tek ajan ve iki native alt ajan koşumunun çıktıları yedi testin tamamını geçti. AGWF kolları için gerçek çalışma henüz başlatılmadı. [Token kanıtı](codex-goalsuz-referans-2026-11-29.json) · [Ortak görev ve kabul testleri](fixture.py)

| Koşum | Alt oturum | Ham girdi | Önbellekli girdi | Önbellek dışı girdi | Çıktı | Önbellek dışı girdi + çıktı | Ham toplam | Süre | Kabul |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Codex tek ajan | 0 | 22.620 | 0 | 22.620 | 636 | **23.256** | 23.256 | 16,16 sn | 7/7 |
| Codex iki alt ajan | 2 | 159.699 | 112.000 | 47.699 | 1.732 | **49.431** | 161.431 | 33,66 sn | 7/7 |
| AGWF tek ajan | — | — | — | — | — | — | — | — | Bekliyor |
| AGWF iki alt ajan | — | — | — | — | — | — | — | — | Bekliyor |

Doğrudan Codex’te iki alt ajanlı koşum, bu görevde **26.175 ek önbellek dışı girdi ve çıktı tokenı** kullandı, yaklaşık **2,13 kat**. Artışın 24.100 tokenı iki çocuğa, 2.075 tokenı ekipli ana oturumun tekli ana oturuma göre farkına ait. `validation` ve `pricing` çocukları ayrı modüller için açıldı. İki oturum yaklaşık 8,8 saniye örtüştü. Ham toplamın yüksekliği kısmen 112.000 önbellekli girdiyi içeriyor. Bu tek örnekten abonelik kotası, fiyat veya genel hız katsayısı çıkarılamaz. [Yanıt ve oturum düzeyindeki kanıt](codex-goalsuz-referans-2026-11-29.json)

## Koşum sözleşmesi

- Windows Codex Desktop paketinin App Server’ı `0.171.0-alpha.13.2` ve aynı ChatGPT hesabı kullanıldı. Her referans yeni ve Goal’süz bir oturumda başladı. İki alt ajan aynı model ve effort ile temiz bağlam kullandı. Ana görevin fiyatlandırma ve girdi kuralları iki modele aynı şekilde verildi.
- İlk denemede masaüstü çalışma alanı servisinin erişim hatası nedeniyle araçlar teslim dosyalarına yazamadı. Sonraki iki koşum aynı üç modülü yapılandırılmış yanıtla verdi. Çalıştırıcı yalnız bu üç dosyayı yazdı ve aynı bağımsız testleri uyguladı. Önceki başarısız koşumlar tablodaki karşılaştırma aralığına alınmadı.
- Tokenlar tamamlanan tek görev turunun native `token_usage_record.usage` kayıtlarından çıkarıldı. Alt oturumlar ana tur kimliğiyle bağlandı. Resmî muhasebe kaydındaki önbellekli girdi ham girdinin alt kümesi. Watcher beklemesi, teknik ön kontroller ve dış test işlemi token tablosuna dahil edilmedi. [Çalıştırıcı](run_reference.py) · [Ölçüm çıkarıcısı](read_tokens.py)
- Aynı kaynak klasörden 44 dosyalı AGWF paketi hazırlandı. Aday manifesti `0aef27983b08696fb75e287728d2599094fbc6bcfdb164700044999e5ed23855`. İzole preflight manifesti ve bağımlılıkları doğruladı, çalışma `inactive` kaldı. İlk `task` komutu `COMMAND_CONSTRAINT`, `activate first`, çıkış `2` döndürdü. Güncel çekirdek gerçek alt ajan ataması için etkin native Goal gözlemi istiyor. AGWF’nin işletim talimatı native Goal oluşturmayı açık izne bağlıyor. [Workflow kapısı](../../../../skills/agent-workflow-v1-1/scripts/workflow.py#L1126) · [Başlangıç talimatı](../../../../skills/agent-workflow-v1-1/SKILL.md#required-startup-on-explicit-invocation)

J07’nin dört hücreli sonucu, eşleştirilmiş Goal kipinde iki AGWF çalışması ve bunlara karşılık gelen doğrudan Codex ölçümleriyle tamamlanabilir. Bu dosyadaki Goal’süz referanslar, doğrudan Codex’te tek ve iki alt ajan farkını gösteriyor. AGWF’nin ek etkisi henüz ölçülmedi.
