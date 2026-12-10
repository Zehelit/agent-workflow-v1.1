# AGWF v2.1 Alt Ajanlar ve Canlı 3/3 Uzlaşı Toplantısı Mimari Planı (Blueprint)

> [!IMPORTANT]
> Bu plan salt-okunur mimari tasarım çıktısıdır; geliştirme ve test aşamaları yalnızca `C:\Users\Doruk\.codex\worktrees\99cb\agent-workflow` worktree'sinde yürütülür. Canlı `C:\Users\Doruk\.codex\` kurulumuna yalnızca tüm testler geçtikten sonra kullanıcı onayıyla dokunulur.

> **Durum:** Kilitli Uzlaşı Tasarımı (`@subagent-designer` + `@friction-critic`, pano `#26–#31`)  
> **Taban Kod:** `C:\Users\Doruk\.codex\worktrees\99cb\agent-workflow` (`agwf/v2-0` @ `1f9e4ea`)  
> **Hedef Sürüm:** `agent-workflow-v2-0` hattı içinde **`VERSION = "2.1"`** (v1.1 ve canlı v2.0 sohbetleriyle yan yana uyumlu)  
> **Değişmez Çekirdek Kısıtları:** `agwf_core/` tam 17 saf-stdlib modül (AST yalıtımlı, Codex/model sabiti sıfır), `state.sqlite` **`SCHEMA_VERSION = 3`** sabit, `v1.1` ve `tooling/tests` dokunulmaz, `v2_hook_shim.py` ve `route.py` byte-birebir korunur, `.orca` 9/9 `hooks.json` indeksleri ve güven kayıtları bozulmaz.

---

## 1. Kesin Mimari Kararlar ve Nedenleri

### 1.1 `coordinator` Alt Ajanının Emekliye Ayrılması ve Nihai 5-Rol Kadrosu

- **Karar:** `coordinator` alt ajan rolü **tamamen kaldırılır**. Ana sohbet (**`/root`**) tek ve mutlak koordinatördür.
- **Kanıt ve Neden:**
  - `agwf_core/engine.py:596-597` zaten kök dışı (`event.agent_id is not None`) hiçbir ajanın işçi başlatmasına veya `followup_task` göndermesine izin vermemektedir (`"the coordinator must dispatch an active run"`).
  - Codex `0.174.0-alpha.17` canlı oturum kayıtlarında (`rollout-2026-12-07T21-55-37`), `/root` kullanıcı iletişimine (`commentary`, `send_message_to_user_async`, `final_answer`) ve `collaboration.*` araçlarına zaten doğrudan sahiptir.
  - Ayrı bir `coordinator` alt ajanı üretmek yalnızca 1 eşzamanlılık slotu (`slot_limit`) ve gereksiz bir `xhigh` orta-yönetici maliyeti yaratır.
  - **5+ modüllü büyük refactorlarda `/root` bağlam şişmesi nasıl önlenir?** `/root` ağır kod taramasını `fork_turns="none"` ile `researcher` işçilerine devreder; her işçiden ham dosya dökümü yerine **≤250–300 kelimelik yapısal rapor** (değişen yollar, çıktı hash'leri, sözleşme farkları, açık kusurlar) alır; ayrık `claimed_writes` sahipleriyle paralel `implementer` dalgalarını `TaskGraph` DAG (`depends_on`) üzerinden yönetir; `verifier`'a yalnızca `verifier-context`'in katı **60 KB diff / 8 KB test özeti** sınırından geçmiş özet paketini verir (`agwf_core/tasks.py:222-224`).
- **Kod Değişikliği:** `adapters/codex/policy.py:13-17` içinden `"coordinator"` çıkarılır; `adapters/codex/roles/coordinator.toml` ve `adapters/codex/roles/coordinator/` dizini silinir; `TaskSpec` ve `PreToolUse` içinde `role="coordinator"` reddedilir.

#### Nihai Rol Politikası Kadrosu (`adapters/codex/policy.py` — 4 Aktif İşçi + 1 Rezerv Rol)

| Rol | İzinli Modeller | Effort | Yazma Yetkisi | `fork_turns` | Kesin Sorumluluk |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`architect`** | `gpt-6.2-sol`, `gpt-6.2-astra` | `xhigh` | Salt okunur | `"none"` (zorunlu) | Mimari tasarım eleştirisi, ödünleşim analizi, Debate lider koltuğu (`position-1`). |
| **`verifier`** | `gpt-6.2-sol`, `gpt-6.2-astra` | `xhigh` | Salt okunur | `"none"` (zorunlu) | Tier 1 Build sonrası bağımsız checkpoint + çıktı hash doğrulaması (`AGWF_VERIFIED`); `high_stakes=True` ve kota `≥25%` ise Debate `position-2`. |
| **`implementer`** | `gpt-6.2-sol`, `gpt-6.2-astra` | `medium` | Yalnızca kendi `claimed_writes` | Opsiyonel | Ayrık dosya sahipliğiyle paralel veya izole kod geliştirme (test runner'ı `/root` çalıştırır). |
| **`researcher`** | `gpt-6.2-sol`, `gpt-6.2-astra` | `medium` | Salt okunur | `"none"` (zorunlu) | Kanıt toplama, kod tabanı keşfi, Debate koltukları (`position-2`, `position-3`). |
| **`limit_watcher`** | `gpt-6.1-terra` | `medium` | Salt okunur | — | Sabit politika değişmezi gereği `ROLE_POLICY` içinde korunur; **asla otomatik başlatılmaz** (rutin kota izleme sıfır-token Python `ExternalWatcher` daemon'ında kalır). |

- **Politika Yasakları (Değişmez):** `none`, `minimal`, `low` effort ve otomatik model fallback **yasaktır**.
- **Rol Şişmesi Olmadan Geçici Alan Uzmanları:** Yeni `.toml` dosyaları açmak yerine `TaskSpec` (`agwf_core/tasks.py:14-20`) şu isteğe bağlı alanlarla genişletilir:
  - `specialty: str | None = None` (örn. `"Windows PowerShell hook latency & .orca trust"`)
  - `deliverable: str | None = None` (beklenen somut çıktı formatı)
  - `rationale: str | None = None` (delegasyon gerekçesi)
  - `review_required: bool = False` (görev bazlı zorunlu doğrulama işareti)
  - Model, effort ve yazma sınırları %100 kanonik `role` (`ROLE_POLICY`) üzerinden kilitli kalır.

---

### 1.2 İhtiyaç Anında Alt Ajan Kararı (P1.5), Gerekçeli Boş Plan ve `Build` Test-Runner Düzeltmesi

#### 1.2.1 `UserPromptSubmit` Her Zaman Geçici `Fast` Başlatır
- `adapters/codex/hooks.py:30-40` içindeki **hem `_DEBATE` hem `_BUILD` regex'leri silinir**.
- `classify_intent(prompt)` her zaman `Mode.FAST` döndürür.
- **Neden:** `"bana e-posta yaz"`, `"bu cümleyi düzelt"`, `"şu raporu incele"`, `"ikisini karşılaştır"` gibi gündelik/okuma istemlerinde asla sahte `ExternalWatcher` süreci başlamaz, `<%15` kota uyarısı tetiklenmez ve dosya yazımı olmadan `Build` kapısına düşülmez.
- **Yükseltme Yalnızca Gerçek Olayla Olur:**
  - `Build`: Yalnızca açık `start --mode build` çağrısıyla veya gerçek çalışma alanı mutasyonuyla (`apply_patch`/yazma aracı/`Stop` diff).
  - `Debate`: Yalnızca kullanıcı açıkça toplantı/tartışma istediğinde açık `start --mode debate` çağrısıyla.
- **v2.0 Zorunlu `verifier` Enjeksiyonu Kaldırılır:** `skills/agent-workflow-v2-0/scripts/agwf_cli.py:189-191` içindeki `tasks=[{"task_id": "verifier", "role": "verifier"}]` zorlaması tamamen silinir.

#### 1.2.2 Ne Zaman 0 Alt Ajan, Ne Zaman Paralel İşçi?

| Senaryo | Mod & Plan Durumu | Alt Ajan Sayısı | Kural |
| :--- | :--- | :--- | :--- |
| Salt okunur soru / açıklama / kısa inceleme | `Fast` | **0** | Doğrudan yanıtla, watcher yok, checkpoint yok. |
| Küçük, tek parçalı kod değişikliği (Tier 0 koşullarını sağlayan) | `Build` + `local_only` (`tasks=[]`, `rationale="..."`) | **0** | `/root` doğrudan yazar, test çalıştırır, `complete` içi otomatik hash snapshot ile kapatır. |
| Kapsamlı tek-yazarlı kod değişikliği (Tier 1) | `Build` + `local_only` veya `[verifier]` | **1** (`verifier xhigh`) | `/root` yazar ve testleri koşar -> `checkpoint` -> bağımsız `verifier (xhigh)` doğrular. |
| Çok modüllü / ayrık dosyalı paralel iş | `Build` + `delegated` | **N** (`implementer`/`researcher` + zorunlu `verifier xhigh`) | Ayrık `claimed_writes` ve `depends_on` DAG dalgalarıyla paralel `implementer`lar; sonunda zorunlu `checkpoint` + bağımsız `verifier (xhigh)`. |
| Kullanıcı tarafından açıkça istenen 3'lü toplantı | `Debate` (yalnızca açık `start --mode debate`) | **3** (`architect xhigh` + 2×`researcher medium` veya `high_stakes` & `≥25%` ise `verifier xhigh`) | Çok turlu İngilizce 3/3 uzlaşı + canlı Türkçe tutanak. |

#### 1.2.3 P1.5 Dinamik Plan Revizyonu (`agwf_plan`) ve Cezasız Geri Çekme
- **Yeni Komut ve MCP Aracı:** CLI `plan` / MCP `agwf_plan` -> `engine.revise_plan(run_id, tasks, *, rationale, expected_revision, direct_writes=None)` (ilk kurulum `start` sırasında `revision=1` ve opsiyonel `rationale` ile satır içi de yapılabilir).
- **Plan Durumları (`status["plan_state"]`):** `{"unplanned", "local_only", "delegated_ready", "delegated_blocked"}`. Kota yalnızca sevk edilebilirliği (`delegated_ready` ↔ `delegated_blocked`) etkiler; işin alt ajan gerektirip gerektirmediği kararını asla yeniden yazmaz.
- **Gerekçeli Boş Plan:** `tasks=[]` + boş olmayan `rationale` -> `delegation_mode = "local_only"`, `plan_version = V`.
- **İyimser Kilitleme (`expected_revision`):** `self._lock(run_id)` + SQLite yazma işlemi altında `expected_revision != state["plan_version"]` ise reddedilir (`ValueError("plan version changed")`). `local_only <-> delegated` geçişleri ve sevk edilmemiş görev ekleme/güncelleme/geri çekme desteklenir.
- **Cezasız Geri Çekme (`withdrawn_tasks`):** Henüz başlatılmamış (`status == "pending"` ve `dispatch_admissions` içinde olmayan) görevler `V+1` revizyonunda çıkarıldığında değişmez `withdrawn_tasks` günlüğüne kaydedilir — **asla `invalid`/`failed` sayılmaz ve `INCOMPLETE_DELIVERY` tetiklemez**.
- **Aktif/Tamamlanmış/Askıdaki Görevlerin ve Makbuzların Korunması (`origin_plan_version` — Bloker 3A & 3B Düzeltmesi):**
  - `running`, `done` veya `state["dispatch_admissions"]` içinde (`claimed_pending_native`) olan hiçbir görev geri çekilemez veya değiştirilemez. `TaskGraph._install()` (`agwf_core/tasks.py:80-91`) `dispatch_admissions` kontrolünü açıkça uygular.
  - `V+1` revizyonuna taşınan `running`/`done`/`claimed_pending_native` görevler kendi **`origin_plan_version`**, `assignment_hash`, `status`, `agent_id`, `pins` ve `output_hashes` alanlarını **birebir korur**.
  - `record_subagent_stop` (`engine.py:818`) ve `_audit()` (`engine.py:925-930`) artık `state["plan_version"]` yerine **`task["origin_plan_version"]`** ve `(task_id, agent_id, origin_plan_version)` eşleşmesini kullanır; böylece başka bir `pending` görevi geri çekmek tamamlanmış `Task A` makbuzunu asla silmez!
- **`direct_writes` Ayrıklık ve Kirli Dosya Devir Koruması (Mikro-Düzeltme #4):**
  - `revise_plan` sırasında `direct_writes` ile tüm görevlerin `claimed_writes` kümeleri arasındaki yol/dizin öneki ayrıklığı (`engine.py:217-219` ile aynı kural) yeniden doğrulanır.
  - `/root` tarafından yerelde zaten değiştirilmiş bir dosya (`path in state["changed_files"]`), güncel doğrulanmış bir `checkpoint` kapsamına alınıp işçinin `file_inputs` listesine pinlenmeden bir alt ajana devredilemez.
- **Eski Revizyon `PreToolUse` Reddi ve Token Kapsam Ayrımı (P1.5 Kural 3 & Bloker 3C):**
  - Native araç şemasını değiştirmeden, `spawn_agent` çağrısının `tool_input["message"]` metni içinde satır içi token zorunludur:
    - **`TaskGraph` görevleri için:** `[AGWF_PLAN_REV:<V>]` — `self._lock(run_id)` altında `V != state["plan_version"]` veya eksikse `PreToolUse` anında **DENY** eder. (`V+2` aynı görevi yeniden eklese bile eski `[AGWF_PLAN_REV:V]` çağrısı kalıcı olarak ölü kalır.)
    - **`Debate` R1 koltukları için:** `[AGWF_DEBATE_ROUND:R1]` — `TaskGraph` `plan_version` sayacından ayrı doğrulanır, böylece Debate başlatmaları plan revizyon kilidine takılmaz.
  - `PreToolUse` kilidi `revise_plan`'dan önce kazanırsa `dispatch_admissions[task_id] = {"plan_version": V, "tool_use_id": ..., "state": "claimed_pending_native"}` yazar; `SubagentStart` veya başarısız `PostToolUse` bu kilidi çözene kadar o görev geri çekilemez veya tekrar sevk edilemez. *(Codex Desktop'ta `PreToolUse` onayı sonrası ile native spawn öncesi arasındaki dar pencere P1.5 Kural 4 uyumu gereği belgelenmiş tasarım sınırıdır.)*

#### 1.2.4 `Build` Modu `Bash` Test-Runner Kilitlenmesinin Çözülmesi (Bloker 1)
- **v2.0 Üretim Hatası:** `adapters/codex/hooks.py:268-269` `Mode.BUILD` içindeki tüm `uncertain_write` `Bash` çağrılarını (`pytest`, `python -m unittest`, `npm test`, `cargo test`, `ruff`, `git show`) reddederek `SKILL.md`'deki "test çalıştır" kuralıyla çelişiyordu.
- **v2.1 Kesin Kural (`adapters/codex/hooks.py:268`):**
  - `uncertain_write -> DENY` kuralı **yalnızca** şu iki durumda zorunlu tutulur:
    1. **Tüm alt ajanlar (`event.agent_id is not None`)** — `implementer` dosya izolasyonu ve salt-okunur rollerin güvenliği %100 korunur. (`adapters/codex/roles/implementer/SKILL.md` güncellenir: işçiler yalnızca `claimed_writes` dosyalarını düzenler ve salt-okunur kontroller yapar; tam test paketini checkpoint öncesi `/root` koşar ve bounded `test_summary`'yi `verifier`'a iletir.)
    2. **Herhangi bir delegated yazıcı (`claimed_writes` boş olmayan görev) `running` veya `dispatch_admissions` (`claimed_pending_native`) durumundayken `/root` (`event.agent_id is None`)** — paralel işçiyle yarışan kabuk yan etkilerini engeller.
  - **Aktif/claimed delegated yazıcı yokken `/root`'un `Bash` `uncertain_write` çağrılarına (`pytest`, `unittest`, `npm test`, `cargo test`, `ruff`) İZİN VERİLİR.** Açık yazma araçları (`apply_patch`, `write_file`) `direct_writes` denetimine devam eder; `TaskGraph._check()` tamamlanan görev çıktı kaymasını yakalar; `Stop` ve `complete` koşulsuz `WorkspaceDiff.changed_paths()` denetimini uygular.
  - Ayrıca `adapters/codex/workspace_diff.py:15-22,58-69` içine `--output=` içermeyen salt okunur `git show` izni eklenir.

---

### 1.3 Objektif, Python Zorlamalı `verifier (xhigh)` Orantılılık Kapısı (`VerificationPolicy`)

v2.0'ın koşulsuz `independent verifier` kontrolü (`agwf_core/delivery.py:53-55`), LLM'in rasyonalize ederek atlayamayacağı deterministik Python **`VerificationPolicy`** kapısıyla değiştirilir. `status` ve `checkpoint` çıktıları `verification_tier` (`"local_ok"` | `"verifier_required"`) ve `verification_reasons: list[str]` alanlarını açıkça raporlar.

#### Tier 0 (`local_ok` — `verifier` OPSİYONEL, 0 alt ajan)
Yalnızca aşağıdaki **9 koşulun TAMAMI** çalışma başlangıç tabanından (`baseline`) güncel ana kadar kümülatif olarak sağlandığında geçerlidir:
1. `len(changed_files) <= 2` (2'den fazla dosya anında Tier 1'e kısa devre yapar).
2. Kümülatif (`baseline -> current`) toplam satır farkı **`added + deleted <= 40`** ve binary/okunamaz fark yok.
3. Çalışma boyunca **`0` delegated `implementer`** çalışmış olmalı (tüm düzenlemeler `/root` yerelinde).
4. **Sıfır hassas yol teması** — `agwf_core/delivery.py` içinde gömülü değiştirilemez desenler:
   - Güvenlik/Yetki: `*auth*`, `*secret*`, `*cred*`, `*token*`, `*crypt*`, `*perm*`, `*policy*`, `*security*`, `*guard*`, `*trust*`, `.env*`
   - Finans/Veri/API: `*payment*`, `*billing*`, `*sql*`, `*db*`, `*migration*`, `*schema*`, `*route*`, `*api*`
   - Yapılandırma/Altyapı/AGWF: `*config*`, `*settings*`, `hooks.json`, `*.toml`, `*.yaml`, `*.yml`, `compose*`, `Makefile`, `Dockerfile*`, `pyproject.toml`, `package.json`, `Cargo.toml`, `*hook*`, `*shim*`, `*manifest*`, `*workflow*`, `.github/*`, `tooling/*`, `scripts/*`, `*.ps1`, `*.sh`, `*.cmd`, `*.bat`, `*engine*`, `*store*`, `*sqlite*`, `*lock*`
5. **Sıfır dosya silme (`D`), sıfır dosya yeniden adlandırma (`R`)** ve yeni çalıştırılabilir/yapılandırma dosyası eklenmemiş olmalı.
6. **Test zayıflatma kilidi (`*test*` / `*spec*`):** Test dosyalarında **`deleted > 0`** ise doğrudan Tier 1'e yükselir (`assert x == y` -> `assert True` gibi `deleted == added == 1` hilesini engeller). Saf ekleme (`deleted == 0, added > 0`, örn. küçük yeni regresyon testi ekleme) Tier 0'da kalabilir.
7. **Git tabanlı temiz baseline doğrulaması (`WorkspaceDiff.diff_stats()`):**
   - Git reposunda: `len(changed_paths) > 2` ise anında Tier 1. Değişen herhangi bir dosya baseline anında zaten kirliyse (`path in baseline` modified/untracked) veya `git status --porcelain=v1 -z -M` içinde `D`/`R` görünüyorsa **fail-closed -> Tier 1**. Baseline'da temiz olan takip altındaki dosyalar için `git diff --numstat --no-renames HEAD -- <path>` (`-\t-` binary -> Tier 1); yeni untracked dosyalar için ilk 8 KB null-byte taraması (binary -> Tier 1) sonrası UTF-8 satır sayısı (`added=N, deleted=0`).
   - Git dışı çalışma alanlarında: **fail-closed -> Tier 1** (`reason="non_git_diff_unavailable"`).
8. `high_stakes is False`.
9. `require_verifier is False` (kullanıcı doğrulama istememiş ve hiçbir görevde `review_required=True` yok).

- **Tier 0 Denetim Checkpoint'i (Bloker 4C):** Tier 0 koşulları sağlandığında `complete`, tamamlama öncesinde **gerçek, hash-doğrulamalı bir snapshot** (`metadata_only=False`, `label="local-verified"`) otomatik oluşturur — sıfır ek tur ama eksiksiz hash denetim izi.

#### Tier 1 (`verifier_required` — ZORUNLU `checkpoint` + Bağımsız `verifier (xhigh)`)
Yukarıdaki 9 koşuldan **herhangi biri** bozulduğunda deterministik olarak devreye girer. Birebir v2.0 katılığı uygulanır: doğrulanmış `checkpoint` + `agent_id != primary` ve `agent_id not in producer_ids` + `AGWF_VERIFIED <hashes>` tam eşleşmesi + `Stop` 1-blok mandalı + `complete` `exit_code=2`.

---

## 2. İsteğe Bağlı Canlı 3/3 Uzlaşı Toplantısı Protokolü (Debate v2.1) ve 5 Kesin Kullanıcı Komutu (TAB Tamamlamalı)

### 2.0 Kesin Kullanıcı Komutları (Eski Doğal Dil Çağrıları Kaldırılır)
- **Kural:** `"AGWF kapat"`, `"disable AGWF"`, `"AGWF aç"`, `"enable AGWF"`, `"AGWF durum"`, `"toplantı yap"`, `"3 ajan tartışsın"`, `"debate başlat"`, `"doğrulayıcı kontrol etsin"` gibi tüm eski/serbest metin tetikleyicileri **tamamen kaldırılır**.
- **Yalnızca şu 5 standart komut** desteklenir ve Codex Desktop/CLI'da birkaç harf yazıp **TAB ile tamamlanabilmesi** için hem `~/.codex/prompts/<komut>.md` (`/agwf-...`) hem `~/.codex/skills/<komut>/SKILL.md` (`$agwf-...`) olarak 5 hafif sarmalayıcıyla kurulur (`adapters/codex/hooks.py` tüm `/agwf-X`, `$agwf-X` ve `AGWF X` biçimlerini deterministik yakalar):

| Komut (TAB Tamamlama) | Alternatif Yazım | Kesin Davranış |
| :--- | :--- | :--- |
| **`/agwf-on`** / **`$agwf-on`** | `AGWF on` | Bu sohbette AGWF'yi açar (opt-out varsa kaldırır). |
| **`/agwf-off`** / **`$agwf-off`** | `AGWF off` | Bu sohbette AGWF'yi kapatır (`disable` / `kapat` yok). |
| **`/agwf-status`** / **`$agwf-status`** | `AGWF status` | Bu oturumda AGWF'nin **AÇIK** mı **KAPALI** mı olduğunu (ve açıksa aktif mod, plan durumu, doğrulama seviyesi, kota) anında Türkçe gösterir — AGWF kapalıyken de çalışır. |
| **`/agwf-debate`** / **`$agwf-debate`** | `AGWF debate [konu]` | Canlı 3/3 Uzlaşı Toplantısını başlatan **TEK** tetikleyicidir (konu aynı satırda veya devamında verilebilir). |
| **`/agwf-check`** / **`$agwf-check`** | `AGWF check` | Küçük (Tier 0) değişikliklerde bile `require_verifier=True` işaretleyerek bağımsız `verifier (xhigh)` doğrulamasını zorunlu kılar. |

### 2.1 Yalnızca `/agwf-debate` Komutuyla Tetiklenme
- `UserPromptSubmit` normal istemlerde hiçbir koşulda `Mode.DEBATE` başlatmaz.
- Toplantı **yalnızca** kullanıcı **`/agwf-debate`** (`$agwf-debate` / `AGWF debate`) komutunu verdiğinde `/root`'un açık `start --mode debate --objective "<konu>" [--max-rounds 4] [--high-stakes]` çağrısıyla başlar.

### 2.2 Gerçek Codex `0.174.0-alpha.17` Canlı Türkçe Yayın Mekanizması

Canlı oturum kaydıyla (`rollout-2026-12-07T21-55-37`, `cli_version: "0.174.0-alpha.17"`, `originator: "Codex Desktop"`) doğrulanmış gerçek mekanizmalar:

1. **Birincil Canlı Kanal — Asistan `commentary` Fazı (Olay Güdümlü, `0 ms` Hook Maliyeti):**
   - Codex Desktop `phase="commentary"` asistan mesajlarını araç çağrıları arasında **anlık olarak** kullanıcıya gösterir, hem Desktop hem CLI'da çalışır ve araç çağrısı olmadığı için **0 ms** hook yükü taşır.
   - **Olay-Güdümlü `wait_agent` Döngüsü:** `collaboration.wait_agent` (`POST_MATCHER` dışında -> `0 ms`!) tek bir ajan bile bitirdiğinde hemen döndüğü için `/root` üç ajanın tamamını beklemek zorunda değildir.
     - Toplantı açılışında kısa Türkçe `commentary` duyurusu gönderir.
     - **Her tekil ajan turunu bitirdiği anda**, `/root` anında 1–2 satırlık canlı Türkçe `commentary` güncellemesi yazar:
       > `[Toplantı R{k} | {slot} ({rol}) tamamlandı]` — Ana tez / yeni itiraz (`NEW_OBJ`) veya uzlaşı/geri adım özeti.
     - 3/3 ajan turu bitip `debate-round-gate` geçildiğinde tam Türkçe tur tutanağını `commentary` olarak paylaşır:
       > `[Toplantı Tur R{k} Özeti | Uzlaşı: {X}/3 | Açık İtiraz: {OBJ-listesi}]` — Her koltuğun oyu, kapanan/açık itirazlar ve sonraki adım (`R{k+1}` başlıyor / `3/3 Uzlaşı sağlandı` / `Kilitlenme: kullanıcı kararı gerekiyor`).
2. **İkincil Acil Dikkat Kanalı — `functions.send_message_to_user_async`:**
   - Codex `0.174.0-alpha.17` L6 kılavuzu gereği rutin ilerleme için değil, **yalnızca** kullanıcının acil müdahalesini gerektiren **`DEADLOCK_DECISION` hakem çağrısı** ve **`awaiting_quota_confirm` kota onay duraklatması** için kullanılır (headless CLI'da sunulmuyorsa zorunlu kılınmaz).
3. **Kalıcı SQLite Tutanak Denetim İzi (`--minutes-tr`):**
   - `commentary` mesajları kancalanmadığı (unhooked) için, `debate-round-gate` hem ajanlara verilecek İngilizce özeti (`--summary`, ≤600 kelime) hem de Türkçe canlı tur tutanağını (`--minutes-tr`, ≤250 kelime) zorunlu kabul ederek SQLite'a (`debate.minutes_tr` / `debate_rounds`) kalıcı yazar. Çökme/devam halinde tüm toplantı tutanakları eksiksiz korunur.

### 2.3 Çok Turlu 3/3 Oybirliği Durum Makinesi (`agwf_core/debate.py`)

```mermaid
flowchart LR
    INIT["DEBATE_INIT"] --> R1["R1: 3 Kör İngilizce Pozisyon"]
    R1 --> G1["ROUND_GATE G1 (+ Canlı TR Tutanak)"]
    G1 --> RK["Rk (k >= 2): Yapısal İngilizce Ballot"]
    RK --> GK["ROUND_GATE Gk (Kota + Stagnation + 3/3)"]
    GK -->|"Açık OBJ var & İlerleme var"| RK
    GK -->|"3/3 Oybirliği & 0 Açık OBJ"| SYN["SYNTHESIS (Final TR Uzlaşı)"]
    GK -->|"Tıkanma / max_rounds"| DL["DEADLOCK_DECISION (pause_decision)"]
    SYN --> DONE["COMPLETE"]
```

- **3 İngilizce Ajan (`fork_turns="none"`):**
  - `position-1`: `architect` (`xhigh`)
  - `position-2`: `researcher` (`medium`) — yalnızca `high_stakes=True` ve kota `≥25%` ise `verifier` (`xhigh`)
  - `position-3`: `researcher` (`medium`)
  - `R1`'de `slot_limit`'e saygılı dalgalarla `spawn_agent` (`[AGWF_DEBATE_ROUND:R1]`) ile başlatılır; `R2..Rk` turlarında aynı 3 ajan `followup_task` ile sürdürülür.
- **Gerçek `R3+` Çoklu Tur Durum Yönetimi (Bloker 2B Düzeltmesi):**
  - Sabit `"R2"` yerine tam sayı `current_round: int` (`1..max_rounds`).
  - `followup_intents_by_round["Rk"]` ve `followups_by_round["Rk"]` tur bazlı anahtarlanır ve her `ROUND_GATE` geçişinde arşivlenip temizlenir.
  - `P0-4` kanıtı gereği `followup_task` yalnızca `SubagentStop` üretip `SubagentStart` üretmediğinden, `record_subagent_stop` **tüm `current_round >= 2`** turlarında `start is None` durumunu `R1[slot]["agent_id"]` + `followup_intents_by_round[f"R{k}"]` üzerinden çözer.
  - `DebateMachine.record()` daha önceki **herhangi bir turda veya format-onarım denemesinde** görülmüş `turn_id` tekrarını reddeder ve rollout kanıtında `output_hash != R(k-1)[slot]["output_hash"]` doğrular.
  - `evaluate_stop` aktif çocukları herhangi bir `current_round >= 2` için dinamik izler.

#### Yapısal Oylama (Ballot), Python İtiraz Defteri ve Sahte Uzlaşı (Sycophancy) Korumaları
- **R1 (≤400 kelime, İngilizce):** Kör bağımsız pozisyonlar (`THESIS:`, `NEW_OBJ:` listesi). **R1'de uzlaşı çıkışı yasaktır** (en az 2 tur zorunlu).
- **Python Atamalı Monotonik İtiraz Defteri (`OBJ-1, OBJ-2, ...`):** Ajanlar kendi slug'larını uyduramaz; yalnızca `NEW_OBJ: <yanlışlanabilir kaygı>` gönderir. Python her `ROUND_GATE`'te değişmez monotonik kimlikler (`OBJ-1`, `OBJ-2`, ...) atar (`{id, raised_by, raised_round, text, status: "open"|"closed", closed_round, resolution}`) ve açık defteri `/root`'un `R(k+1)` istemine eklemesi için döndürür.
- **Rk (`k >= 2`, ≤350 kelime, İngilizce) Yapısal Oylama Alanları:**
  - `PROPOSAL_REV: <gate_rev_id>` (hangi yakınsayan öneri/tur özetine oy verildiği)
  - `VOTE: AGREE_WITH_RATIONALE | CONCEDE_WITH_REASON | DISAGREE_BLOCKING`
  - `ADDRESSED_OBJECTIONS:` Önceki turdan açık olan **her** `OBJ-N` kimliğini somut kabul/azaltım/çürütme gerekçesiyle anmak zorunludur.
  - `CLOSED_OBJ:` Bir `OBJ-N` **YALNIZCA onu açan (`raised_by`) slot** tarafından `CLOSED_OBJ: OBJ-N | <somut mekanizma ≥8 kelime>` satırıyla veya `CONCEDE_WITH_REASON` + `CHANGED_BY:` (≥10 kelime, ikna eden akran kanıtını/mekanizmasını adlandıran) ile kapatılabilir. İçi boş *"good point, we'll handle it"* kabulleri deterministik olarak reddedilir.
  - `NEW_OBJ:` `DISAGREE_BLOCKING` oyu verilmişse ve ajanın açık bir `OBJ-N`'i yoksa yeni somut `NEW_OBJ:` zorunludur; `AGREE_WITH_RATIONALE`/`CONCEDE_WITH_REASON` oylarında `NEW_OBJ: NONE` zorunludur.
  - `KEY_RATIONALE:` ≥20 kelime somut gerekçe.
- **Kilitlenmeyen (`Non-Wedging`) `SubagentStop` Doğrulaması ve En Fazla 1 Onarım Denemesi (Bloker 2A & Mikro-Düzeltme #2):**
  - Format/kelime/eksik `OBJ-N` hatası asla `SubagentStop` içinde `ValueError` fırlatıp `followup_intents` kilidini sonsuza kadar kilitlemez.
  - Hatalı oy `ballot_status="invalid"` + `ballot_errors` olarak kaydedilir; SQLite `debate_rounds` tablosunda `immutable=True` çakışmasını önlemek için hatalı deneme **`f"{round_name}:{slot}:invalid:{attempt}"`** anahtarıyla mühürlenir (`f"{round_name}:{slot}"` yalnızca geçerli oy geldiğinde mühürlenir!).
  - `subagent_events` `"stop"` satırı temizce kapatılır, `followup_intents_by_round[rkey]` serbest bırakılır, `status` içinde `repair_required[slot]` gösterilir ve `(round_num, slot)` başına **en fazla 1 format-onarım `followup_task`** (`repair_attempts[rkey][slot] < 1`) izni verilir. İkinci deneme de şema hatası verirse `debate.reject(f"invalid_ballot:{slot}")` -> `INCOMPLETE_DELIVERY`.
- **3/3 Oybirliği Çıkışı (`UNANIMOUS_CONSENSUS`):** `ROUND_GATE` (`k >= 2`) yalnızca şu 3 şart birlikte sağlandığında `SYNTHESIS` aşamasına geçer: (1) 3 slotun tamamı geçerli `Rk` oyuna sahip, (2) 3/3 oy aynı `PROPOSAL_REV` üzerinde `AGREE_WITH_RATIONALE` veya `CONCEDE_WITH_REASON`, (3) `open_objections == ()`.

#### Sonsuz Döngü, Tıkanma ve Kota Yanması Korumaları
1. **İlerleme Tabanlı Tıkanma Algılayıcısı (Slug Yeniden Adlandırmasına Dayanıklı):** `k >= 3` `ROUND_GATE` noktasında şu iki durumdan biri oluşursa anında `DEADLOCK_DECISION` -> `pause_decision` (`awaiting_user_decision`, native Goal duraklatılır):
   - **Sıfır net ilerleme:** `agree_count(Rk) <= agree_count(R(k-1))` **VE** `closed_existing_obj_count(Rk) == 0`, **VEYA**
   - **Azalmayan açık blocker:** İki ardışık eleştiri geçişinde `open_blocker_count` düşmemişse (`open_count(Rk) >= open_count(R(k-1)) > 0` iki kez üst üste).
2. **Sert Tur Tavanı:** `max_rounds = 4` varsayılan (yapılandırılabilir aralık `2..5`, tavan `5`). `R{max_rounds}` 3/3 olmadan kapanırsa `DEADLOCK_DECISION` -> `pause_decision` ile kullanıcıya Türkçe hakem özeti + somut seçenekler (+ isteğe bağlı yönlendirmeli ek tur seçeneği) sunulur.
3. **Tur-Başı Kota Preflight (`agwf_core/quota.py`):**
   - Yeni sabitler: `debate_round_cost: float = 4.0`, `debate_high_stakes_round_cost: float = 6.0`.
   - Her `ROUND_GATE` noktasında `R(k+1)` açılmadan önce:
     - `remaining <= 10%` veya `horizon <= 120s` -> anında checkpoint + `HoldReason.QUOTA_WAIT` + `debate.reject(f"debate R{k+1} halted at quota floor")` -> `INCOMPLETE_DELIVERY`.
     - `remaining <= 20%` -> `R(k+1)` öncesi zorunlu metadata checkpoint.
     - `remaining_300m < 15%` veya `remaining - next_round_cost <= 10%` ise ve `quota_confirmed_round != k + 1` -> `pending_quota_round = k + 1`, `awaiting_quota_confirm` (Goal `user_decision` altında duraklatılır). Kullanıcı onay verdiğinde `on_user_prompt` yalnızca `quota_confirmed_round = pending_quota_round` işaretler — `R1` onayı `R3+` kota kontrolünü sessizce atlayamaz!
4. **Zaman Aşımları:** `R1` için `180s`, `R2..Rk` için tur başına `120s`.

#### Final Türkçe Uzlaşı Sentez Formatı (`SYNTHESIS -> complete`)
```markdown
## Toplantı Uzlaşı Kararı (3/3 Oybirliği — {N} Tur)
- **Nihai Karar:** <net, tek paragraf uzlaşı özeti>
- **Kapanan Kritik İtirazlar:** `OBJ-1` (<kim açtı, hangi mekanizmayla kapandı>), ...
- **Kabul Edilen Ödünleşimler & Riskler:** <kalan bilinçli ödünleşimler>
- **Sonraki Somut Adım:** <uygulama planı veya kullanıcı kararı>
```

---

## 3. Windows Hook Sürtünmesi Optimizasyonu

**Ölçülü v2.0 Taban Çizgisi (`reports/agwf-v2-acceptance/latency-benchmark.json:1508-1538,1650-1673`):**
- Codex Windows `pwsh.exe` başlatma tabanı = `743 ms p50` (`python_noop` = `750 ms p50`).
- Tam `v2_hook_shim.py` çağrısı = `1,293 ms p50 / 1,392 ms p95`.
- v2.0'da `PostToolUse`'ta hiç `matcher` olmadığı ve `PRE_MATCHER` tüm `mcp__.+` çağrılarını yakaladığı için her salt-okunur `Bash` çağrısı `Pre+Post ≈ 2.65s`, her `read_file`/`wait_agent`/`update_running_summary` çağrısı `Post ≈ 1.35–2.65s` ödüyordu.

### 3.1 3 Katmanlı Optimizasyon

#### Katman 1 — Token-Sınırlı, Rust `regex` Uyumlu `PRE_MATCHER` ve `POST_MATCHER` (`adapters/codex/install_hooks.py`)
Lookahead (`(?!...)`) kesinlikle kullanılmaz (Codex hook matcher motoru Rust `regex` tabanlıdır). MCP fiil eşleşmesi alt-dize kazalarını (`running` içindeki `run`, `read_json` içindeki `js`, `format` içindeki `rm`, `output` içindeki `put`, `get_settings` içindeki `set`) önlemek için **alt çizgi / kelime kenarı çapalıdır**:

- **`PRE_MATCHER`:**
```regex
^(?:(?:[\w.-]+[._]|collaboration)?(?:update_goal|spawn_agent|followup_task|send_message)|apply_patch|edit_file|write_file|create_file|Bash|exec_command|write_stdin|Agent|mcp__[^_]+(?:_[^_]+)*__(?:[A-Za-z0-9-]+_)*(?:write|edit|create|append|delete|replace|move|patch|apply|exec|run|js|shell|save|put|post|set|rm|remove|mkdir|touch|delegate|copy|rename|commit|checkout|reset|eval|truncate|chmod|push|deploy|install|update_(?:goal|file|doc|record|content|item|config|row|entry))(?:_[A-Za-z0-9-]+)*)$
```
- **`POST_MATCHER`** (yalnızca açık yazıcılar + spawn/followup yaşam döngüsü; `Bash`/`exec_command`/`write_stdin` yok, çıplak `update` yok):
```regex
^(?:(?:[\w.-]+[._]|collaboration)?(?:spawn_agent|followup_task)|apply_patch|edit_file|write_file|create_file|Agent|mcp__[^_]+(?:_[^_]+)*__(?:[A-Za-z0-9-]+_)*(?:write|edit|create|append|delete|replace|move|patch|apply|save|put|rm|remove|mkdir|touch|copy|rename|truncate|delegate|update_(?:file|doc|record|content|item|config|row|entry))(?:_[A-Za-z0-9-]+)*)$
```

- **`0 ms` Maliyete Düşen Araçlar:** `read_file`, `list_dir`, `wait_agent`, `list_agents`, `send_message_to_user_async`, `request_user_input_async`, `clock.sleep`, `mcp__agwf__*`, `mcp__codex_app__update_running_summary`, `mcp__foo__read_json`, `mcp__foo__get_settings`, `mcp__foo__format_output` (hem `Pre` hem `Post`'ta **0 ms**!) ve `PostToolUse` aşamasındaki `Bash`/`exec_command`/`write_stdin` (**0 ms**!).
- **Yakalanan Kritik Araçlar:** `mcp__cua_repl__js`, `mcp__t3_code_direct__delegate_task`, `mcp__files__write_file`, `mcp__native__update_goal`, `apply_patch`, `spawn_agent`, `followup_task`, `Bash` (`PreToolUse`).

#### Katman 2 — Doğrulanmış Salt-Okunur `Bash` Fast-Path (`skills/agent-workflow-v2-0/scripts/agwf_cli.py`)
- Mevcut `agwf_cli.py:15-20` en üstte `adapters.codex.hooks` import ettiği için salt okunur `Bash("git status")` bile `sqlite3`, `engine`, `watcher`, `debate`, `goal_bridge`, `usage_provider` yükleyerek `+543 ms` Python maliyeti öder.
- **v2.1 Optimizasyonu:**
  1. Ağır importlar (`CodexAdapter`, `OwnerWebSocket`, vb.) `agwf_cli.py` içinde lazy fonksiyonlara taşınır.
  2. `dispatch_hook` içinde `hook_event_name == "PreToolUse"` ve `tool_name.casefold()` `{"bash", "exec_command", "shell_command"}` (veya `.exec_command`) ise, ağır modüller/SQLite/`FileLock` açılmadan önce sırasıyla doğrulanır:
     - (a) `native_id(payload.get("session_id")) == thread` (UUID doğrulaması),
     - (b) `cwd` mutlak yolu ve `project` soy ağacı kontrolü (`check_ancestry` + `is_relative_to(project)`),
     - (c) `manifest.verify_tree()` (~2 ms C `hashlib` SHA-256 — `test_v2_packaging.py:145-152` kurcalama korumasını %100 korur!),
     - (d) stdlib `is_read_only_shell(cmd, own_command=launcher)` `True` ise anında `{}` döndür!
  3. **Ölçülebilir Kazanç:** Salt okunur `Bash` çağrılarında Python yükü `~540 ms -> ~20 ms`, toplam süre `~2.65s (Pre+Post) -> ~0.77s (yalnızca Pre fast-path)` (**~%71 hızlanma**); tüm `Bash`-dışı okumalarda **`0 ms` (%100 kazanç)**.

#### Katman 3 — Kanıtlı Güvenlik Ağı ve `.orca` 9/9 Koruması
- **Sıfır Güvenlik Gerilemesi Kanıtı:**
  - Alt ajanların tüm yetkisiz `Bash` yazmaları `PreToolUse` tarafından hâlâ anında engellenir; olası yan etkiler `SubagentStop`'ta (`engine.py:824`) yakalanır.
  - Kök ajanın `Bash` veya `write_stdin` üzerinden yaptığı gizli dosya yazmaları, `P0-1`'de kanıtlanan güvenlik ağıyla birebir aynı şekilde `Stop` (`engine.py:988` `_observe()` + `WorkspaceDiff.changed_paths()`) ve `complete` (`_delivery_audit`) tarafından deterministik yakalanır (`test_codex_hooks_and_escalation.py:138-149`).
  - Goal spin-loop sigortası `workspace_progress` sinyalini zaten `Stop` anında (`engine.py:1010`) değerlendirir.
- **`.orca` 9/9 ve `hooks.json` Güven Etkisi:**
  - `ORCA_INDEX` (`adapters/codex/install_hooks.py:19-22`) **%100 dokunulmaz** — tüm 9 `.orca` girişi aynı anahtar/hash/`trusted` durumunda kalır.
  - `v2_hook_shim.py` **byte-birebir** kalır -> değişmeyen 5 AGWF hook girişi güven kaybı yaşamaz.
  - Yalnızca matcher'ı güncellenen 2 AGWF girişi (`pre_tool_use:0:0` ve `post_tool_use:1:0`) kurulumda tek seferlik kullanıcı onayı ister.

---

## 4. Güncellenmiş ~1 Sayfalık `skills/agent-workflow-v2-0/SKILL.md` (v2.1) Taslağı ve Kapatılan Eleştiriler Tablosu

### 4.1 `skills/agent-workflow-v2-0/SKILL.md` (v2.1 Taslağı)

```markdown
---
name: agent-workflow-v2-0
description: Run AGWF v2.1 in Codex with on-demand subagents, proportional verification, explicit live 3/3 consensus meetings, and quota-safe delivery. Active per chat unless opted out.
---

# AGWF v2.1

New chats enable AGWF automatically in provisional **Fast** mode.
Explicit user commands (TAB-completable via `/agwf-*` or `$agwf-*`, also accepted as `AGWF <cmd>`):
- `agwf-on` (`AGWF on`): enable AGWF in this chat.
- `agwf-off` (`AGWF off`): disable AGWF in this chat.
- `agwf-status` (`AGWF status`): report in Turkish whether AGWF is ON or OFF in this chat (plus mode, plan, verification tier, and quota if active).
- `agwf-debate` (`AGWF debate`): the ONLY trigger for the Live 3/3 Consensus Meeting.
- `agwf-check` (`AGWF check`): force mandatory Tier 1 independent `verifier (xhigh)` review even on small edits.

Use the `agwf_*` MCP tools when available; otherwise use the absolute `AGWF_CMD` launcher injected by `SessionStart`. Keep the same run ID throughout. The main chat (`/root`) is the sole coordinator; there is no `coordinator` subagent.

## Modes and On-Demand Subagents

- **Fast** (default for all read-only questions, explanations, and casual prompts): Answer directly with **0 subagents** and no watcher.
- **Build** (any workspace mutation): Start explicitly with `start --mode build --objective "<task>" --files <paths>` (or escalate on mutation).
  - **Justified Empty Plan (`local_only`):** For small, cohesive tasks, record `rationale` with `tasks=[]` (`0` subagents) via `start` or `plan` (`agwf_plan`).
  - **Dynamic Revision (`plan` / `agwf_plan`):** Pass `expected_revision` to add, edit, or withdraw un-dispatched `pending` tasks without penalty (`withdrawn_tasks` never cause `INCOMPLETE_DELIVERY`). Active/completed tasks keep their `origin_plan_version` and receipts. Include `[AGWF_PLAN_REV:<V>]` in every `TaskGraph` `spawn_agent` message; stale revisions are denied.
  - **Parallel Workers & Ownership:** One writer per path (`claimed_writes` disjoint from `direct_writes`). Use `specialty`, `deliverable`, and `rationale` on canonical roles instead of new role files. Require concise worker reports (≤300 words: paths, hashes, contract deltas, defects). Run full test suites from `/root` when no delegated writer is active.
  - **Proportional Verification (Python-enforced):**
    - *Tier 0 (`local_ok`, 0 subagents):* Allowed only for clean-baseline Git edits of `≤2` files, cumulative `≤40` changed lines, `0` delegated `implementer`s, `0` sensitive paths, `0` deletions/renames, `0` deleted lines in `*test*`/`*spec*`, and no `high_stakes`/`require_verifier` flag. `complete` automatically seals a hash-verified snapshot.
    - *Tier 1 (`verifier_required`):* Mandatory `checkpoint` + independent `verifier` (`xhigh`, `fork_turns: "none"`) with bounded `verifier-context` (`diff`, paths, hashes, criteria, `test_summary`), then `complete`.
- **Debate — Live 3/3 Consensus Meeting (`agwf-debate` ONLY):** Never auto-start Debate on normal prompts. Start ONLY when the user runs `/agwf-debate` (`$agwf-debate` / `AGWF debate`) via `start --mode debate --objective "<topic>" [--max-rounds 4]`.
  1. Spawn 3 independent English peers (`fork_turns: "none"`, `[AGWF_DEBATE_ROUND:R1]`): `position-1` (`architect` `xhigh`), `position-2` (`researcher` `medium`, or `verifier` `xhigh` only if `high_stakes` and quota `≥25%`), `position-3` (`researcher` `medium`).
  2. Run an event-driven `wait_agent` loop: emit a 1–2 line **live Turkish `commentary`** update immediately as each agent finishes.
  3. R1 (≤400w) produces blind theses + `NEW_OBJ:` concerns (no R1 exit). At every `ROUND_GATE`, call `debate-round-gate --summary "<English ≤600w>" --minutes-tr "<Turkish ≤250w>"` and post the Turkish round digest in `commentary`.
  4. Rk (`k ≥ 2`, ≤350w via `followup_task`) uses structured English ballots (`PROPOSAL_REV`, `VOTE`, `ADDRESSED_OBJECTIONS`, `CLOSED_OBJ`/`CHANGED_BY`, `NEW_OBJ`, `KEY_RATIONALE`). Only the raising slot may close its Python-assigned `OBJ-N`. Invalid ballots allow at most 1 repair `followup_task`.
  5. Repeat until **3/3 unanimous agreement with 0 open `OBJ-N`**, then deliver the final Turkish consensus synthesis and call `complete`. On stagnation or `max_rounds` cap (`DEADLOCK_DECISION`), alert the user (via `send_message_to_user_async` if available) and call `pause-decision`.

## Delivery, Quota, and Role Policy

- Any missing agent, missing Tier 1 review, unconfirmed ballot failure, or output hash drift forces `INCOMPLETE_DELIVERY:` as the very first sentence listing every gap.
- Dispatch requires healthy quota telemetry. Warn and confirm before dispatch (and before any Debate round `k+1`) if 5h remaining `<15%` or projected margin `≤10%`. Checkpoint at `≤20%`; halt at `≤10%`. Pause blocked Decisions/Goals only with `pause-decision --question "<question>"`.
- **Roles:** `architect`, `verifier` -> `xhigh`; `implementer`, `researcher` -> `medium` (`gpt-6.2-sol` / `gpt-6.2-astra`). `limit_watcher` -> `gpt-6.1-terra`/`medium` (policy-reserved, never auto-spawned). `none`/`minimal`/`low` and automatic fallback are prohibited. Use English with peers and Turkish with the user.
```

*(Toplam ~38 satır / ~1 sayfa — Sıfır-Komut UX değişmezi korunur.)*

### 4.2 Kapatılan Eleştiriler Tablosu (`#26–#31`)

| # | Eleştiri / Bulgu (`#seq`) | Etki & Risk | Kilitlenen v2.1 Çözümü |
| :--- | :--- | :--- | :--- |
| **B1** | `Build`-modu `Bash` test-runner kilitlenmesi + `_BUILD` otomatik regex'i (`#27`, `#28`) | `pytest`/`unittest`/`npm test` reddediliyordu; `"e-posta yaz"` yanlışlıkla watcher açıyordu. | `_DEBATE` ve `_BUILD` regex'leri silindi (`UserPromptSubmit` daima `Fast`). Aktif/claimed delegated yazıcı yokken `/root` `Bash` `uncertain_write` izinli; tüm subagentlara ve aktif yazıcı varken `/root`'a katı DENY; salt okunur `git show` eklendi. |
| **B2A** | `SubagentStop` içinde `ValueError` fırlatılmasının `followup_intents`'i kalıcı kilitlemesi + `debate_rounds` `immutable=True` anahtar çakışması (`#27`, `#28`, `#29`, `#30`) | Format hatalı ilk oyda toplantı geri dönülmez şekilde kilitleniyordu; onarım denemesi `"record already sealed"` hatası veriyordu. | Hatalı oyda `ValueError` fırlatılmaz; `f"{round_name}:{slot}:invalid:{attempt}"` değişmez denetim kaydı yazılır, `followup_intents` serbest bırakılır, slot/tur başına en fazla 1 onarım `followup_task` izni verilir. |
| **B2B** | `engine.py`/`debate.py` içinde sabit `"R2"` ve düz `followups` varsayımı (`#27`, `#28`) | `R3+` turları `SubagentStart` yokluğunda çözülemiyor, eski `turn_id` yakalanamıyordu. | `current_round: int`, tur-anahtarlı `followup_intents_by_round` / `followups_by_round`, tüm `k >= 2` turlarında `start is None` çözümü, tüm önceki turlara karşı `turn_id` benzersizliği ve `R(k-1)` `output_hash` kıyaslaması. |
| **B2C** | Sahte uzlaşı (sycophancy), slug yeniden adlandırma hilesi ve çok turlu kota yanması (`#27`, `#28`, `#29`, `#30`) | Ajanlar slug adını değiştirip stagnation'ı atlatabiliyor veya R1 onayıyla R3'te kota tabanını delebiliyordu. | Python atamalı monotonik `OBJ-1..N` defteri (yalnızca açan slot somut kanıtla kapatır), ilerleme tabanlı stagnation (`k >= 3`), `max_rounds=4` (`2..5`), tur-başı `debate_round_cost=4/6` preflight ve `quota_confirmed_round` / `pending_quota_round`. |
| **B2D** | Canlı Türkçe yayın mekanizması belirsizliği (`#26`, `#27`, `#28`) | Yalnızca tur sonunda özet vermek gerçek zamanlı şeffaflığı azaltıyordu. | Olay-güdümlü `wait_agent` döngüsü + her ajan bitişinde anında `commentary` (0 ms hook) + `debate-round-gate --minutes-tr` kalıcı SQLite tutanağı + acil durumlarda `send_message_to_user_async`. |
| **B3** | Plan revizyonunda tamamlanmış görev makbuzunun silinmesi (`plan_version` filtresi), `dispatch_admissions` eksiği, Debate token çatışması ve `direct_writes` çakışması (`#27`, `#28`, `#29`, `#30`) | `pending` görev çekildiğinde `done` görev `unconfirmed` oluyordu; `claimed_pending_native` görev silinebiliyordu; kirli dosya devri yarışıyordu. | Taşınan görevlerde `origin_plan_version` korunur (`_audit` ve `SubagentStop` bunu kullanır); `TaskGraph._install()` `dispatch_admissions` kontrol eder; `[AGWF_PLAN_REV:<V>]` vs `[AGWF_DEBATE_ROUND:R1]` ayrılır; `revise_plan` `direct_writes` ayrıklığını ve kirli dosya devir yasağını uygular. |
| **B4** | Tier 0 hassas yol eksikleri, `assert x==y -> assert True` hilesi, `WorkspaceDiff` satır sayacı eksiği ve denetim izi (`#27`, `#28`, `#29`, `#30`) | Test zayıflatma veya kritik yapılandırma/ödeme değişiklikleri Tier 0'a sızabilirdi; non-Git veya kirli baseline ölçülemiyordu. | Genişletilmiş değiştirilemez hassas desen listesi; `*test*`/`*spec*` için `deleted > 0 -> Tier 1`; dosya rename reddi; temiz-baseline Git `diff_stats()` (kirli/non-Git fail-closed -> Tier 1); Tier 0 `complete` içi `metadata_only=False` hash snapshot. |
| **B5** | `PRE_MATCHER`/`POST_MATCHER` alt-dize yanlış eşleşmeleri (`update_running_summary` içinde `run`, `read_json` içinde `js` vb.) ve fast-path doğrulama eksiği (`#27`, `#28`, `#29`, `#30`) | `update_running_summary` hâlâ ~2.6s ödüyordu; `delegate_task` kaçıyordu; fast-path kurcalama testini (`test_v2_packaging.py:145-152`) kırabilirdi. | Alt-çizgi/kenar çapalı Rust-safe regex'ler + pozitif/negatif birim test tablosu; `agwf_cli.py` lazy import + `session_id`/`cwd`/`manifest.verify_tree()`/`is_read_only_shell` doğrulamalı fast-path. |
| **B6** | Canlı `v2.0 -> v2.1` yükseltme tavuk-yumurta çökmesi, `v2.1 -> v2.0` geri alma eksiği, zincirli `_rollback_trust` ve ortak `state.sqlite` şema kilidi (`#27`, `#28`, `#29`, `#30`) | Canlı `agwf_v2.py` `version=="2.0"` sabiti yüzünden `2.1` yayınını reddediyordu; `SCHEMA_VERSION` artarsa pinned v2.0 sohbetleri çökerdi. | 4 adımlı güvenli yükseltme sırası; `re.fullmatch(r"2\.\d+", version)`; `rollback --to-release <sha>` + `_hook_backup(..., allow_v2=True)`; zincirli `.trust.json` destekli `_rollback_trust`; `SCHEMA_VERSION = 3` sabit. |

---

## 5. Kod Değişiklik Haritası, Test Planı ve Yükseltme Adımları (v2.0 → v2.1)

### 5.1 Dokunulacak Tam Dosyalar

| Katman | Dosya | Kesin Değişiklik Özeti |
| :--- | :--- | :--- |
| **`agwf_core/`** *(17 modül sayısı sabit, stdlib-only, Codex/model sabiti 0)* | `agwf_core/tasks.py` | `TaskSpec` opsiyonel alanları (`specialty`, `deliverable`, `rationale`, `review_required`); `role=="coordinator"` reddi; `TaskGraph.install()` / `revise()` içinde `origin_plan_version` koruyarak `running`/`done`/`dispatch_admissions` taşıma, `withdrawn_tasks` kaydı, `dispatch_admissions` kilidi. |
| | `agwf_core/delivery.py` | `VerificationPolicy` (Tier 0 vs Tier 1, genişletilmiş immutable hassas desenler, `*test*`/`*spec*` `deleted > 0`, rename/delete/binary/dirty-baseline/non-Git -> Tier 1); `audit_delivery()` Tier 0 (`local_ok`) vs Tier 1 (`verifier_required`) ayrımı ve `verification_tier` / `verification_reasons` raporlaması. |
| | `agwf_core/debate.py` | `DebateStage` çok turlu refaktör (`ROUND_ACTIVE`, `ROUND_GATE`, `DEADLOCK_DECISION`, `SYNTHESIS`, `COMPLETE`, `INCOMPLETE_DELIVERY`), `current_round: int`, `max_rounds` (`4` varsayılan, `2..5`), Python monotonik `OBJ-1..N` defteri, yapısal ballot parser, raiser-only closure, ilerleme tabanlı stagnation algılayıcısı, non-wedging `ballot_status`/`ballot_errors`, tüm önceki turlara karşı `turn_id` ve `R(k-1)` `output_hash` kontrolü, `minutes_tr` saklama. |
| | `agwf_core/quota.py` | `QuotaPolicy`'ye `debate_round_cost: float = 4.0` ve `debate_high_stakes_round_cost: float = 6.0` eklenmesi + tur-başı `debate_round_preflight()` yardımcısı. |
| | `agwf_core/engine.py` | `revise_plan(run_id, tasks, *, rationale, expected_revision, direct_writes=None)` (`direct_writes` ayrıklık + kirli dosya devir koruması + `plan_state`); `start` içine `rationale`, `require_verifier`, `max_rounds`; `debate_round_gate(run_id, summary, minutes_tr)` + geriye dönük uyumlu `debate_mid_gate` sarmalayıcısı; `followup_intents_by_round` & `followups_by_round`; `record_subagent_stop` non-wedging ballot onarımı (`f"{round_name}:{slot}:invalid:{attempt}"`), `R3+` `start is None` çözümü, `origin_plan_version` eşleşmesi; `PreToolUse` `[AGWF_PLAN_REV:<V>]` vs `[AGWF_DEBATE_ROUND:R1]` ve `dispatch_admissions` kilidi; `quota_confirmed_round` & `pending_quota_round`; `complete` içinde Tier 0 `metadata_only=False` otomatik snapshot; `SCHEMA_VERSION = 3` korunarak tüm yeni alanlar JSON blob'larında `.get()` varsayılanlarıyla saklanır. |
| | `agwf_core/schemas.py` | `additionalProperties: False` korunarak `_TASK` genişletmesi, `agwf_start` (`rationale`, `require_verifier`, `max_rounds`), yeni **`agwf_plan`** ve **`agwf_debate_round_gate`** şemaları (toplam 8 MCP aracı). |
| **`agwf_mcp/`** | `agwf_mcp/server.py` | `_DESCRIPTIONS` içine `agwf_plan` ve `agwf_debate_round_gate` eklenmesi, `serverInfo.version = "2.1"` — **`<= 150` satır sınırı** (`test_mcp_server.py:64`) korunur. |
| **`adapters/codex/`** | `adapters/codex/policy.py` | `"coordinator"` `ROLE_POLICY`'den çıkarılır (5 rol kalır). |
| | `adapters/codex/roles/coordinator.toml` ve `roles/coordinator/*` | **SİLİNİR.** |
| | `adapters/codex/roles/implementer/SKILL.md` | İşçilerin yalnızca `claimed_writes` dosyalarını düzenleyip salt-okunur kontrol yapacağı, tam testlerin `/root` tarafından koşulup `test_summary` ile `verifier`'a verileceği netleştirilir. |
| | `adapters/codex/hooks.py` | `_BUILD` ve `_DEBATE` regex'leri silinir (`classify_intent` daima `Mode.FAST`); eski `_OPT_OUT`/`_OPT_IN`/`_STATUS` (`kapat`/`disable`/`aç`/`enable`/`durum`) silinip yalnızca 5 kesin komut (`agwf-on`, `agwf-off`, `agwf-status`, `agwf-debate`, `agwf-check` — `/`, `$` ve `AGWF <cmd>` biçimleri) eklenir (`agwf-status` kapalıyken de net Türkçe durum döner; `agwf-check` `require_verifier=True` işaretler; `agwf-debate` toplantı bağlamı enjekte eder); `PreToolUse` `uncertain_write` kuralı (subagentlara ve aktif/claimed delegated writer varken root'a DENY, aksi halde root `Bash` test-runner'a izin); `[AGWF_PLAN_REV:<V>]` / `[AGWF_DEBATE_ROUND:R1]` token iletimi; `SubagentStop` non-wedging ballot yanıtı. |
| | `adapters/codex/workspace_diff.py` | `own_command` allowlist'ine `plan|debate-round-gate` eklenmesi; salt okunur `git show` (`--output=` hariç) izni; objektif `WorkspaceDiff.diff_stats()` (temiz-baseline Git `numstat` + untracked binary/satır sayımı + `D`/`R`/kirli-baseline/non-Git fail-closed). |
| | `adapters/codex/install_hooks.py` | Token-sınırlı Rust-safe `PRE_MATCHER` ve yeni `POST_MATCHER` (`_declaration` içinde `PostToolUse`'a atanır); `ORCA_INDEX` 9/9 değişmez. |
| **`skills/` & `tooling/`** | `skills/agent-workflow-v2-0/SKILL.md` | Bölüm 4.1'deki ~1 sayfalık v2.1 kılavuzuyla güncellenir. |
| | `skills/agent-workflow-v2-0/candidate-profile.json` | `"version": "2.1"` (`"identity": "agent-workflow-v2-0"` ve `"namespace"` sabit). |
| | `skills/agent-workflow-v2-0/scripts/agwf_cli.py` | Zorunlu `verifier` enjeksiyonu (`189-191`) kaldırılır; `2.0` sabit kontrolleri `re.fullmatch(r"2\.\d+", ...)` yapılır; `plan` ve `debate-round-gate` CLI komutları (`debate-mid-gate` alias korunur) eklenir; ağır importlar lazy'ye taşınıp doğrulanmış salt-okunur `Bash` `PreToolUse` fast-path'i (`session_id` + `cwd` + `manifest.verify_tree()` + `is_read_only_shell`) uygulanır. |
| | `skills/agent-workflow-current/scripts/agwf_v2.py` | `version == "2.0"` kontrolleri (`133, 164, 173`) `re.fullmatch(r"2\.\d+", ...)` olur; `command` seçeneklerine `plan` ve `debate-round-gate` eklenir; `rollback --to-release <sha256>` eklenir; `_hook_backup(..., allow_v2=False)` (`to-release` için `True`, `v1.1` için `False`) ve zincirli `.trust.json` destekli `_rollback_trust()` düzeltilir. |
| | `skills/agent-workflow-current/SKILL.md` | Satır 10'daki `v2.0` ifadesi `v2.x` / `v2.1` uyumlu güncellenir (v1.1 bölümü dokunulmaz). |
| | `tooling/build-v2.py` | Satır 18: `VERSION = "2.1"` (`IDENTITY = "agent-workflow-v2-0"` sabit) + TAB tamamlama için 5 hafif komut sarmalayıcısının (`agwf-on`, `agwf-off`, `agwf-status`, `agwf-debate`, `agwf-check`) hem `prompts/` (`/agwf-*`) hem `skills/` (`$agwf-*`) kurulum şablonlarının paketlenmesi (testlerde izole temp home ile doğrulanır). |

### 5.2 Kesinlikle Dokunulmayacak Dosyalar ve Sınırlar
- `skills/agent-workflow-v1-1/**` (427 v1.1 testi dahil) — **0 değişiklik**.
- `skills/agent-workflow-current/scripts/route.py` — **byte-birebir** (`test_coexistence_and_rollback.py:90-95`).
- `skills/agent-workflow-current/scripts/v2_hook_shim.py` — **byte-birebir** (mevcut 5 hook güven kaydını korur).
- `tooling/tests/**` — **0 değişiklik**.
- `agwf_core/store.py` içinde `SCHEMA_VERSION = 3` — **asla artırılmaz**.
- Geliştirme ve doğrulama aşamasında canlı `C:\Users\Doruk\.codex\` — **asla dokunulmaz** (tüm testler izole `tempfile` sandbox'ında çalışır; canlı yükseltme yalnızca onaylı final adımdır).

### 5.3 Güncellenecek Mevcut Testler ve Yeni Regresyon / Kaos Testleri (`tests/v2/`)

#### Güncellenecek Mevcut Testler
1. `tests/v2/test_codex_policy_discovery.py`: 5-rol beklentisi + `coordinator` rolünün `validate()` ve `instructions()` tarafından reddedildiğini doğrula.
2. `tests/v2/test_v2_packaging.py`: `candidate-profile.json` sürüm beklentisi `"2.1"`; fast-path aktifken `test_pinned_imports_reject_changed_code_before_execution` (`engine.py` kurcalama) testinin hâlâ `deny` verdiğini doğrula.
3. `tests/v2/test_coexistence_and_rollback.py`: `127-128`'de watcher'ı eski `_DEBATE` regex'i yerine açık `start --mode debate` ile başlat.
4. `tests/v2/test_mcp_server.py`: 8 aracın (`agwf_plan`, `agwf_debate_round_gate` dahil) `tools/list` + `tools/call` gidiş-dönüşü ve `server.py <= 150` satır sınırı.
5. `tests/v2/test_codex_debate_and_delivery.py` & `tests/v2/test_core_debate_delivery.py`: Çok turlu `DebateStage` + `debate_round_gate` ve `debate_mid_gate` geriye dönük uyumluluk alias'ı.

#### Eklenecek Yeni Regresyon ve Kaos Testleri
1. **Sıfır-Gereksiz-Tetikleme & `Build` Test-Runner Testleri (`test_codex_hooks_and_escalation.py`):**
   - `"incele"`, `"compare"`, `"bana e-posta yaz"`, `"bu cümleyi düzelt"` -> `UserPromptSubmit` her zaman `Mode.FAST`, `0` watcher, `0` kota duraklatması.
   - `Build` modunda aktif/claimed delegated writer yokken `/root` `Bash("pytest -q")` ve `Bash("git show HEAD:README.md")` **izinli**; delegated `implementer` `running` veya `claimed_pending_native` iken `/root` `Bash("pytest -q")` **DENY**; herhangi bir subagent `Bash("pytest -q")` **DENY**.
2. **P1.5 Dinamik Plan Revizyonu ve Makbuz Koruma Testleri (`test_core_modes_tasks_checkpoint.py`, `test_core_decision_hold_engine.py`):**
   - Gerekçeli boş plan (`local_only`, `tasks=[]`, `rationale`) + `0` alt ajanla Tier 0 başarılı tamamlama.
   - `Task A` `done` (veya `running`) iken `revise_plan(expected_revision=1)` ile sevk edilmemiş `Task B` geri çekilir (`V=2`, `withdrawn_tasks` kaydı): `Task A`'nın `origin_plan_version=1` makbuzu silinmez, `SubagentStop` ve `_audit()` hatasız geçer, `INCOMPLETE_DELIVERY` tetiklenmez.
   - `expected_revision` uyuşmazlığı reddi; `dispatch_admissions` (`claimed_pending_native`) görevini geri çekme reddi; eski `[AGWF_PLAN_REV:1]` `PreToolUse` reddi (aynı görev `V=3`'te geri eklense bile!); `direct_writes` çakışma ve checkpoint'siz kirli dosya devir reddi.
3. **Objektif Python Tier 0 / Tier 1 Doğrulama Kapısı Testleri (`test_core_debate_delivery.py`, `test_codex_hooks_and_escalation.py`):**
   - Temiz-baseline Git reposunda `<=2` dosya, `<=40` satır, hassas yol yok, `0` implementer -> Tier 0 (`local_ok`), `complete` otomatik `metadata_only=False` hash checkpoint üretir ve `exit_code=0` döner.
   - Tier 1 yükseltme matrisi (her biri bağımsız `exit_code=2` + `independent verifier` eksikliği üretmeli): 3 dosya; 41 satır (2 tura bölünmüş 21+20 kümülatif dahil!); hassas yol (`auth.py`, `config.toml`, `scripts/x.py`, `hooks.json`); dosya silme; dosya rename; binary dosya; `*test*` dosyasında `assert x==y -> assert True` (`deleted == 1, added == 1`); saf test eklemesi (`deleted == 0, added == 5`) -> Tier 0 kalır!; baseline'da zaten kirli dosya -> fail-closed Tier 1; non-Git dizin -> fail-closed Tier 1; `delegated implementer` -> Tier 1; `high_stakes=True` veya `require_verifier=True` -> Tier 1.
4. **Debate v2.1 3/3 Uzlaşı & Kaos Testleri (`test_core_debate_delivery.py`, `test_codex_debate_and_delivery.py`):**
   - `R1 -> GATE_1 -> R2 -> GATE_2 -> R3 -> GATE_3 -> SYNTHESIS -> COMPLETE` (3. turda 3/3 oybirliği, `[AGWF_DEBATE_ROUND:R1]`, `OBJ-1..N` yalnızca açan slot tarafından kapanır, `minutes_tr` SQLite'ta kalıcı).
   - Non-wedging `SubagentStop`: hatalı ballot -> `R2:position-2:invalid:1` mühürlenir, `followup_intents_by_round` serbest kalır -> 1 onarım `followup_task` başarılı olursa `R2:position-2` mühürlenir; 2. hata -> `INCOMPLETE_DELIVERY`.
   - Sycophancy & Stagnation: başka slotun `OBJ-1`'ini kapatmaya çalışması reddedilir; içi boş `CHANGED_BY` reddedilir; `R3`'te yeni slug/paraphrase ile 0 net ilerleme -> `DEADLOCK_DECISION` -> `pause_decision` (`awaiting_user_decision`); `max_rounds=4` dolduğunda `DEADLOCK_DECISION`.
   - Tur-başı kota kapısı: `R1`'de %14 ile onaylanan koşu `R3` girişinde `remaining - next_round_cost <= 10%` görürse `quota_confirmed_round != 3` nedeniyle yeniden `awaiting_quota_confirm` bekler; `<=10%` tabanında `QUOTA_WAIT` + `INCOMPLETE_DELIVERY`.
5. **Hook Matcher Tablosu, Fast-Path Performans ve `v2.0 ↔ v2.1` Birlikte Yaşama / Geri Alma Testleri (`test_codex_install_hooks_orca.py`, `test_coexistence_and_rollback.py`):**
   - `PRE_MATCHER` ve `POST_MATCHER` pozitif/negatif test tablosu:
     - Pozitif eşleşme: `mcp__cua_repl__js`, `mcp__t3_code_direct__delegate_task`, `mcp__files__write_file`, `mcp__native__update_goal`, `apply_patch`, `collaboration.spawn_agent`, `collaboration.followup_task`.
     - Sıfır-yük negatif eşleşme: `mcp__codex_app__update_running_summary`, `mcp__foo__read_json`, `mcp__foo__get_settings`, `mcp__foo__format_output`, `mcp__agwf__agwf_status`, `mcp__agwf__agwf_plan`, `read_file`, `wait_agent`, `list_agents`, `send_message_to_user_async`, ayrıca `POST_MATCHER` üzerinde `Bash`/`exec_command`/`write_stdin`.
   - Aynı proje `state.sqlite` (`SCHEMA_VERSION = 3`) içinde pinned `v2.0` sohbeti + yeni `v2.1` sohbetinin çakışmasız birlikte çalışması!
   - `v2.0 -> v2.1` canlı yükseltme simülasyonu + `rollback --to-release <v2.0-sha> --restore-hooks` (`allow_v2=True`) + `v2.1 -> v1.1` zincirli `_rollback_trust` ile orijinal `v1.1` onay hash'lerinin ve 9/9 `.orca` girişlerinin eksiksiz geri yüklenmesi.

### 5.4 Doğrulama Komutları (Worktree İçinde)

```powershell
# 1. Tüm v2.1 birim, entegrasyon, AST yalıtım, MCP ve paketleme testleri
python -X utf8 -B -m unittest discover -s tests/v2 -p "test_*.py" -v

# 2. v1.1 geriye dönük tam regresyon (427 test — dokunulmamış olmalı)
python -X utf8 -B -m unittest discover -s skills/agent-workflow-v1-1/tests -p "test_*.py"

# 3. Mevcut tooling testleri (dokunulmamış olmalı)
python -X utf8 -B -m unittest discover -s tooling/tests -p "test_*.py"

# 4. Deterministik v2.1 paket derleme doğrulaması
python -X utf8 -B tooling/build-v2.py --check-determinism

# 5. (Opsiyonel — Windows Codex App Server ortamında) Canlı loopback + .orca 9/9 güven testi
python -X utf8 -B -m unittest tests/v2/test_codex_install_hooks_orca.py tests/v2/test_coexistence_and_rollback.py -v
```

### 5.5 Canlı `v2.0 → v2.1` Yükseltme ve Geri Alma Prosedürü (Tavuk-Yumurta Çökmesi Olmadan)

> [!CAUTION]
> Aşağıdaki canlı `~/.codex/` adımları **yalnızca** kod ve tüm testler geçtikten sonra kullanıcı onayıyla çalıştırılır.

1. **Deterministik Paket Derleme:**
   ```powershell
   python -X utf8 -B tooling/build-v2.py --check-determinism
   python -X utf8 -B tooling/build-v2.py --output <BUILD_DIR>
   ```
2. **Önce Stable Launcher Güncelleme (`agwf_v2.py` + `SKILL.md`):**
   - `<BUILD_DIR>/stable/agwf_v2.py` -> `~/.codex/skills/agent-workflow-current/scripts/agwf_v2.py`
   - `<BUILD_DIR>/stable/SKILL.md` -> `~/.codex/skills/agent-workflow-current/SKILL.md`
   - **`v2_hook_shim.py` değiştirilmez (byte-birebir)** -> mevcut 5 AGWF hook onayı korunur. *(Eski `agwf_v2.py` `version=="2.0"` sabiti yüzünden önce güncellenmezse `publish` çöker!)*
3. **v2.1 Yayınlama ve Etkinleştirme:**
   ```powershell
   python -I -X utf8 -B "$env:USERPROFILE\.codex\skills\agent-workflow-current\scripts\agwf_v2.py" publish --package "<BUILD_DIR>\agent-workflow-v2-0" --receipt "<BUILD_DIR>\build-receipt.json" --activate
   ```
   - Açık `v2.0` sohbetleri `run-binding.json` üzerinden immutable `versions/<v2.0-sha>` paketinde pinli kalır; yeni sohbetler `current.json` üzerinden `versions/<v2.1-sha>` alır.
4. **Hook Matcher Güncelleme (`install_hooks`):**
   - `install_hooks(home, python, shim, owner=owner, project=project)` yalnızca `pre_tool_use:0:0` ve `post_tool_use:1:0` matcher'larını günceller ve yeni `.bak` + `.trust.json` yedeği yazar.
   - Tüm **9/9 `.orca`** ve diğer **5 AGWF** hook girişi `trusted` kalır; kullanıcı yalnızca güncellenen 2 AGWF girişini tek seferlik onaylar.
- **Geri Alma (Rollback):**
  - **`v2.1 → v2.0`:** `agwf_v2.py rollback --to-release <v2.0-manifest-sha256> --restore-hooks --hooks-backup <v2.0-pre-upgrade-bak>` (immutably saklı `v2.0` paketini anında geri etkinleştirir, aktif `v2.1` watcher'larını durdurur).
  - **`v2.1 → v1.1`:** `agwf_v2.py rollback --restore-hooks` (zincirli `_rollback_trust` ile orijinal pre-v2 `hooks.json` ve `config.toml` onaylarını eksiksiz geri yükler).

---

## 6. Codex'e Doğrudan Yapıştırılacak Kısa Goal Promptu

*(Tüm ayrıntılı dosya, şema, test ve kabul şartları bu dokümanın 1–5. bölümlerinde tanımlı olduğu için Goal promptu kasıtlı olarak kısa tutulmuştur; Codex bu dosyayı doğrudan okuyup uygulayacaktır.)*

```text
C:\Users\Doruk\.codex\worktrees\99cb\agent-workflow reposunda (branch agwf/v2-0 @ 1f9e4ea) C:\Users\Doruk\.gemini\antigravity\brain\fd4b16bc-b918-4a06-a520-7e442cbcb666\agwf-v2-1-subagents-plan.md planının 1–5. bölümlerini eksiksiz uygulayarak AGWF v2.1 sürümünü geliştir.
Sınırlar: canlı C:\Users\Doruk\.codex\ dizinine, skills/agent-workflow-v1-1/**, route.py, v2_hook_shim.py ve tooling/tests/** dosyalarına DOKUNMA; agwf_core/ tam 17 stdlib modül, SCHEMA_VERSION=3 sabit ve agwf_mcp/server.py ≤150 satır kalsın.
Bölüm 5.3'teki tüm mevcut/yeni regresyon ve kaos testlerini yaz; Bölüm 5.4'teki 4 doğrulama komutunun (tests/v2, v1.1, tooling/tests, build-v2.py --check-determinism) tamamı %100 geçmeden bitirme.
Sonuçta değişen dosyaları, test sayılarını, deterministik manifest_sha256 değerini ve varsa kalan notları Türkçe özetle.
```
