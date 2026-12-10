# Orkestrasyon projeleri için araştırma ve raporlama protokolü

Bu belge, on adayın kendi klasöründeki yürütme planları için ortak kanıt standardını tanımlar. Projeler dizindeki sırayla ele alınır. İncelemeyi yapan kişi bir adayın kaynak, deney ve rapor kayıtlarını gözden geçirip kapanış durumunu yazdıktan sonra sıradaki adaya geçer. Bir senaryo o adayın çalışma ortamında sağlanamıyorsa, kısıtın neyi açık bıraktığı ve kalan kanıt aynı raporda yer alır.

## Başlangıç ve kaynak zinciri

1. Başlangıç commit’ini, varsayılan dal ve son kararlı sürümle doğrula. Dal ileri gittiyse eski sabit commit’i ve çalıştırılacak revizyonu kaydet. Davranış farkı olan dosyaları listele ve varılan sonucu doğru revizyona bağla.
2. İlgili AGENTS.md, katkı belgesi, paket kilidi ve CI işini ilgili checkout’tan oku. İşletim sistemi, runtime, paket yöneticisi, CLI, sağlayıcı ve model sürümünü kaydet. Her aday için ayrı geçici çalışma kökü, fikstür ve günlük dizini kullan. Yerel ürün ayarları, kişisel sohbetler ve gerçek çalışma depoları ölçüm verisi olarak kullanılmaz.
3. Kullanıcı girişinden en alt çalıştırma noktasına kadar çağrı zincirini çiz. Saat, kimlik ve durum dönüşümlerinin nerede oluştuğunu belirle. README davranış iddiasını kod ve testle karşılaştır. Deney başlamadan beklenen sonucu ve olumsuz kontrolü yaz.

## Deney ve ölçüm

İlk geçiş yerel, çevrimdışı veya sahte sağlayıcılı kontrat testleriyle yapılır. Bu geçiş iş başlatma, hata, zaman aşımı, iptal ve teslim durumlarının gözlenebilirliğini kontrol eder. Native araç çağrısı, sağlayıcıya giden model isteği, ayrı işlem/oturum ve çıktı doğrulaması canlı deneyde ayrı kanıt ister. Deneyler sentetik repo, test hesabı ve yerel uçlarla yürütülür. Kurulum, hesap bağlantısı, ücretli model çalıştırma ve harici yan etki yetkileri deney yürütülürken gerçek kapsama göre doğrulanır.

| Ölçüm | Kaydedilecek alanlar | Yorum sınırı |
|---|---|---|
| Görev yaşam döngüsü | Run/task/attempt/child/parent kimlikleri, sıra, monoton süre, UTC, gerçek başlama, bitiş, iptal ve makbuz | Kabul edildi durumu, tamamlandı olayından ayrı kaydedilir. |
| Paralellik | Başlangıç ve bitiş aralıkları, en yüksek eşzamanlılık, kuyrukta ve çalışırken geçen süre, bağımlılık hazır zamanı | Çakışan oturum aralığı, paralel yürümeyi kanıtlar. Sadece aynı anda açık UI öğesi bunu kanıtlamaz. |
| Bağlam ve tüketim | İstek/yanıt kimliği, model, effort, ham girdi, önbellekli alt küme, çıktı, muhakeme alt kümesi, araç çıktı baytı | Aynı yanıtı iki kez sayma. Cache dışı girdi = ham girdi eksi önbellekli girdi. Muhakeme çıktının alt kümesiyse tekrar ekleme. Bayt ölçümü ve sağlayıcının token ölçümü ayrı alanlardır. Kota yüzdesi çalışma bazlı tüketim değildir. |
| Teslim ve kalite | Kabul oraklı, çıktı hash’i, hedef davranış testleri, yeniden işleme ve eksik/yanlış sonuç | Başarıyı bağımsız test veya doğrulanabilir artefaktla bağla. Günlükteki başarı sözünü tek başına kabul etme. |
| Arıza ve kapanış | Hata yeri, sonuç görünürlüğü, sahiplik, kalan işler, yeniden deneme sayısı ve yan etkiler | İşlemi veya oturumu yeniden açmadan önce mevcut işi ve deneme kimliğini kontrol et. |

Süre veya maliyet karşılaştırması yapılacaksa aynı aday içinde tek değişkeni değiştir. Girdi, model, effort, doğrulama ve sabit sürüme ek olarak cache durumu ve çalışma sırasını yaz. Uygun olduğunda A/B sırasını değiştir ve kol başına en az üç başarılı örnek toplayıp medyan ile aralığı ver. Başarısız örnekler de kendi gerekçesi ve maliyetiyle görünür kalır. Tek örnek varsa tek gözlem şeklinde raporlanır. Tüm ham günlüklerde gizli değerler ayıklanır, işlevsel çıktı dosyaları hash ile sabitlenir.

## Aday başına rapor

Her aday kendi klasöründe sonuç röntgeni ve asgari kanıt dizini taşır. Röntgen sırasıyla ürünün ne olduğu, kapsam ve kullanılan sürüm, çağrı/oturum akış diyagramı, görev durumları, paralellik ve iş dağılımı, teslim ve hata yolları, gözlem ve maliyet, deney tablosu, sonuç ve açık sorular bölümlerini içerir. Her iddia satırı kaynak veya deney kimliği taşır.

Kanıt dizininde sürüm ve ortam manifesti, kaynak haritası, deney başına koşum komutu ve sonuç, makine okunur olay tablosu, bağımsız kabul çıktısı ve gerektiğinde temizlenmiş ekran kaydı yer alır. Olay ve iddia kayıtlarında `source`, `mock`, `live`, `blocked` veya `not_run` durumu açıkça işaretlenir. Bir iddia doküman, kaynak kodu ve gerçek ürün davranışı seviyelerinde farklı sonuçlar taşıyabilir. Rapor kapanmadan önce bağlantılar, deney kimlikleri, durum tablosu ve sayısal toplamlar örnek ham kayıtlarla yeniden hesaplanır.
