# Tur 1 · Seçici, paket sözleşmesi ve ana iş akışı

Kurulu manifest `59b2ef20b460992b412ba6c06257feb5624a0ec8db0806ec1d11db47a4bcbc25`. Duraklatma öncesine ait envantere göre dört dosya değişmiş. Seçici dahil sekiz Python modülünün tamamı, seçici dahil dokuz referans belgesi ve diğer rol dosyalarının SHA-256 değerleri eşleşiyor. Kurulu paket ve ayrı kurulu seçici denetim kaynağıdır.

## Okunan yollar

| Dosya | İncelenen aralık ve davranış |
|---|---|
| Seçici `SKILL.md`, `agents/openai.yaml` | Tamamı. Açık çağrı, mevcut bağın seçim önceliği, yönetim kipindeki üç komut, Goal gözlemi ve sahip uç noktası. |
| Seçici `references/releases.md` | Tamamı. Dış onay kaydı, yayın, eski yolu koruma, geri seçim ve kullanılmayan paketlerin kaldırılması. |
| Seçici `scripts/route.py` | 1–71 girdi, yol ve atomik JSON yazımı. 73–130 manifest, dosya envanteri, kayıt anahtarı ve argümanlar. 133–159 yayın ve kilit. 161–190 bağ çözümleme. 193–250 CLI ve otomatik devam devir işlemi. |
| Kurulu `SKILL.md`, `agents/openai.yaml`, `candidate-profile.json` | Tamamı. Aktivasyon, duruş, model/effort, ana ve alt ajan sorumlulukları, watcher, koordinasyon ve rol keşfi. |
| Kurulu `references/coexistence.md`, `references/migration.md` | Tamamı. Onay özeti, sabitlenmiş yollar, namespace, yeniden kurulum, Windows izinleri ve eski çalışmaları ayırma. |

## Kaynak bulguları

1. Seçici önce yeni kimliği çözümler. `resolve` çalışma kaydını oluşturmaz. Aday yolu `workflow status` ile çağrıldığında ortak `runtime.workflow()` yolundan geçer. Bu yol `bind()` ile kalıcı paket bağını oluşturur. Çekirdek ayrıca yeni `state.json` yazabilir. Bir kullanıcı yalnız durumunu görmek için bir çalışma kimliği kullanırsa o kimlik, sonraki yayından önceki pakete sabitlenebilir. Kurulu seçici `route.py:161–190,209–214`, aday `candidate.py:140–158,697–717`, çekirdek `workflow.py:1378–1400,1478–1483`.
2. Yayın dokümanı aynı doğrulanmış paketin tekrar yayınlanabileceğini belirtiyor. Paket başka bir doğrulanmış kaynak konumundan verilirse kayıt ve içerik aynı kalabilir. Depodaki kendi kurulu yolu kaynak olarak verilirse kaynak ve hedef aynı dizin olur. Aday kurucu bu çakışmayı reddeder. Bu fark özellikle yalnız release store kopyasının kaldığı geri seçim yolunda önem taşıyor. `releases.md:3,7`, `route.py:141–154`, `candidate.py:190–204`. Yalıtılmış olumlu ve olumsuz kontroller ikinci turda.
3. Yarım kalmış yayın kilidinin otomatik temizlenmesi yok. Başarılı ve olağan hatalı işlem `finally` içinden kilidi kaldırır. Süreç aniden kaybolursa belgedeki sahip incelemesi gerekir. Mevcut seçim dosyası değiştirilmediyse okuyanlar önceki paketi bulabilir. `route.py:133–159`. Kilidin kalması bilinen işletim sınırı.
4. Boş olmayan çalışma dizininde bağ kaydı bulunamazsa kullanıcının gördüğü hata genel `missing or oversized release record`. Kayıp bağ, bozuk onay kaydı ve fazla büyük JSON için aynı hata ailesi kullanılabilir. Etkilenen run kimliği komutta var, hata metninde kaydın rolü veya dosyası yok. Yanlış pakete sessiz geri dönüşe rastlanmadı. `route.py:35–45,161–185`.
5. Tarihsel kurulum geçişi rehberinin 5. adımı `$agent-workflow-v1-1` girişini ve rol yollarını taşıtıyor. Kurulu düzende yalnız `$agent-workflow-current` etkin ve eski paketin mutlak yolu eski bağlar için korunuyor. Birbirinden farklı amaçları olan geçiş ve seçici belgelerinin aynı paketteki anlatımı, bugün uygulanacak giriş konusunda karışıklık yaratabilir. `migration.md:17` ve `coexistence.md:5`. Kurulu seçici eski bağı koruyarak çalışıyor.
6. `otomatik-devam` yönetimi önce mevcut Goal ve bağlı çalışma kimliğini gerektiriyor. Kurulu seçici yalnız bilinen `--codex` ve `--socket` çiftini aktarır. Bağlı çalışmayı Goal kimliğinden keşfeden bir yönetim komutu bulunmuyor. Skill ajanından çalışma yolunu bulması bekleniyor. Aynı nedenle Goal’süz normal sohbetin otomatik toparlanma ayarı bu girişe ulaşamıyor. `SKILL.md:10–12`, `route.py:203–235`. Yanlış çalışmayı otomatik seçmekten kaçınmak için eşleşmeyen kimlik reddediliyor.
7. Ana skill bağımsız incelemeden önce üretici kapısını istiyor. Ayrıntılı belge `tooling/check-producer.py` komutunu AGWF kaynak geliştirmesi için tanımlar. Kurulu 44 dosyalı paket bu aracı içermez ve genel kullanıcı projesinde eşdeğer denetim adımı ana skill'de tarif edilmez. Eksik olan, başka bir proje için hangi adımın belgelenen kabulü karşıladığının açıklığıdır. `SKILL.md:40`, `references/context.md:25–29`, kurulu manifest.
8. Sağlanan `version`, manifest ve sabitlenmiş yollar somut kimlik kontrolü sağlıyor. İki v1.1 paketini yalnız görünen sürüm adıyla ayırt etmek yetersiz. Sözleşme dış onay ve çalışma eşlemesi üzerine kurulu, dolayısıyla hash tek başına insan onayı veya canlı native olay kanıtı sayılmıyor. Bu beyan bir tasarım sınırı. `coexistence.md:14`, `route.py:73–127`.

