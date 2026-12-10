# AGWF v1.1 vs AGWF v2.0 — Kanıta Dayalı, Acımasız Teknik Karşılaştırma

> **Denetim Kapsamı & Yöntem:** Bu rapor salt okunur denetim bulgularına (`@v1-analyst` **#19**, `@v2-analyst` **#20**) ve doğrudan depo doğrulamalarına (`reports/agwf-v2-acceptance/latency-benchmark.json`, `acceptance-matrix.json`, `agwf_core/engine.py`) dayanır.  
> **İncelenen Sürümler:** AGWF v1.1 (`99cb` tabanı @ `1f9e4ea` ve en güncel P1.5 dalı @ `3dfd957`) ↔ AGWF v2.0 (`99cb`, dal `agwf/v2-0` @ `1f9e4ea`).  
> **Kabul & Canlı Durum Notu:** v2.0 izole Desktop `CODEX_HOME` üzerinde **8/8 işlevsel PASS + 538/538 regresyon PASS** almış, Windows gecikme eşiğinde **`ACCEPTED_WITH_LIMITATION`** olarak kabul edilmiştir. Ardından canlı `~/.codex/` geçişi (`.orca` 9/9 indeksi korunarak ve yedek alınarak) yapılmıştır; ilk yeni Codex sohbetinde 7 hook için tek seferlik güven onayı + kanarya gözlemi kalmıştır.

---

## Yönetici Özeti (Tek Bakışta)

| Metrik / Boyut | AGWF v1.1 (99cb → P1.5) | AGWF v2.0 (`agwf/v2-0`) | Net Yön & Dürüst Değerlendirme |
| :--- | :--- | :--- | :--- |
| **Çalışma Zamanı Python LOC** | `6,635` (99cb) → `7,595` (P1.5) *(testler hariç; toplam `13,470` → `14,430`)* | **`6,164` LOC** *(test + tooling dahil `9,549` LOC)* | **v2.0 daha küçük ve modüler**, fakat v1.1'de olmayan 7-hook + SQLite + MCP yüzeyi yönetiyor. |
| **En Büyük Tekil Dosya** | `workflow.py`: `2,268` → **`2,391` LOC** | `engine.py`: **`1,044` LOC** | **v2.0 daha temiz**, ancak `engine.py` hâlâ 1.000+ satırlık bir facade. |
| **LLM Protokol / Prompt Yükü** | `SKILL.md` (`65–67` satır) + `references/` (`15,035–15,893` kelime, **`111–117 KB`**) | `SKILL.md`: **`37` satır, `481` kelime, `3,215` bayt** (`0` harici referans) | **v2.0 ezici üstün (%97+ metin azalması)**; LLM bağlamı serbest kalıyor. |
| **Aktivasyon & UX** | Katı **opt-in** (`$agent-workflow-v1-1` + uzun flag zinciri + 9+ CLI adımı) | **Zero-command opt-out** (varsayılan açık; `"AGWF kapat"`) | **Üretim işlerinde v2.0 ezici**, gündelik sohbette opt-out sürtünmesi var. |
| **Orkestrasyon Kontrolü** | Bant içi LLM hafızası + kendi bildirdiği makbuzlar | **7 native Codex hook** + Python runtime + 6 MCP aracı | **v2.0 deterministik zorlama**, v1.1 güvene dayalı ("honor system"). |
| **Kota & Daemon Güvenilirliği** | `%25/%20`, 2 ayrı daemon, LLM unutursa `usage_receipt_expired` çöküşü | `%20/%10/<%15+marj`, tek epoch-bound `Watcher` + lock-isolated `UsageFetcher` | **v2.0 mimari olarak üstün**; mid-debate R1→R2 kapısı eklendi. |
| **Spin-Loop Koruması** | Yok (`OLAY.md`: 4 dk'da **31 boş tur, `8.27M` token** israfı) | `awaiting_user_decision` + **2-turluk senkron `Stop` devre kesici** | **v2.0 hayat kurtarıcı**; aynı olayın tekrarını yapısal olarak engeller. |
| **Çoklu Ajan & Eksik Teslim** | Prompt kuralı; 2. ajan başlamazsa **sessiz eksik teslim** | 3-ajan `R1→MidGate→R2→R3` makinesi + sert `INCOMPLETE_DELIVERY` kapısı | **v2.0 kesin üstün**; tek ajan kaybında bile teslimatı bloklar. |
| **Durum & Kilitleme** | Düz JSON + `O_EXCL` dosya kilitleri | **SQLite WAL** (`BEGIN IMMEDIATE`) + **OS advisory lock** (`unlink` yok) | **v2.0 çok daha sağlam**; Windows dosya yarışlarına karşı dayanıklı. |
| **Windows Hook Gecikmesi (Gerçek)** | Çekirdek: **0 hook** (`0 ms`); P1.5 guard: **2 dar hook** (araç çağrısına `0 ms`) | **7 hook**: sıcak `0.61–68.7 ms`, **gerçek `pwsh` p95: `1,392–1,467 ms`/olay** (**`+632–759 ms`** ek yük) | **v1.1 açık ara daha hızlı!** v2.0 Windows'ta araç çağrısı başına **`~2.6–2.9 sn`** vergi öder. |
| **Test Kapsamı** | `343` (99cb) / `352` (P1.5) + `125` tooling = `468–477` test | `70` v2 + `343` v1.1 + `125` tooling = **`538/538` PASS** | **v2.0 tam regresyon korumalı**, fakat v2 birim/entegrasyon test sayısı henüz v1.1'in ~%20'si. |

---

## Mimari Dönüşüm: Önce (v1.1) vs Sonra (v2.0)

```mermaid
flowchart LR
    subgraph V1["AGWF v1.1 (Bant İçi LLM + Monolit)"]
        U1["Kullanıcı ($agent-workflow-v1-1)"] --> LLM1["Codex LLM (117 KB Protokol Yükü)"]
        LLM1 -->|"9+ manuel CLI + uzun flagler"| CAND["candidate.py (960 LOC)"]
        CAND --> WF["workflow.py Monolit (2,391 LOC)"]
        WF --> JSON1["Düz JSON + O_EXCL Lock"]
        CAND --> MON["Daemon 1: monitor.py (1,268 LOC)"]
        LLM1 -.->|"LLM unutursa çöker"| UREF["Daemon 2: usage_refresh.py (122 LOC)"]
        UREF --> MON
        H1["0 Çekirdek / 2 Dar P1.5 Hook"] -.->|"Sadece update_goal"| LLM1
    end

    subgraph V2["AGWF v2.0 (Çekirdek + Adaptör + 7-Hook Zorlama)"]
        U2["Kullanıcı (Otomatik Açık / AGWF kapat)"] --> HOOKS["7 Codex Hook -> v2_hook_shim.py (28 LOC)"]
        HOOKS -->|"Her olayda pwsh + python (~1.4s)"| ADAP["adapters/codex/* (1,771 LOC)"]
        LLM2["Codex LLM (37 Satır SKILL.md)"] -->|"6 MCP Aracı / AGWF_CMD"| MCP["agwf_mcp + agwf_cli (380 LOC)"]
        MCP --> CORE["agwf_core/* (16 Modül, 3,353 LOC, 0 Codex Bağımlılığı)"]
        ADAP --> CORE
        CORE --> SQL["SQLite WAL + OS Advisory Lock"]
        CORE --> WATCH["Tek Epoch-Bound Watcher + Lock-Isolated UsageFetcher"]
        CORE -.->|"1 Satırlık Stub (Henüz Boş)"| FUTURE["claude_code / antigravity"]
    end
```

---

## 10 Boyutta Derinlemesine Teknik Karşılaştırma

### 1. Mimari & Modülerlik

* **v1.1 (Kanıt: #19):** `skills/agent-workflow-v1-1/` altında 65–67 dosya ve toplam `13,470` (99cb) → `14,430` (P1.5) Python LOC bulunur. İş mantığı birkaç dev monolit dosyada toplanmıştır: `workflow.py` (`2,268` → `2,391` LOC, `156 KB`), `account_wake.py` (`1,317` → `1,466` LOC), `monitor.py` (`1,268` LOC) ve `candidate.py` (`909` → `960` LOC). Codex'e özgü varsayımlar (`gpt-6.2-sol`, `mcp__codex_app__get_usage_limits`, `CODEX_HOME/goals_1.sqlite`, `rollout-*.jsonl`, `codex app-server`) doğrudan çekirdek betiklere gömülüdür. Başka bir ajan ortamına taşınması fiilen yeniden yazım gerektirir.
* **v2.0 (Kanıt: #20):** Net bir katmanlı mimari kurar:
  * `agwf_core/`: 17 dosya (16 modül + `__init__.py`), **`3,353` LOC** (en büyük dosya `engine.py`: `1,044` LOC). `tests/v2/test_core_isolation.py` ve AST taramasıyla kanıtlandığı üzere **0 harici kütüphane**, **0 Codex/adapter/model/SQLite-goal referansı** ve **0 dinamik import (`eval`/`exec`/`__import__`)** içerir.
  * `adapters/codex/`: 8 Python dosyası (**`1,771` LOC**) + 18 rol tanım dosyası; tüm Codex'e özgü hook, `goal_bridge`, `usage_provider`, `discovery` ve `workspace_diff` mantığı burada izole edilmiştir.
  * `agwf_mcp/`: `126` LOC (6 araçlı stdio JSON-RPC 2.0 sunucusu).
  * `skills/agent-workflow-v2-0/` + kararlı başlatıcılar (`agwf_v2.py` 611 LOC, `v2_hook_shim.py` 28 LOC): toplam çalışma zamanı **`6,164` LOC** (test + tooling dahil `9,549` LOC).
* **Acımasız Trade-off Değerlendirmesi:**
  * v2.0 mimari temizlikte açık ara kazanır; `agwf_core` gerçekten host-agnostiktir.
  * **Ancak abartılmaması gereken gerçek:** "Claude Code ve Antigravity'ye taşınabilirlik" bugün yalnızca **hazır bir arayüz (`adapters/base.py`, 18 LOC)** ve **1'er satırlık boş `__init__.py` stub'larından** ibarettir (`#20`). Çalışan tek adaptör Codex'tir.
  * Ayrıca v2.0'ın 54 çalışma zamanı dosyasına yayılan katmanlı yapısı (`shim → agwf_v2 → hooks → engine → store/watcher/debate/delivery`), hata ayıklamayı v1.1'in tek dosyalık `workflow.py` izlemesine kıyasla daha dolaylı hale getirir.

---

### 2. Kullanıcı Deneyimi (UX) & Seremoni / Token Maliyeti

| Özellik | AGWF v1.1 (#19) | AGWF v2.0 (#20) |
| :--- | :--- | :--- |
| **Aktivasyon Modeli** | Katı **opt-in** (`$agent-workflow-v1-1` / `$agent-workflow-current`) | **Zero-command opt-out** (`allow_implicit_invocation: true`, varsayılan açık) |
| **Kapatma / Kontrol** | Çağırmazsan hiç çalışmaz | `"AGWF kapat"` / `"disable AGWF"` (sohbet bazlı kalıcı) |
| **`SKILL.md` Boyutu** | `65–67` satır / `1,900–1,932` kelime / `13.9–14.2 KB` | **`37` satır / `481` kelime / `3,215` bayt** |
| **Harici Referans Yükü** | 8 dosya, `616–633` satır / **`15,035–15,893` kelime** / **`111–117 KB`** | **`0` dosya / `0` bayt** |
| **Her Koşuda LLM CLI Seremonisi** | 9+ zincirli komut (`resolve` → `activate` → `usage-refresh` → `plan` → `task` → `prepare` → `record/dispatch-start` → `finish` → `snapshot` → `halt/complete`) + her çağrıda `--manifest`, `--manifest-sha256`, `--version`, `--project`, `--run-id` | `Fast` (salt okunur): **`0` CLI çağrısı, `0` watcher, `0` snapshot** (`acceptance-matrix.json:172-174`). `Debate`/`Build`: 6 sade MCP aracı veya `SessionStart`'ta enjekte edilen `AGWF_CMD`. |

* **Acımasız Trade-off Değerlendirmesi:**
  * v1.1'de LLM, asıl işi yapmak yerine **23+ alt komutu** ve **117 KB protokol metnini** hatasız yürütmeye çalışan bir "bürokrat" konumundaydı. Her JSON payload'da tip katılığı (tam bool, yinelenen anahtar reddi, sonlu float) nedeniyle LLM sıkça kendi kendine CLI sözdizimi hatası yapıp token yakıyordu.
  * v2.0 bu bilişsel yükü **%97'den fazla** azaltarak protokolü LLM'in hafızasından alıp Python runtime'a taşımıştır.
  * **Yeni sürtünme:** v2.0'ın varsayılan açık (opt-out) olması, kullanıcı sadece hızlı bir sohbet veya tek satırlık deneme yapmak istediğinde bile `UserPromptSubmit` / `PreToolUse` / `PostToolUse` hook'larının devreye girmesi ve tek dosya düzenlemesinde dahi otomatik `Build` moduna tırmanması demektir. Gündelik işlerde `"AGWF kapat"` demek yeni bir alışkanlık maliyeti yaratır.

---

### 3. Orkestrasyon Kontrol Modeli

* **v1.1 (#19):** Kontrol **bant içi (in-band)** çalışır. `candidate.py` ne yerel araç çağrılarını (dosya yazma, subagent spawn) ne de oturum sonlanmasını engelleyebilir (`SKILL.md:52`, `commands.md:3`). Tüm güvenlik garantisi, LLM'in `prepare` çağırmasına, dönen izne uymasına ve `record`/`finish` makbuzlarını dürüstçe geri bildirmesine bağlıdır.
* **v2.0 (#20):** Kontrol **bant dışı (out-of-band)** zorlamaya geçer. Codex'in **7 yaşam döngüsü olayına** (`SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `SubagentStart`, `SubagentStop`, `Stop`) bağlanan `v2_hook_shim.py → adapters/codex/hooks.py → agwf_core/engine.py` hattı:
  * Yetkisiz yazımları veya çakışan dosya sahipliklerini `PreToolUse`'da engeller (`pre_tool_deny`).
  * `Fast` modda gizli bir dosya yazımı yapılırsa `PostToolUse` / `workspace_diff` bunu yakalayıp koşuyu tek yönlü (monotonic) olarak `Build` moduna yükseltir (`acceptance-matrix.json:177-218` — `.hidden-acceptance.txt` kanıtı).
  * Alt ajan başlangıç/bitişlerini `SubagentStart`/`SubagentStop` ile doğrudan kaydeder; LLM unutsa bile runtime bilir.
  * Eksik teslimatı `Stop` hook'unda engeller.
* **Acımasız Trade-off Değerlendirmesi:** Mimari olarak gece ile gündüz kadar fark vardır. v1.1 "tavsiye ve muhasebe" aracıydı, v2.0 gerçek bir **uygulama motorudur (enforcement engine)**. Ancak bu zorlamanın bedeli, 8. bölümde detaylandırılan 7-hook gecikme vergisi ve daha geniş hata yüzeyidir.

---

### 4. Kota Yönetimi & `usage-refresh` Güvenilirliği

| Parametre | AGWF v1.1 (#19) | AGWF v2.0 (#20) |
| :--- | :--- | :--- |
| **İzlenen Pencereler** | `300 dk` (5 saat) + `10080 dk` (7 gün) | `300 dk` (5 saat) + `10080 dk` (7 gün) |
| **Uyarı / Checkpoint Eşiği** | `≤%25` (veya %20'ye ≤10 dk) → `CHECKPOINT_SOON` | **`≤%20`** → `CHECKPOINT_REQUIRED` |
| **Durdurma Eşiği** | `≤%20` (veya ≤120 sn) → `SAVE_AND_STOP` | **`≤%10`** (veya ≤120 sn) → `SAVE_AND_STOP` + kalıcı `save-latch.json` |
| **Başlangıç Öncesi (Pre-Flight) Kontrol** | Manuel `get_usage_limits` + `--usage-input` | 5 saatlik kota **`<%15`** VEYA tahmini maliyet sonrası kalan **`≤%10`** ise onay iste (`Build` %6, `Debate` %8, `High-Stakes` %12 veya `hız × dk`) |
| **Adaptif Yenileme Aralığı** | `300 / 120 / 60 / 30 sn` (`>40 / >25 / >20 / ≤20%`) | `240 / 120 / 60 / 30 sn` |
| **Daemon Mimarisi** | **2 ayrı daemon:** `monitor.py` (kota okuyamaz) + LLM tarafından başlatılan `usage_refresh.py` (her yenilemede `codex app-server` açar) | **Tek birleşik epoch-bound `Watcher`** (`HEARTBEAT_MAX_AGE=5s`, `LEASE=30s`) + `.state.lock` dışında çalışan **lock-isolated `UsageFetcher` thread** |
| **`codex.exe` Keşfi** | PATH / ortam bağımlı | Kabuksuz **Win32 parent-PID yürüyüşü** (`NtQueryInformationProcess` + `GetProcessTimes` PID-reuse koruması + `ExecutablePin` SHA-256) |
| **Tartışma İçi Kapı** | Yok | **`mid_gate()`** (R1→R2 arası `kalan > %10` ve `ufuk > 120 sn` zorunlu) |

* **Acımasız Trade-off Değerlendirmesi:**
  * v1.1'in en büyük pratik zayıflığı **`usage_receipt_expired` çöküşüydü**: `monitor.py` kendi başına kota okuyamadığı için, LLM `workflow usage` çağırmayı unuttuğunda veya P1.5 `usage_refresh.py` başlatılmadığında koşu gereksiz yere duruyordu (`#19`). v2.0 bunu tek bir birleşik daemon ve kilit-izole `UsageFetcher` ile kökten çözer.
  * Eşiklerin `%25/%20`'den **`%20/%10`'a** indirilmesi kullanılabilir kota alanını %10 puan genişletirken, pre-flight maliyet marjı (`<%15` veya maliyet sonrası `≤%10`, `acceptance-matrix.json:310-351` — `%17 - %8 = %9` uyarısı kanıtlı) ve R1→R2 mid-debate kapısı iş ortasında kota bitmesini önler.
  * **Yeni risk:** `≤%10` durdurma eşiği v1.1'in `%20` tamponuna göre daha agresiftir; çok ağır paralel `xhigh` ajanlar çalışırken kota hızla tüketiliyorsa %10 marjı daha dar bir iniş pisti bırakır (bunu telafi eden şey mid-debate kapısı ve pre-flight marjıdır).

---

### 5. Goal Yönetimi & Spin-Loop Koruması

* **v1.1'deki Gerçek Felaket (`OLAY.md`, #19):** 7 Aralık 2026'da (`01a2321d-...` sohbeti, 10:05:45–10:09:52 UTC) yalnızca **4 dakika** içinde native Goal zamanlayıcısı 33 tur tetikledi. Bunların **31 turunda sıfır araç çağrısı** yapıldı. Toplamda pencere genelinde `9,840,110` tekilleştirilmiş token, yalnızca 31 boş spin turunda **`8,267,070` token** (`8,223,744` önbellekli girdi, `38,529` önbelleksiz girdi, `4,797` çıktı) yakıldı. Kök neden: Kullanıcı onayı beklerken native Goal duraklatılmadı ve P1.5 sohbet koruması doğrudan `blocked` yazımını reddetti.
* **v2.0'daki Yapısal Çözüm (#20, `acceptance-matrix.json:354-383`):**
  1. **İki ayrı bekleme durumu (`agwf_core/decision_hold.py`, 83 LOC):** `awaiting_user_decision` (`USER_DECISION`) ve `awaiting_quota_confirm` (aktif Goal varsa `USER_DECISION`, yoksa `QUOTA_WAIT`).
  2. **Otomatik devam yasağı:** Aktif Goal varsa v2.0 native Goal'ı **gerçek RPC üzerinden `paused` durumuna alır**. Kritik kanıt (`acceptance-matrix.json:377-382`): Gerçek kota yenilendiğinde (`usedPercent: 78 → 0`) bile `resume_on_quota_reset` **`allowed: false`** (`"resume trigger does not match the hold reason"`) döner; `quota_reset` asla `USER_DECISION` beklemesini ezemez.
  3. **2-turluk senkron `Stop` devre kesici (`SpinBreaker`):** `Stop` hook'unda senkron çalışır; `goal` tetikli **ardışık 2 turda** `active_children=0, progress_tools=0, state_transitions=0` görürse anında devreyi keser ve native Goal'ı duraklatır.
* **Acımasız Trade-off Değerlendirmesi:** Bu boyutta hiçbir tartışma yok — **v2.0 net ve ezici şekilde üstündür**. 31 turluk / 8.27M tokenlık bir kanama, en kötü senaryoda 2 turla sınırlandırılmıştır.

---

### 6. Çoklu Ajan Tartışması & Eksik Teslim (`INCOMPLETE_DELIVERY`)

* **v1.1 (#19):** Çoklu ajan koordinasyonu prompt kurallarına ve LLM'in `prepare`/`record`/`reconcile` çağrılarını eksiksiz yapmasına dayanır. 2. alt ajan hiç başlamazsa veya hata alıp düşerse, v1.1 bunu canlı yakalayamaz; LLM eksik çıktıyı "tamamlandı" diye sunabilir (**sessiz eksik teslim**).
* **v2.0 (#20, `acceptance-matrix.json:221-308`):**
  * **Zorunlu 3-ajan `DebateMachine` (`agwf_core/debate.py`, 172 LOC):** 3 farklı uzman (`architect` `xhigh` + 2 `researcher` `medium`, `fork_turns: "none"`), İngilizce R1 (≤400 kelime / 180 sn) → `MID_GATE` (≤600 kelime İngilizce özet + kota kontrolü) → özgün ajanlara `followup_task` ile R2 eleştirisi (≤300 kelime / 120 sn) → R3 Türkçe sentez.
  * **Sert `INCOMPLETE_DELIVERY` Kapısı (`agwf_core/delivery.py`, 104 LOC):** `audit_delivery()` tamamlanmamış görevleri, debate aşamalarını, workspace farkını, doğrulanmış checkpoint'i, bağımsız verifier'ı (`verifier_id not in producer_ids`), çıktı hash kaymasını ve kirli dosyaları denetler. Kabul testinde (`acceptance-matrix.json:272-308`) 3. ajana kasıtlı `internal_server_error` enjekte edildiğinde sistem **`exit_code: 2`** ve **`INCOMPLETE_DELIVERY: R1/position-3, R2/position-1, R2/position-2, R2/position-3, R3 synthesis`** mesajıyla teslimatı sertçe reddetmiştir.
  * **Max-1 `StopLatch`:** `(run_id, delivery_audit_fingerprint)` çifti `stop_blocks` tablosuna değiştirilemez biçimde yazılır; aynı eksik teslimat parmak izi için `Stop` hook'u **en fazla 1 kez** bloklar (`stop_hook_active=True` iken tekrar kilitlemez) — böylece teslimat kapısının kendisi sonsuz döngüye yol açmaz.
* **Acımasız Trade-off Değerlendirmesi:** v2.0, sessiz eksik teslim sorununu gerçek bir durum makinesiyle çözer. **Karşı maliyet:** `Debate` modu her zaman 3 ajan × 2 tur + sentez gerektirir; hafif bir "iki fikri hızlıca tartalım" sorusunda gereğinden ağır token ve süre maliyeti doğurabilir.

---

### 7. Doğrulama, Checkpoint & Veri Bütünlüğü

| Mekanizma | AGWF v1.1 (#19) | AGWF v2.0 (#20) |
| :--- | :--- | :--- |
| **Durum Deposu** | Düz JSON dosyaları (`schema_version: 2`, `tempfile` + `os.replace` + Windows `winerror {5,32,33}` retry) | **SQLite WAL** (`SCHEMA_VERSION = 3`, `busy_timeout=5000`, `foreign_keys=ON`, `runs` + 7 `WITHOUT ROWID` tablosu, `BEGIN IMMEDIATE` yazım, `PRAGMA query_only=ON` okuma, kısa ömürlü `closing()` bağlantıları) |
| **Kilitleme** | `O_CREAT \| O_EXCL` / `open('x')` kilit dosyaları (çöküş sonrası bayat kilit riski) | **OS Advisory Locks** (`msvcrt.locking` / `fcntl.flock`, `O_NOFOLLOW` + `samestat()` kontrolü, **serbest bırakmada `unlink()` yok**) |
| **Checkpoint Bütünlüğü** | Restore-rehearsed (ayrı dizine açıp dosya hash'lerini doğrular) | Restore-rehearsed + `state_sha256` + `manifest_hash` + `verified: true` (`acceptance-matrix.json:188-201`) |
| **Bağımsız Doğrulayıcı** | Output-hash pinned verifier (`review_targets` + `INPUT_INVALIDATED`) | Otomatik eklenen bağımsız **`xhigh` verifier** (`fork_turns: "none"`, `verifier_id not in producer_ids`) + `AGWF_VERIFIED` çıktı hash kontrolü |

* **Acımasız Trade-off Değerlendirmesi:**
  * Hem v1.1 hem v2.0 restore-rehearsed checkpoint ve output-hash invalidation konusunda güçlüdür; bu v1.1'in mirasıdır.
  * v2.0'ın asıl sıçraması **SQLite WAL + `unlink()` yapmayan OS advisory kilitleridir**. Windows'ta `O_EXCL` kilit dosyası çöküş sonrası temizlenmezse manuel müdahale gerektirir; OS advisory kilitleri süreç öldüğünde çekirdek tarafından otomatik bırakılır.
  * **Yeni operasyonel maliyet:** v2.0 `Build` modunda tek satırlık bir kod düzenlemesinde bile (`PostToolUse` → otomatik `Build` yükseltmesi) hem restore-rehearsed checkpoint hem de **bağımsız `xhigh` verifier alt ajanı** zorunlu kılar (`acceptance-matrix.json:177-218`). Küçük bir typo veya 2 satırlık config düzeltmesinde `xhigh` doğrulayıcı çalıştırmak ciddi kota ve bekleme maliyeti yaratır.

---

### 8. Gerçek Ölçülen Performans & Gecikme (Acımasız Gerçeklik Testi)

Bu bölümde pazarlama yok — yalnızca `reports/agwf-v2-acceptance/latency-benchmark.json` dosyasındaki ham Windows Desktop (`codex-cli 0.174.0-alpha.17`, Python `3.12.14`) ölçümleri var:

#### A. v2.0 Ölçülen Gecikme Tablosu (ms)

| Hook / Yol | Sıcak In-Process p50 / **p95** (`n=30`, bütçe `<50 ms`) | Native `pwsh` Taban p50 / p95 (`n=20`) | v2.0 Aday Toplam p50 / **p95** (`n=20`) | Eşleştirilmiş Ek Yük p50 / **p95** (bütçe `<100 ms`) | Eşik Sonucu |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `pre_tool_allow` | `0.376` / **`0.614 ms`** | `732` / `802 ms` | `1,304` / **`1,416 ms`** | `+587` / **`+696 ms`** | Sıcak PASS / **Native FAIL** |
| `post_tool_allowlist` (salt okunur) | `0.386` / **`0.682 ms`** | `740` / `791 ms` | `1,293` / **`1,392 ms`** | `+535` / **`+632 ms`** | Sıcak PASS / **Native FAIL** |
| `pre_tool_deny` | `12.241` / **`16.590 ms`** | `729` / `767 ms` | `1,314` / **`1,407 ms`** | `+605` / **`+730 ms`** | Sıcak PASS / **Native FAIL** |
| `post_tool_write_escalation` | `51.661` / **`62.493 ms`** | `718` / `800 ms` | `1,365` / **`1,467 ms`** | `+626` / **`+742 ms`** | **Sıcak FAIL** / **Native FAIL** |
| `user_prompt_submit` | `50.826` / **`68.724 ms`** | `731` / `788 ms` | `1,340` / **`1,439 ms`** | `+599` / **`+759 ms`** | **Sıcak FAIL** / **Native FAIL** |

* **Başlatıcı Ayrıştırması (`launcher_comparison`, `n=10` / `n=30`):**
  * Tek başına `pwsh.exe` no-op: `743 ms` p50 / `779 ms` p95
  * `pwsh.exe` içinde `python_noop`: `750 ms` p50 / `871 ms` p95
  * `encoded_powershell_python_noop` (v1.1 P1.5 tarzı): `1,318 ms` p50 / `1,412 ms` p95
  * Doğrudan `python_noop_standalone` (`pwsh` olmadan): `86.553 ms` p50 / `98.091 ms` p95

#### B. Bu Sayılar Gerçek Hayatta Ne Demek? (v2.0 Ne Zaman v1.1'den Yavaş Hissedilir?)

1. **Çekirdek kod yıldırım gibi (`0.61 ms`), ama Windows'ta kullanıcı bunu HİÇ GÖREMEZ:** Codex Desktop her hook'u `pwsh.exe` altında yeni bir süreç olarak çalıştırdığı ve v2.0 her olayda soğuk `python.exe` + modül importları yaptığı için, her hook olayı gerçek hayatta **`~1.30–1.47 saniye`** sürer (`+632–759 ms` ek yük).
2. **2 hook vs 7 hook çarpım etkisi (en acı gerçek):**
   * **v1.1 (çekirdek):** `0` hook → normal dosya okuma/yazma/komut çağrılarında **`0 ms`** hook vergisi.
   * **v1.1 (P1.5 guard):** Sadece `UserPromptSubmit` + yalnızca `^update_goal$` ile eşleşen `PreToolUse` → normal araç çağrılarında yine **`0 ms`** hook vergisi!
   * **v2.0:** Her araç çağrısında hem `PreToolUse` (`~1.30–1.42 sn`) hem `PostToolUse` (`~1.29–1.47 sn`) tetiklenir = **tek bir araç çağrısı başına `~2.6–2.9 saniye` duvar saati gecikmesi!**
   * Örnek hesap: LLM'in 15 araç çağrısı (ör. 10 dosya okuma + 3 grep + 2 düzenleme) yaptığı tipik bir keşif/geliştirme turunda:
     * **v1.1:** `~1.3 sn` (yalnızca 1 `UserPromptSubmit`, P1.5 guard açıksa; yoksa `0 sn`).
     * **v2.0:** `1 UserPromptSubmit (~1.34 sn)` + `15 × (Pre + Post ~2.65 sn)` + `1 Stop (~1.3 sn)` = **`~42 saniye` saf hook beklemesi!**
3. **Sıcak yolda bile 2 metrik bütçeyi aşıyor:** `user_prompt_submit` (`68.724 ms`) ve `post_tool_write_escalation` (`62.493 ms`), 50 ms sıcak bütçeyi geçmiş ve `threshold_status: "FAIL"` almıştır *(kök neden: `git status --porcelain` alt süreci)*.
4. **Dürüst sonuç:** Kısa, çok sayıda salt okunur araç çağrısı yapılan etkileşimli keşif oturumlarında **v2.0, v1.1'den hissedilir derecede daha yavaş ve hantal hissedilecektir.** v2.0'ın zaman kazancı yalnızca uzun/çok-ajanlı işlerde LLM'in v1.1'deki 9+ manuel CLI turunu ve hata/spin-loop kayıplarını ortadan kaldırdığında pozitifleşir.

---

### 9. Güvenlik, Paketleme, Birlikte Yaşama & Rollback

* **Manifest Doğrulama Sıklığı:**
  * v1.1: Her `candidate.py` çağrısında `--manifest` ve `--manifest-sha256` sabitlenmesi zorunludur (#19).
  * v2.0: Sıcak hook yollarında (`read_active_release()`) yalnızca işaretçi ve manifest SHA-256 kontrolü yapılır; tam ağaç doğrulaması (`verify_tree()`) yalnızca `start`, `resume`, `mcp`, `publish` ve watcher yenilemesinde çalışır (#20). *(Faz 3 birim testi `test_v2_packaging.py` sıcak manifest reddini `1.283 ms` p50 olarak ölçmüştür.)*
* **`.orca` 9/9 Birlikte Yaşama & Güven Koruması (`acceptance-matrix.json:24-162`):**
  * v2.0'ın `install_hooks.py` (218 LOC) kurulumu 7 hook'u kararlı `v2_hook_shim.py` (28 LOC) üzerine kaydeder; `UserPromptSubmit`/`PreToolUse` için eski v1.1'i indeks `0`'da değiştirir, diğer 5 olayı indeks `1`'e ekler.
  * Sonuç: **9/9 `.orca` hook'unun anahtarları, SHA-256 hash'leri ve indeksleri %100 korunmuştur** (hem izole kabulde hem canlı `~/.codex/hooks.json` geçişinde doğrulandı).
* **Rollback Tatbikatı (`acceptance-matrix.json:385-448`, #20):**
  * `agwf_v2.py rollback --restore-hooks` komutu canlı v2 watcher'ı (PID `9772`) temizce durdurmuş, `hooks.json`'ı bit-birebir özgün SHA-256'sına döndürmüş, 9/9 Orca + 2 v1.1 guard güvenini geri yüklemiş, v2 `run-binding.json` ve `state.sqlite` hash'lerine dokunmamış ve aynı anda açık olan v1.1 sohbeti ile v1.1 watcher'ını (PID `13228`) sağlıklı tutmuştur.
* **Deterministik Paketleme:** `tooling/build-v2.py` (114 LOC), `1980-01-01` sabit zaman damgalı tekrarlanabilir ZIP + harici `build-receipt.json` + `manifest.json` SHA-256 sabitlemesi üretir.

---

### 10. Net Kazançlar, Yeni Riskler / Trade-off'lar ve "Hangi Durumda Hangisi?"

#### v2.0'ın Kesin Kazançları
1. **LLM Bilişsel Yükünde %97+ Düşüş:** `117 KB` referans + `67` satır `SKILL.md` → `37` satır / `3.2 KB`.
2. **Spin-Loop İflasının Kökten Çözümü:** `OLAY.md`'deki 31 tur / `8.27M` token felaketi → en fazla 2 tur + gerçek Goal pause + `quota_reset` override koruması.
3. **Gerçek Bant-Dışı Zorlama:** Sessiz eksik teslim (`INCOMPLETE_DELIVERY` kapısı), gizli dosya yazımı (otomatik `Build` yükseltmesi) ve `usage_receipt_expired` çöküşleri (tek birleşik `Watcher`) yapısal olarak ortadan kalktı.
4. **Veri & Kilit Sağlamlığı:** SQLite WAL + `unlink()` yapmayan OS advisory kilitleri + kanıtlanmış temiz rollback.
5. **Temiz Çekirdek İzolasyonu:** `agwf_core/` sıfır Codex bağımlılığıyla gelecekteki adaptörlere hazır.

#### v2.0'ın Getirdiği Yeni Riskler & Operasyonel Bedeller
1. **Windows 7-Hook Gecikme Vergisi (En Büyük Zayıflık):** `PreToolUse` + `PostToolUse` her eşleşen araç çağrısına **`~2.6–2.9 sn`** ekler (`+632–759 ms` p95 ek yük). Çok araçlı keşif turlarında oturum belirgin biçimde ağırlaşır. *(Kalıcı çözüm Codex Desktop'ın hook'ları `pwsh.exe` olmadan doğrudan çalıştırmasını veya kalıcı bir yerel IPC/daemon köprüsünü gerektirir.)*
2. **Küçük Değişikliklerde `Build` + `xhigh` Verifier Ağırlığı:** Tek satırlık bir dosya düzenlemesi bile `PostToolUse` ile otomatik `Build` moduna tırmanır ve restore-rehearsed checkpoint + bağımsız `xhigh` verifier zorunlu kılar. Küçük işlerde kota ve süre açısından ağır ("overkill") kalır.
3. **Gündelik Sohbette Opt-Out Sürtünmesi:** Varsayılan açık olduğu için AGWF istemediğiniz hızlı oturumlarda `"AGWF kapat"` demeniz gerekir; unutulursa 7 hook sessizce gecikme ve `Build` kapısı üretir.
4. **Çoklu Platform Olgunluğu:** `claude_code` ve `antigravity` şu an yalnızca 1 satırlık boş stub; v2 test havuzu (`70` test) v1.1'in (`343–352` test) uzun dönem olgunluğuna henüz ulaşmadı.

#### Karar Matrisi: Hangi Durumda Hangisi?

| Kullanım Senaryosu | Önerilen Sürüm | Neden? |
| :--- | :---: | :--- |
| **Uzun süreli, otonom, Goal destekli mühendislik görevleri** | **AGWF v2.0** | 2-turluk spin-loop devre kesici (`8.27M` token koruması) + birleşik `Watcher` + SQLite WAL kritik. |
| **Çoklu ajan mimari tartışma / yüksek riskli kararlar** | **AGWF v2.0** | 3-ajan `R1→MidGate→R2→R3` durum makinesi ve sert `INCOMPLETE_DELIVERY` kapısı sessiz eksik teslimi engeller. |
| **Çok dosyalı, doğrulama kritik kod geliştirme** | **AGWF v2.0** | Otomatik `Build` yükseltmesi, bağımsız `xhigh` verifier ve output-hash denetimi en yüksek güveni verir. |
| **Hızlı, 15–30 araç çağrılı salt okunur kod keşfi (Windows Desktop)** | **v2.0 `"AGWF kapat"`** | v2.0'ın 7-hook `pwsh` vergisi (~2.6–2.9 sn/araç çağrısı) etkileşim hızını belirgin biçimde düşürür; kapatınca `0 ms` olur. |
| **Tek satırlık küçük düzeltmeler / gündelik sohbet (`lap` vb.)** | **v2.0 `"AGWF kapat"`** | Bağımsız `xhigh` verifier + checkpoint seremonisi küçük işlerde kota ve süre israfıdır. |
