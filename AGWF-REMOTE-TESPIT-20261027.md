AGWF / Remote incelemesi — 27 Ekim 2026

Sonraki sürüm karşılaştırması: [eski/yeni karşılaştırma raporu](reports/agwf-karsilastirma-20261027/RAPOR.md). Sunucu açıp kapatma, hata çıktısını atma ve çift dosya doğrulaması eski sürümde de bulunuyor; son güncellemenin eklediği hatalar olarak değerlendirilmemeli. Yeni rol skill'lerinin çağrılma politikası ve kaynak/yayın/kurulum farkları ayrıca saptandı. Aşağıdaki Remote mekanizması yorumu kesinleşmiş neden değil, ilk incelemenin hipotezidir.

Kullanıcının bildirdiği sonuç: AGWF açıkken bu sohbete Remote üzerinden mesaj gönderilemiyordu; bazen gönderme işlemi yapılmadan da genel hata çıkıyordu. AGWF kapatıldıktan sonra kullanıcı mesaj gönderebildiğini doğruladı. Bu gözlem AGWF'nin arızayı tetiklediğine işaret ediyor. Aşağıdaki kod bulguları doğrulandı; Remote hatasını üreten kesin sunucu/oturum etkileşimi henüz kanıtlanmadı.

İnceleme AGWF ve izleyici yeniden başlatılmadan yapıldı. Kurulu paket, proje kaynakları ve uygulama veritabanları değiştirilmedi. Bu rapor yeni oluşturuldu.

1. **Limit ölçümü ayrı bir Codex sunucusu başlatıyor.**

   Kurulu `private/limit-watcher/scripts/monitor.py:309-314`, her ölçümde PATH üzerinden `codex` buluyor ve `codex app-server --stdio` başlatıyor. `351-354` satırlarında sunucuyu başlatan protokol görüşmesinden sonra `account/rateLimits/read` çağrılıyor. `369` satırında sahip olunan alt süreç kapatılıyor. Çağrıda ayrı bir ortam veya Codex kullanıcı dizini tanımlanmıyor; ortam üst süreçten miras alınıyor.

   Sonuç: limit okumak için düzenli olarak ek uygulama sunucusu açılıp kapatılıyor. Bu sunucunun masaüstü/Remote bağlantılarıyla etkileşimi en güçlü teknik şüpheli. Ancak aynı kullanıcı dizininin kullanılması tek başına oturum çakışmasının kanıtı değildir; bir Remote bağlantısının bu süreç tarafından devralındığını gösteren kayıt yakalanmadı.

2. **Çalıştırılan CLI masaüstünün kullandığı CLI ile aynı değil.**

   Salt sürüm sorgusuyla doğrulanan yürütülebilir dosyalar:

   - PATH: `C:\Users\Doruk\AppData\Local\Microsoft\WinGet\Links\codex.EXE` — `codex-cli 0.163.0`.
   - Masaüstü: `C:\Users\Doruk\AppData\Local\OpenAI\Codex\bin\2993767bd1dfb009\codex.exe` — `codex-cli 0.164.0-alpha.11.1`.

   Paket doğrulaması izleyicinin kendi dosyalarını sabitliyor; `shutil.which('codex')` ile seçilen dış CLI sürümünü sabitlemiyor. Bu bir bağımlılık ve uyumluluk denetimi açığıdır. Sürüm farkının tek başına bu hatayı ürettiği kanıtlanmadı.

3. **Başlatılan sunucunun standart hata çıktısı atılıyor.**

   `monitor.py:313`, `stderr=subprocess.DEVNULL` kullanıyor. Son çalışmanın `worker-stderr.log` dosyası da boş. Böylece alt sunucunun standart hata kanalından ürettiği tanılar izleyicinin hata dosyasına ulaşmıyor. Bu eksiklik, bağlantı sorununun nedenini saptamayı zorlaştırıyor; uygulamanın diğer kayıtlarının hiç bulunmadığı anlamına gelmiyor.

4. **Aynı paket doğrulaması iki döngüde tekrarlanıyor.**

   `monitor.py:20` ve `670-673` arka plan döngüsünde bir saniyelik kontrol tanımlıyor. `689-691` ana döngüde ayrıca bir saniyelik kontrol yapıyor. Her iki yol `candidate.py:116-117` üzerinden `verify_files()` çalıştırıyor; `103-114` paket envanterini dolaşıp manifest ve bağımlılık dosyalarının içerik özetlerini yeniden hesaplıyor.

   Bu, normalde limit ölçümleri arasında da devam eden tekrarlı dosya işidir. Performans etkisi ölçülmedi; Remote arızasının bu işlemden doğduğu söylenemez.

5. **İncelenen testler gerçek Remote birlikteliğini doğrulamıyor.**

   Proje kaynaklarındaki `tests/test_watcher_engine.py:605-617` ve `tests/test_monitor_integration.py:87-102`, gerçek Codex sunucusu yerine geçici Python JSON-RPC sunucusu kullanıyor. Bu testler protokol işleme ve süreç temizliğini sınayabilir; masaüstü Codex, farklı CLI sürümü ve canlı Remote oturumunun birlikte sorunsuz çalıştığını kanıtlamaz.

Uygulama kayıtları da bu sohbet için `Conversation state not found` ve `Received turn/started for unknown conversation` hatalarını içeriyor. Örnekler 27 Ekim 18:54:15–18:54:55 Türkiye saatinde görüldü. Kayıt kaynağı:

`C:\Users\Doruk\AppData\Local\Codex\Logs\2026\10\27\codex-desktop-477388ed-941c-4427-990a-dca6925afb7e-28380-t0-i1-110729-0.log`, satır 4964–4989.

Bunlar uygulamanın sohbet durumunu tanıyamadığına dair somut belirtilerdir; tek başlarına AGWF alt sunucusunu neden olarak göstermiyor. Ayrıca 19:20:35 civarında Local Work bağlantısında `401 / expired` kaydı var. Bu kayıt izleyicinin 19:17:52'de durdurulmasından sonra oluştuğu için AGWF kaynaklı olduğu ileri sürülmedi.

Mevcut durum: kullanıcı yapılandırmasındaki ana AGWF, beş rol ve entegre limit izleyicisine ait yedi skill kaydı `enabled = false`. Son süreç kontrolünde AGWF Python çalışanı sayısı sıfır. Paket kaldırılmadı, yeniden etkinleştirilmedi, canlı tekrar denemesi yapılmadı.

Düzeltme yönü: öncelikle her limit ölçümünde ayrı uygulama sunucusu açan tasarım kaldırılmalı veya etkisi açıkça denetlenen bir bağlantı tasarımına dönüştürülmeli. Ana ajanın limit kontrolünde mevcut Codex `get_usage_limits` aracı kullanılabilir; bu aracın arka plan Python sürecinden doğrudan çağrılabildiği varsayılmamalı. Dış CLI kullanılacaksa yürütülebilir dosya/sürüm açıkça doğrulanmalı, hata çıktısı uygun biçimde kaydedilmeli ve yinelenen dosya doğrulamaları azaltılmalı. Yeniden etkinleştirme öncesinde canlı Remote ile birlikte çalışma ayrıca doğrulanmalı. Bu incelemede bu değişiklikler uygulanmadı.
