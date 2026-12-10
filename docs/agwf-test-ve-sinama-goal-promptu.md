# Kurulu AGWF için test ve sınama Goal’u

Kurulu AGWF sürümü için ayrıntılı bir test ve sınama planı hazırla, planı uygula ve sonuçları kanıtlarıyla raporla. Amaç, kusur raporundaki 49 maddenin hangilerinin kurulu sürümde tekrarlandığını, hangi koşullarda ortaya çıktığını ve gerçek Codex çalışma ortamındaki etkisini doğrulamak.

Kaynaklar

- Kusur raporu: C:\Users\Doruk\Desktop\agent-workflow\docs\agwf-current-kurulu-surum-kusur-incelemesi-2026-11-29.md
- Üç inceleme turunun kanıtı ve deney betikleri: C:\Users\Doruk\Desktop\agent-workflow\docs\agwf-inceleme-kanitlari-20261129
- Kurulu sürüm seçicisi: C:\Users\Doruk\.codex\skills\agent-workflow-current\scripts\route.py

“Geliştir agent-workflow projesini” sohbetindeki yarım işleri, aday paketleri ve o sohbetin kabul sürecini bu Goal’a dahil etme. Bu Goal test planı, test yürütme ve sonuç raporunu kapsıyor. Ürün düzeltmesi veya yeni paket yayımı için ayrı talimat gerekir.

1. Çalışma ortamını doğrula

Kurulu seçiciyi kullanarak yeni bir çalışmanın hangi pakete gideceğini salt okunur doğrula. Seçici özeti, manifest SHA-256, paket yolu, Codex istemci sürümü, Windows ortamı ve rol ayarlarını kaydet. 49 maddelik rapor 59b2ef20… manifestine dayanıyor. Güncel seçim farklıysa dosya farklarını çıkar ve etkilenen vakaları güncel pakete göre yeniden değerlendir. Her test sonucunu gerçekten kullandığı manifestle ilişkilendir.

2. Önce test planını ve izlenebilirlik matrisini yaz

Rapordaki 49 maddeyi kimlikleriyle plana bağla. Her vaka için sınanan iddiayı, ön koşulu, hangi ortamda çalışacağını, adımları, beklenen sonucu, karşı kontrolü ve toplanacak kanıtı yaz. Bir deney birden fazla bulguyu kapsayabilir. Her bulgunun kararını ayrı kaydet.

Testleri veri ve checkpoint tutarlılığı, duruş ve toparlanma, iş bölümü ve bağımsız kabul, sürüm seçimi, ardından ölçüm ve tanılama sırasıyla önceliklendir. Yalıtılmış çekirdek deneyi, gerçek Windows CLI ve watcher deneyi ile canlı Codex deneyinin neyi kanıtladığını ayrı göster.

3. Planı uygula

- Checkpoint ve restore. Çalışan, durmuş, eksik ve tazeliği geçmiş yazıcı envanterlerini karşılaştır. Checkpoint’ten sonra kabul edilen görevin `compact` ve `complete` sonrasındaki durumunu, dosya kapsamını ve arşiv kaydını ayrı kontrol et. Restore için değişmiş dosya, dosyadan dizine dönüşen yol ve yarıda kalan hedefi dene. Bayt bütünlüğü ile yazıcının durduğuna ilişkin kanıtı ayrı kaydet.
- Başlangıç ve duruş. İlk başarısız aktivasyondan sonra durum sorgusu yapılan ve yapılmayan iki eşlenik koşum çalıştır. Taze makbuz geldiğinde komutun gerçekten hangi örneği kullandığını ölç. Kota eşiği, süresi geçmiş makbuz, bozuk son ölçüm, açık kullanıcı duruşu ve kapanmış watcher için ayrı olumlu ve olumsuz kontroller yap. Açılan test süreçlerinin gerçek çıkışını doğrula.
- Orkestrasyon. Bir küçük iş ve uzmanlıkları birbirine bağlı bir kapsamlı iş seç. Kapsamlı işi Goal’lü ve Goal’süz iki eşdeğer ayrı test sohbetinde, uygun yetkiyle sınamayı dene. Seçimden çalışma durumuna, model ve slot hazırlığına, gerçek alt oturum açılışına, görev sonucuna ve bağımsız kabule kadar zinciri kaydet. Alt ajan oluşmazsa ilk kesilen adımı belirle. Boş model kataloğu, tek slot, eksik varsayılan effort ve izinli açık effort seçimini karşılaştır. Küçük işte sıfır alt ajan geçerli olabilir. Kapsamlı işte sadece `active`, `complete` veya hazırlanmış çağrı argümanı görmek yeterli değildir.
- Kota sonrası devam. Yerel masaüstü, Remote ve desteklenen sahip bağlantısını ayrı değerlendir. Opt-in, dinleyici bağlantısı, zamanlayıcı teslimi, native turun başlaması, yeni watcher dönemi ve checkpoint’ten gerçek iş ilerlemesini birbirinden ayır. Gerçek kota beklemesi kendiliğinden oluşursa eski ve yeni kota pencerelerini, bekleme sırasında açılan turları ve devamın kaç kez gerçekleştiğini kaydet. Kotayı tüketmek için yapay model çağrıları üretme. Kullanıcının yapması gereken Remote, hesap değişimi, Goal kartı veya yeniden başlatma adımı varsa yalnız o canlı vaka için iste. Bu sırada diğer vakaları sürdür.
- Seçici, bağlam ve ölçüm. Yeni ve eski paket bağını, durum sorgusunun yan etkisini ve yalıtılmış depoda yeniden yayımı doğrula. Bağlam aracını normal run dizini ve eski düz durum birlikte varken dene. Ölçüm aracında aynı ajanın örtüşen kayıtları, bilinmeyen karşılaştırma değerleri, ana istemci ayarları, kaynak özetleri ve hatalı girdileri olumlu karşı örnekleriyle sınamaya al.

Gerçek kullanıcı projeleri, hesap ayarları ve başka sohbetlerin iş durumları üzerinde deney yapma. Yazma ve hata denemelerinde ayrılmış geçici projeler, kayıtlar ve sahipli test süreçleri kullan. Gerektiğinde subagentları bağımsız test grupları ve sonuçların karşı denetimi için kullan.

4. Sonuçları kanıtla ve karşı denetim yap

Her maddeye uygun sonucu ver: doğrulandı, kurulu sürümde tekrarlanmadı, koşullu olarak doğrulandı, tarihsel kanıtla sınırlı veya canlı doğrulama engelli. Birim testinin geçmesi, model için hazırlanmış argüman, sentetik makbuz veya opt-in kaydı tek başına canlı ürün kabulü sayılmaz. Her ret için hata kodunu ve hangi adımda durduğunu yaz. Önemli bir kusurun hem tetiklendiği hem tetiklenmediği karşı koşulu göster. Gerçek bir canlı vaka engellenirse eksik olan kullanıcı işlemini, istemci olayını veya ortam koşulunu açıkça belirt.

Planı, sonuç matrisini, nihai raporu ve gerekli deney kanıtlarını proje klasöründe bu Goal’a ait ayrı bir yerde sakla. Goal’u tamamlamadan önce 49 maddenin hepsini sonuç matrisine karşı denetle, bağlantıları aç, kurulu sürüm kimliğini tekrar doğrula ve sahipli test süreçlerinin kapandığını kontrol et. Yürütülebilir testler kaldığı sürece çalışmaya devam et. Bekleyen canlı kabulü geçmiş gösterme.
