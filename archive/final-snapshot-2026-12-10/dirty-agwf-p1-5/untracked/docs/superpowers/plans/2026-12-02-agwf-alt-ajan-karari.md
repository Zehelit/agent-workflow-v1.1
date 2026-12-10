# P1.5 ek iş paketi · AGWF alt ajan kararını kaydetme ve güncelleme

## Amaç ve çalışma sınırı

AGWF, görevi ana ajanın yürütmesi veya belirli bir alt ajana vermesi kararını gerekçesiyle kaydetsin. Yeni kanıt gelirse aynı sohbet ve koşum içinde, Codex çağrıya izin vermeden önce karar değiştirilebilsin. Geri çekilen atamanın eski isteğiyle ajan açılmasın. Güncel planda gerçekten gerekli olan tek bir atama tam bir native ajan açabilsin.

Çalışma alanı `C:\Users\Doruk\.codex\worktrees\agwf-p1-5\agent-workflow`, dal `agwf/p1-5`. Başta dizini, dalı ve mevcut değişiklikleri doğrula. Adayı, testleri ve kanıtı bu worktree’de tut. Günlük Codex profiline, kurulu AGWF’ye, global ayarlara ve mevcut koşumlara dokunma. İzole kullanım ve model yanıtları için loopback test düzenini kullan. GitHub işlemi veya canlı kurulum yapma. P1.5’in standart masaüstü kabulü ve mevcut Goal’un kapanış ölçütleri yürürlükte kalır.

## Mevcut davranış ve değişiklik gerekçesi

`workflow plan` bugün gerekçeyi ve atama haritasını kaydediyor. Aynı planın tekrarı ve önceki atamaları koruyan genişletme kabul ediliyor. Bir atamayı geri çekmek veya gerekçesini değiştirmek için plan revizyonu bulunmuyor. `cancel`, henüz gönderilmemiş görevi `rejected` durumuna alıyor. Teslim değerlendirmesi bunu başarısız görev olarak görüyor. Boş planla yerel kabul ve plan dışı native çağrıyı engelleyen hook mevcut. Kaynaklar [workflow.py](../../../skills/agent-workflow-v1-1/scripts/workflow.py), [candidate.py](../../../skills/agent-workflow-v1-1/scripts/candidate.py) ve [route.py](../../../skills/agent-workflow-current/scripts/route.py).

## Uygulama sırası

1. **Kararı ayrı ve okunabilir kaydet.** Aynı `workflow plan` girişini ve koşum kimliğini koru. Sohbet yönetimli yeni koşumlarda ana ajanda yürütme ya da uzman atama kararı, kısa gerekçe ve sunucu tarafından verilen artan plan revizyonu bulunsun. Uzman atamasında rol, beklenen ayrı teslim veya bağımsız kanıt, katkı gerekçesi, bağımlılıklar ve gözden geçirme şartı kaydedilsin. Küçük ve bütünlüklü işlerde ana ajan gerekçeyle boş plan kaydetsin. Bağımsız kanıt, farklı uzmanlık veya gerçekten ayrılabilen işler uzman kararı için gerekçe olabilir. Plan bekleniyor, gerekçeli olarak sıfır ajan ve uzman gerekli fakat gönderim engelli durumlarını `status` çıktısında görünür kıl. Kota ve kapasite kontrolleri gönderilebilirliği belirlesin, ihtiyaç kararını değiştirmesin.
2. **Kararı aynı koşumda güncelle.** Değişiklikte beklenen önceki revizyonu ve yeni gerekçeyi al. Eski revizyona dayanan bir yazma güncel kararı ezemesin. Yeni karar, henüz native gönderim izni alınmamış atamayı ekleyebilsin, geri çekebilsin veya değiştirebilsin. Boş plandan uzman planına ve uzman planından boş plana geçişi destekle. Gönderilmemiş geri çekilen atamayı görev başarısızlığından ayrı kaydet. Bağımlılıkları ve dosya sahipliğini yeniden doğrula. Artık gerekmeyen atama teslimi reddettirmesin. Açılmış, kabul edilmiş veya sonucu belirsiz işin makbuzları, artefaktları ve checkpoint geçmişi korunsun. Mevcut koşumların revizyonsuz kayıtlarını okumaya devam et ve geçişi testiyle belgele.
3. **Eski native isteği geçersiz kıl.** `prepare`, `dispatch-start` ve `claim-dispatch` zincirini güncel revizyona bağla. Revizyon değiştiğinde gönderim izni almamış eski niyetleri aynı işlem içinde geçersizleştir ve rezervasyonlarını bırak. Native araç şemasına alan eklemeden, hazırlanmış mesajdaki bağlamda revizyonu taşı. Plan önceki içeriğine dönse bile eski çağrı argümanları tekrar geçerli olmasın. Plan güncellemesi ve `claim-dispatch` aynı koşum kilidi altında karar versin. Güncelleme önce gerçekleşirse eski çağrı `PreToolUse` aşamasında reddedilsin. Claim önce gerçekleşirse kesin native envanter veya makbuz gelene kadar sonuç belirsiz kabul edilsin. O sırada ikinci çağrıya veya geri çekildi varsayımına izin verme. `collaborationspawn_agent` dahil doğrulanmış araç adları için mevcut hook yolunu kullan.
4. **Native çağrının sınırını raporla.** Yerel claim ile Codex’in oturumu açması iki ayrı işlem. Yerel hook kabulü, hook onayından önceki geri çekmeyi kapsar. Ajan açılana kadarki tam güvence için Codex sahibi son revizyonu ve duruşu, native ajan rezervasyonuyla aynı işlemde denetleyebilmeli. Desteklenen bir sahip arayüzünde bunu araştır ve mümkünse ayrı yalıtılmış yarış testiyle kanıtla. Böyle bir arayüz doğrulanamazsa hook sonrası aralığı açık kabul maddesi olarak kaydet. Kullanıcı duruşu, kota beklemesi ve checkpoint kontrollerini mevcut yollarında koru.
5. **İzole adayda doğrula.** Önce kontrollü komut ve durum testlerini, sonra yeni paketle aşağıdaki native senaryoları çalıştır. Son olarak ilgili aday, orkestrasyon, kota koruması, checkpoint ve toparlanma regresyonlarını çalıştır. Tam koşum kabulü açıkken mevcut P1.5 Goal’u kapatma.

## Native kabul matrisi

Her senaryo worktree içindeki ayrı bir `CODEX_HOME`, geçici proje ve yerel release store kullanır. Plan ve kota girdileri kontrollü olabilir. Native araç çağrısı, hook olayı, ajan kimliği, envanter, child transcript ve sonuç gerçek Codex çalışma zamanından gelmeli. Tetikleme sırası deterministik olsun. Bir ajan beklenen senaryolarda ajan yolu ve kimliği, ebeveyn sohbeti, child turu, tamamlanan sonuç ve AGWF makbuzu eşleşsin. Sıfır ajan beklenen senaryolarda `SubagentStart`, child transcript ve yeni envanter kaydı sayıları sıfır olmalı.

| Senaryo | Beklenen |
| --- | --- |
| Küçük iş, gerekçeli boş plan | Sıfır ajan, gerekçeli yerel kabul, temiz watcher kapanışı. Doğrudan plansız native çağrı reddedilir. |
| Tek gerekli uzman | Tam bir native ajan, tamamlanan çıktı ve kabul. Aynı çağrının tekrarı ikinci ajan açmaz. |
| Önce boş, sonra uzman kararı | Aynı sohbet ve koşumda yeni revizyon kaydolur. Yalnız yeni atama bir ajan açar. |
| Önce uzman, sonra boş plan | Görev oluşturulmadan, `prepare` sonrasında ve `dispatch-start` ile native hook arasında ayrı sınanır. Eski çağrı her defasında reddedilir, sıfır ajan açılır ve ana ajan teslimi kabul edilebilir. |
| Uzmanı değiştirme ve plan içeriğine geri dönüş | Eski argümanlar reddedilir. Güncel revizyonun çağrısı tam bir ajan açar. Önceki içerik yeniden seçilse bile eski niyet canlanmaz. |
| Revizyon ve claim eşzamanlı | Revizyon kazanırsa sıfır ajan. Claim kazanırsa belirsiz sonuç native kanıtla çözülür ve toplam en fazla bir ajan açılır. Eski revizyonla plan yazımı ayrıca reddedilir. |
| Hook onayı ile native rezervasyon arası | Desteklenen sahip arayüzünde ajan henüz ayrılmadan gelen başarılı geri çekme sıfır ajanla sonuçlanır. Bu aralık gözlenemiyorsa tam güvence açık kalır. |
| Mevcut iş ve duruş | Başlatılmış işin kimlik ve kanıtı korunur. Kullanıcı duruşu ve kota beklemesinde yeni ajan açılmaz. Revizyonsuz eski planlar ve Goal bulunmayan koşumlar okunabilir ve mevcut kurallarıyla çalışır. |

Kabul raporuna aday manifestini, Codex sürümünü, senaryo başına sohbet ve koşum kimliklerini, eski ve yeni plan revizyonlarını, çağrı makbuzunu, envanter ve lifecycle kanıtlarını, kabul sonucunu ve ilk ret kodu ile tam metnini koy. Test düzeninin plan kararlarını sabitlediğini belirt. Bu düzen AGWF’nin serbest metinden ne kadar iyi karar verdiğini ölçmez.

## Başlangıç sınaması

Worktree’den üretilen mevcut aday, yalıtılmış Codex profilinde boş planda sıfır ajan ve boş plandan uzman planına geçişte bir tamamlanmış native ajan üretti. Plansız doğrudan çağrı ve aynı atamanın tekrarı engellendi. Uzman kararını görev oluşturulmadan, `prepare` sonrasında ve `dispatch-start` sonrasında native çağrıdan önce geri çekme denemeleri aynı ret kodunu verdi. Kod `COMMAND_CONSTRAINT`, hata metni `plan extension must retain existing assignments before local acceptance`. Üç denemede de kayıtlı plan ve görev durumu korundu. [Yalıtılmış native sınama kanıtı](../../../reports/agwf-chat-selection/native-agent-revision-baseline.json)

Aşağıdaki mod mevcut adayın bu üç reddini yeniden doğrular. Yeni aday kabulünde aynı girdilerle geri çekmenin başarılı olması ve eski native çağrının engellenmesi beklenir.

```powershell
$agwfReport = 'reports/agwf-chat-selection'
$agwfCandidate = Join-Path $agwfReport 'revision-baseline-candidate'
python -X utf8 -B tooling/build-candidate.py --output $agwfCandidate
$agwfCodex = Join-Path (Get-AppxPackage -Name 'OpenAI.Codex').InstallLocation 'app/resources/codex.exe'
python -X utf8 -B (Join-Path $agwfReport 'native-agent-probe.py') $agwfCodex revision-baseline $agwfCandidate
```
