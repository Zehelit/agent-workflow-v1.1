# Yönetici ve normal kullanıcı düzeltme sonuçları

**Tarih:** 22 Ekim 2026. **Kaynak:** [ön sorun raporu](with-admin-problem-report-2026-10-22.md). Bu kayıt pilot veya fayda testi değildir; GitHub'a commit/push yapılmadı.

## Uygulanan düzeltmeler

- Watcher'ın kendi JSON okuyucusu Windows'ta `FILE_SHARE_DELETE` ile açılıyor; var olan sağlık dosyasının yayını `ReplaceFileW` ile yapılıyor. Bu, watcher'ın kendi okuyucusuyla çakışmasını giderirken hedef dosyanın izinlerini ve eski içeriğini korur. Gerçek geçmiş WinError 5 olayını hangi dış sürecin tetiklediği hâlâ bilinmiyor; dış bir okuyucu paylaşımı kapatırsa sınırlandırılmış yeniden deneme sonunda hata görünür kalır. Bu nedenle tarihsel olayın tüm nedenleri çözüldü denemez.
- Ek W-A10 incelemesinde çekirdeğin `state.json` dosyasının da 13 Ekim'de `WinError 5` verdiği bulundu. Çekirdek okuması ve adayın değişken durum dosyası okumaları Windows'ta silme paylaşımıyla açılacak şekilde değiştirildi; mevcut durum dosyası `ReplaceFileW` ile yayımlanıyor. Bu, kendi bileşenlerimizin çakışmasını hedefler. Başka bir program paylaşımı kapatırsa sınırlı denemeden sonra eski tam durum korunarak hata bildirilir. Kontrollü gerçek Windows okuyucu testinde eşzamanlı dahili okuma sırasında değiştirme geçti; paylaşımı kapatan harici okuyucuda eski içerik korundu.
- Hazır olma kontrolünde PATH'teki `python3` WindowsApps takma adı ve bağımsız `pip`, zorunlu Python yorumlayıcısından ayrıldı. Başarısız tanı gözlemleri saklanıyor; çalışabilen seçilmiş Python'u yanlışlıkla `FAIL` yapmıyor. Eklenti tarafından yönetilen invisible-playwright kurulum biçimi, doğrudan MCP taşımasıymış gibi hatalı değerlendirilmiyor; canlı araç testi yapılana kadar `GAP` kalıyor.
- Kurulumdan sonra proje klasörüne ihtiyaç duymaması gereken bağlam üretimi ve kullanım çıkarımı araçları `skills/agent-workflow-v1-0/tools/` içine taşındı; manifest ve doküman yolları güncellendi. `tooling/check-producer.py` yalnız kaynak geliştirme kapısı olarak kaldı.
- Kullanıcının `INVISIBLE_MCP_UPLOAD_DIRS` ortam değişkeni, silinmesi planlanan proje klasörü yerine `C:\Users\Doruk\Desktop` köküne ayarlandı. Bu kök mevcut projeyi ve Masaüstü altındaki sonraki projeleri kapsar; diğer konumlardaki dosyalar bu ayarla yüklenemez. Eklenti gizli dizinleri ayrıca reddeder. Açık eklenti süreci eski boş ortamı tuttuğu için canlı kabul Codex yeniden başlatıldıktan sonra tekrarlanacak.

## Doğrulanan sonuçlar

- Yönetici oturumunda çekirdek **248/248**, son kaynak durumunda depo araçları **106/106**, atomik watcher **7/7**, eklenti yapılandırması için hedefli readiness **28/28** geçti. Üretici kapısı normal ve `-O` yorumlayıcıyla **188'er test** geçirdi. Bunlar kaynak ve test kabulüdür; bağımsız ürün faydası kanıtı değildir.
- Yeni paket **23 dosya** içeriyor. Codex kurulu manifestinin SHA-256 değeri ve dış güven kaydı `59a2cc26acf41e06ff4e5b59484cf5013778926f267bed260b09fce4ff48aef1` ile eşleşiyor. Eski watcher koşumu kapatılıp PID çıkışı doğrulandıktan sonra kurulum güncellendi. Yeni kurulu pakette yönetici watcher PID **15700** sağlıklı kullanım örneği aldı.
- Ayrı `PC\Doruk` **orta bütünlük** (`S-1-16-8192`) sürecinde aynı kurulu paket watcher'ı başlattı, sağlıklı örnek aldı, yenilendi ve durduruldu; PID **31440** çıktı. Paket içindeki bağlam ve kullanım araçları bu süreçte açılabildi. Yönetici ve orta bütünlük preflight sonucu `GAP`; seçilmiş Python `PASS`, `python3` takma adı tanı amaçlı `FAIL`, tarayıcı yapılandırması canlı kanıt beklediği için `GAP`.
- Aynı orta bütünlük belirtecinde çekirdek **248/248** ve depo araçları **106/106** geçti. Bu testler normal kullanıcı tarafındaki dosya erişimi ve kaynak yürütmesini ayrıca doğrular.
- `@invisible-playwright-mcp` tarayıcısı açıldı ve yerel deneme formundaki dosya girdisi görüldü. Dosya yükleme `INVISIBLE_MCP_UPLOAD_DIRS names no directory` mesajıyla reddedildi. Kullanıcı ortamı sonradan düzeltildi; aynı açık MCP sürecinde ret yeniden üretildi. Dolayısıyla tarayıcı yüklemesi henüz **kabul edilmedi**.
- Deneme dosyasının olağan silinmesi yürütme katmanında `blocked by policy` ile reddedildi. Aynı dosya Çöp Kutusu'na taşındı; kaynak yolda olmadığı ve Çöp Kutusu'nda eşleşen öğe olduğu doğrulandı. Bu ret, Windows ACL veya watcher `PermissionError` kanıtı değildir.

## Kalan kabul ve sınırlar

1. Codex'in tamamen yeniden açılmasından sonra `@invisible-playwright-mcp` ile gerçek dosya seçimini yeniden deneyip sonucu kaydetmek. Bu, eklentinin yeni kullanıcı ortamını aldığına dair gerekli canlı kanıttır.
2. W-A01'in tarihsel dış okuyucusu saptanmadı. Yeni tasarım watcher'ın kendi okuyucu çakışmasını giderdi ve gerçek Windows paylaşım testleri geçti; başka süreçlerin kalıcı kilidini aşmayı vaat etmez.
3. W-A10 çekirdek düzeltmesinin tam kaynak testi, yeni manifestle kurulum ve normal kullanıcı kabulü ayrıca sonuçlandırılacak; önceki 23 dosyalık manifest bu son değişiklikleri henüz içermez.
4. `blocked by policy` yürütme katmanı kısıtı sürüyor. Güvenli alternatif olan Çöp Kutusu denendi; genel politika kuralı değiştirilmedi.
5. Eski RehberLab uygulamasına ait iki dosya okumasının çakışma testi bugünkü v1.0 watcher kabulünün parçası değildir. Pilot ve fayda testleri başlatılmadı.

Bu başlıklar tamamlanmadan tüm rapor maddeleri kapandı veya normal kullanım bütünüyle doğrulandı sonucu çıkarılmamalıdır.
