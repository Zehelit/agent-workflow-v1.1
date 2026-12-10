# AGWF v2.0 ("Zero-Command Autonomous Orchestrator") — Mimari Tasarım ve Faz-Bazlı Uygulama Planı

> **Durum:** Swarm konsensüsü ile onaylandı (`@codebase-auditor` `#5`, `@architect` `#6`/`#8`/`#10`/`#13`, `@adversarial-critic` `#7`/`#9`/`#11` — **APPROVED**).  
> **Hedef Çalışma Alanı:** `C:\Users\Doruk\Desktop\agent-workflow` reposundan açılan yeni temiz **`agwf/v2-0` worktree'si** (mevcut `main` ve kirli `agwf/p1-5` worktree'sinden tamamen izole)  
> **Hedef Çalışma Ortamı:** Windows (Codex Desktop / `codex-cli 0.173.0-alpha.4.1`, Python 3.11+ saf standart kütüphane)  
> **Kapsam Kuralı:** Mevcut `skills/agent-workflow-v1-1/` paketi ve tüm mevcut v1.1 testleri (`skills/agent-workflow-v1-1/tests` + `tooling/tests`; `agwf/p1-5` tabanında `352 + 125 = 477` test) bayt düzeyinde dokunulmadan korunur; v2.0 yan yana (side-by-side) teslim edilir.

---

## Kilitli Gereksinimler Özeti (7 Temel İlke)

1. **Zero-Command UX ve Opt-Out Otomatik Aktivasyon:** Kullanıcı yalnızca düz dilde görevini yazar (`--profile`, `--mode`, `usage-refresh`, `activate` vb. komut veya bayrak yoktur). Yeni her Codex sohbetinde hook katmanı üzerinden otomatik aktiftir; tek cümleyle kapatılabilir (`"AGWF kapat"` / `"disable AGWF"`). `SKILL.md` ~1 sayfaya (~36 satır) iner; mekanik kurallar LLM belleğinde değil Python + hook katmanında zorunlu kılınır.
2. **Temiz Core / Adapter / MCP Ayrımı:** Sıfır dış bağımlılıklı, saf Python 3.11+ `agwf_core/` (AST testiyle sıfır Codex/model referansı garanti altında) + ilk konak adaptörü `adapters/codex/` (Claude Code ve Antigravity adaptörleri için takılabilir arayüz) + `AgwfEngine` ve `schemas.py` üzerine 1:1 oturan opsiyonel ince `agwf_mcp/server.py` (≤150 satır stdlib stdio JSON-RPC 2.0).
3. **`v1.1` ↔ `v2.0` Birlikte Yaşama ve Anında Geri Alma:** `skills/agent-workflow-v1-1/` ve tüm 477 mevcut test dokunulmaz kalır; `route.py` mevcut v1.1 CLI bayraklarıyla %100 geriye uyumludur; `~/.codex/hooks.json` içinde `.orca/agent-hooks/codex-hook.cmd` dizi indeksleri bozulmaz; ayrı `workflow-releases/agent-workflow-v2-0/` deposu ve `active-line.json` üzerinden tek komutluk `agwf-v2 rollback` (`--restore-hooks`) sağlanır.
4. **Monotonik Mod Makinesi (`Fast` / `Debate` / `Build`):** Salt okunur soru-cevap (`Fast`) ve araştırma/inceleme/tartışma (`Debate`) için hafif metadata-only takip uygulanır (ağır dosya snapshot'ı yoktur). **HER kod düzenleyen görevde** sıkı `Build` modu zorunludur (tek-yazarlı dosya sahipliği + geri yükleme provalı checkpoint + bağımsız `output_hashes` tabanlı `xhigh` `verifier`). `Fast`/`Debate` içindeki herhangi bir dosya yazımı otomatik olarak `Build`'a yükseltilir; `Build` asla düşürülmez.
5. **3 Ajanlı İngilizce Tartışma (R1 → R2 → R3) ve Sert `INCOMPLETE_DELIVERY` Kapısı:** Belirsizlik, mimari karar ve kapsamlı inceleme görevleri otomatik olarak 3 bağımsız uzman ajan tetikler (paralel R1 İngilizce pozisyonlar → R1-R2 kota kapısı → aynı 3 ajana 1 tur İngilizce çapraz eleştiri R2 → ana koordinatör Türkçe sentez R3). Planlanan herhangi bir ajan, R1/R2 slotu veya `Build` `verifier`'ı tamamlanmamışsa ya da doğrulama sonrası dosya hash'leri kaymışsa teslimat ASLA `complete` işaretlenmez; ana ajan eksik ajanın yerine sessizce geçemez ve kullanıcıya yanıtının **ilk cümlesi** `INCOMPLETE_DELIVERY:` ile tüm eksikleri listelemek zorundadır.
6. **Kota, Otomatik Birleşik `usage-refresh` Daemon ve Spin-Loop Koruması:** `monitor` ve `usage-refresh` tek bir epoch-bağlı daemon'da birleştirilir (sağlıksızsa dispatch sert reddedilir). Eşikler: **`%20` checkpoint**, **`%10` güvenli durdurma (`SAVE_AND_STOP`)**, **`<%15` (5 saatlik pencere) VE/VEYA `min(decision_windows) - estimated_run_cost <= %10` pre-flight uyarısı** (herhangi bir ajan spawn edilmeden önce). Kullanıcı kararında bloklanıldığında (`awaiting_user_decision` ve aktif Goal altındaki `awaiting_quota_confirm`) 1. turda kooperatif duraklatma + geri okuma teyidi, model unutursa 2. sıfır-ilerleme turunda deterministik `Stop` devre kesicisi aynı yerel Goal'u `paused` yapar. Kota sıfırlamaları YALNIZCA `hold_reason="quota_wait"` çalıştırmalarını devam ettirir, ASLA `user_decision` beklemelerini açmaz.
7. **Sabit v1.1 Model / Effort Politikası (`adapters/codex/policy.py` içinde, `agwf_core`'a gömülü DEĞİL):** `coordinator`/`architect`/`verifier` = `xhigh`; `implementer`/`researcher` = `medium`; `limit_watcher` = `gpt-6.1-terra` / `medium`; izinli ana/uzman modeller `{gpt-6.2-sol, gpt-6.2-astra}`; `none`/`minimal`/`low` yasak; **otomatik fallback YOK**. Ajanlar arası iletişim İngilizce, kullanıcı çıktısı Türkçedir.

---

## 1. Mimari Özet & Dizin Yapısı

### 1.1 Hedef Dizin Ağacı ve Sürüm İzolasyonu

Mevcut v1.1 kurulumu (`skills/agent-workflow-v1-1/` ve `~/.codex/workflow-releases/agent-workflow-v1-1/`) tamamen korunarak v2.0 aşağıdaki yapı ile eklenir:

```text
agent-workflow/
├── agwf_core/                    # Saf Python 3.11+, SIFIR dış bağımlılık, SIFIR Codex/model referansı (AST-testli)
│   ├── __init__.py
│   ├── io_atomic.py              # Win32 FILE_SHARE_DELETE (CreateFileW 0x7), ReplaceFileW + retry, katı JSON, FaultControl
│   ├── paths.py                  # Symlink/junction/hardlink/Windows-reserved/case-fold korumaları;
│   │                             # rezerve kökler: {.agent-workflow, .agent-workflow-v1-0, .agent-workflow-v1-1, .agent-workflow-v2-0}
│   ├── locks.py                  # OS-kernel advisory kilitler (Win32 msvcrt.locking / POSIX fcntl.flock);
│   │                             # sabit .lock dosyası, finally içinde ASLA unlink() edilmez (TOCTOU sıfır)
│   ├── store.py                  # SQLite WAL (BEGIN IMMEDIATE, busy_timeout=5000, kısa ömürlü closing() bağlantıları, schema_version=3)
│   │                             # + değişmez JSON artefaktları/checkpoint kayıtları
│   ├── manifest.py               # Harici manifest SHA-256 sabitleme, değişmez run-binding.json, aşamalı kurulum + Win32 icacls /reset
│   ├── process.py                # PID-reuse korumalı OS kimliği (OpenProcess/GetProcessTimes FILETIME; Linux /proc+boot_id)
│   │                             # + Win32 Job Object (CREATE_NO_WINDOW|CREATE_SUSPENDED -> Assign -> Resume -> verify -> detach())
│   ├── quota.py                  # Parametrik kota matematiği: checkpoint=20%, stop=10%, preflight_warn=15% + cost-margin,
│   │                             # horizon = max(0, (90 - used) / rate), early_reserve=120s, min(300m, 10080m)
│   ├── watcher.py                # Tek birleşik epoch-bağlı daemon: 1s heartbeat/değerlendirici döngüsü + kilit-izole
│   │                             # UsageFetcher iş parçacığı, lease, save-latch, replay koruması, refreshHealthy sözleşmesi
│   ├── modes.py                  # Monotonik mod durum makinesi: Fast | Debate | Build (yazmada Build'a yükselir, asla düşmez)
│   ├── tasks.py                  # DAG, döngü kontrolü, tek-yazarlı dosya sahipliği, file_inputs/output_hashes, kalıcı geçersizleştirme, plan sürümleme
│   ├── debate.py                 # 3-Ajan Tartışma durum makinesi (DEBATE_INIT -> R1_POSITIONS -> MID_GATE -> R2_CRITIQUE -> R3_SYNTHESIS -> COMPLETE|INCOMPLETE_DELIVERY)
│   ├── checkpoint.py             # Geri yükleme provalı snapshot/verify/prune (Build zorunlu; SQLite okuma transaction'ından kanonik JSON export + opsiyonel backup(),
│   │                             # canlı WAL .db üzerine ASLA shutil.copy2 yok; Fast/Debate metadata-only)
│   ├── delivery.py               # Sert INCOMPLETE_DELIVERY değerlendiricisi (planlı ajanlar, R1/R2 slotları, bağımsız verifier hash eşleşmesi, kirli ağaç kontrolü)
│   ├── decision_hold.py          # HoldReason defteri (quota_wait | user_decision | explicit_stop | telemetry_expired),
│   │                             # awaiting_user_decision, awaiting_quota_confirm ve 2-turluk spin-loop devre kesici
│   ├── engine.py                 # Konak-bağımsız AgwfEngine cephesi (CLI, hook'lar ve agwf_mcp tarafından tüketilen tipli fiiller)
│   └── schemas.py                # Tüm AgwfEngine fiilleri için saf stdlib JSON Schema tanımları (MCP inputSchema ile 1:1)
├── adapters/
│   ├── base.py                   # HostAdapter Protocol (usage_provider, goal_bridge, policy, workspace_diff, hook_translator)
│   ├── codex/
│   │   ├── policy.py             # KİLİTLİ v1.1 model/effort politikası (fallback YOK)
│   │   ├── roles/                # İnce rol TOML'ları + SKILL.md + MEMORY.md (akran İngilizce, kullanıcı Türkçe)
│   │   ├── discovery.py          # CODEX_HOME + kabuksuz <5ms Win32 ebeveyn-PID yürüyüşü ile codex.exe keşfi (unlinked + epoch SHA-256 pinli)
│   │   ├── usage_provider.py     # UsageFetcher callback: OwnedProcess Job Object içinde 15s stdio `codex app-server --disable hooks --disable plugins`
│   │   │                         # (`account/rateLimits/read`), dead-zone hatası giderilmiş
│   │   ├── goal_bridge.py        # Genelleştirilmiş pause_native_goal (quota_wait | user_decision | spin_breaker): <2ms read-only goals_1.sqlite hızlı yolu,
│   │   │                         # Stop sonrası turn_id kabulü, thread/goal/set(paused, automatic) + thread/goal/get geri okuma teyidi
│   │   ├── workspace_diff.py     # Hızlı kirli-dosya dedektörü (git status --porcelain / mtime+size tabanı) + salt-okunur Bash allowlist
│   │   ├── hooks.py              # 7 Codex hook (+ koşullu PreModelRequest) JSON çeviricisi; agent_id!=null dalı & rollout korelasyonu
│   │   └── install_hooks.py      # Tahribatsız ~/.codex/hooks.json birleştiricisi (.orca indekslerini birebir korur, yedekler, hooks/list doğrular) + rollback
│   ├── claude_code/              # Takılabilir adaptör iskeleti (stub)
│   └── antigravity/              # Takılabilir adaptör iskeleti (stub)
├── agwf_mcp/
│   └── server.py                 # Opsiyonel <=150 satır stdlib stdio JSON-RPC 2.0 MCP sunucusu (AgwfEngine + schemas 1:1 delegasyonu)
├── skills/
│   ├── agent-workflow-v1-1/      # %100 DOKUNULMAZ (mevcut 352 + 125 = 477 testin tamamı korunur)
│   ├── agent-workflow-v2-0/      # ~1 sayfa SKILL.md, candidate-profile.json (identity=agent-workflow-v2-0, namespace=.agent-workflow-v2-0),
│   │                             # scripts/agwf_cli.py
│   └── agent-workflow-current/   # Sürüm farkındalıklı SKILL.md + geriye %100 uyumlu route.py + sabit yol v2_hook_shim.py + agwf_v2.py
├── tests/
│   └── v2/                       # Faz 1-3 yeni v2.0 birim, kaos, loopback entegrasyon, coexistence ve MCP testleri
├── tooling/
│   ├── build-v2.py               # Deterministik agent-workflow-v2-0 paketleyici + manifest.json + build-receipt.json
│   ├── probes/
│   │   └── phase0_codex_hook_probe.py   # Faz 0 izole loopback Codex 0.173+ ampirik prob paketi
│   └── tests/                    # Mevcut 125 tooling testi korunur
└── reports/
    └── agwf-v2-acceptance/       # Faz 4 izole Desktop kabul, güven, gecikme ve rollback tatbikat kanıtları
```

**Canlı Kullanıcı Deposu ve Birlikte Yaşama Yerleşimi (`~/.codex/`):**
- `~/.codex/workflow-releases/agent-workflow-v1-1/` → **Dokunulmaz** (opt-in varsayılan `enabled: false`; mevcut v1.1 çalıştırmaları `<proje>/.agent-workflow-v1-1/runs/<run-id>/run-binding.json` pinini korur).
- `~/.codex/workflow-releases/agent-workflow-v2-0/` → Yeni v2.0 sürüm deposu (opt-out varsayılan `enabled: true`; çalışma verileri `<proje>/.agent-workflow-v2-0/runs/<run-id>/` altında tutulur).
- `~/.codex/workflow-releases/active-line.json` → Yeni sohbetler için varsayılan hattı seçer (`{"default_line": "agent-workflow-v2-0"}`). Tek komutluk geri alma (`agwf-v2 rollback`) bunu atomik olarak `agent-workflow-v1-1`'e çevirir, çalışan v2.0 daemon'larını PID çıkışını doğrulayarak durdurur, `.agent-workflow-v2-0/` klasörlerini adli inceleme için korur ve `--restore-hooks` ile zaman damgalı `hooks.json` yedeğini geri yükler.
- **Sohbet Bazlı Yönlendirme (`v2_hook_shim.py`):** Eğer `session_id` aktif/durdurulmuş bir `.agent-workflow-v1-1/runs/*` bağına veya (v2.0 run'ı olmaksızın) açık bir v1.1 `chat-selections` `enabled: true` kaydına sahipse v1.1 `goal-block-guard`/`route.py` yoluna delege edilir. Aksi halde `active-line.json` hattına (v2.0 opt-out otomatik-açık) yönlenir.

---

### 1.2 Core / Adapter / MCP Ayrım Sözleşmesi ve Sabit Model Politikası

#### Saf Çekirdek İzolasyonu (`agwf_core/`)
- Yalnızca Python 3.11+ standart kütüphanesi kullanılır (`sqlite3`, `ctypes`, `msvcrt`/`fcntl`, `hashlib`, `json`, `threading`, `subprocess`, `pathlib`, `dataclasses`, `typing`, vb.).
- **AST İzolasyon Bekçisi (`tests/v2/test_core_isolation.py`):** `agwf_core/` altındaki tüm `.py` dosyalarını `ast` ile tarar; `adapters`, `codex`, `CODEX_HOME`, `goals_1.sqlite`, `app-server`, `mcp__codex`, `gpt-6.`, `gpt-5.`, `xhigh` gibi konak veya model sabitlerinin çekirdeğe sızmasını derleme/test aşamasında engeller.

#### `HostAdapter` Protokolü (`adapters/base.py`)
`agwf_core` tüm konak etkileşimlerini 5 küçük arayüz üzerinden enjekte alır:
1. `policy: RolePolicyProvider` — Rol, model ve effort doğrulama sözleşmesi.
2. `usage_provider: UsageFetcher` — Konak kullanım verisini normalize edilmiş `UsageSnapshot` olarak getirir (watcher daemon iş parçacığına enjekte edilir).
3. `goal_bridge: GoalBridge` — Yerel Goal durumunu okuma, duraklatma (`paused`) ve geri okuma teyidi.
4. `workspace_diff: WorkspaceDiffProvider` — Çalışma alanı dosya değişikliği / kirli dosya tespiti ve salt-okunur komut filtresi.
5. `hook_translator: HookTranslator` — Konak hook olay JSON'larını çekirdek olaylarına ve çekirdek kararlarını konak JSON yanıtına çevirir.

#### `AgwfEngine` Fiilleri ve `agwf_mcp` 1:1 Eşlemesi
`agwf_core/engine.py` içindeki `AgwfEngine`, tüm yaşam döngüsünü tipli metotlarla sunar; `agwf_core/schemas.py` her fiilin JSON Schema tanımını barındırır:

| `AgwfEngine` Metodu | `agwf_mcp` Aracı | CLI (`agwf_v2.py` / `AGWF_CMD`) | Görev |
|---|---|---|---|
| `start(mode, objective, files, ...)` | `agwf_start` | `start --mode <debate\|build> --objective "..." [--files ...]` | Çalıştırmayı başlatır, tam ağaç SHA-256 doğrular, birleşik daemon'u başlatır, `<%15` + maliyet marjı pre-flight kapısını uygular |
| `status(run_id)` | `agwf_status` | `status` | Mod, ajan slotları, kota/daemon sağlığı, bekleyen hold ve teslimat durumunu döner |
| `checkpoint(run_id, label)` | `agwf_checkpoint` | `checkpoint` | `Build` için SQLite okuma transaction'ından JSON export + dosya hash/kopya + geçici dizinde geri yükleme provası + budama (son 2) |
| `complete(run_id, summary)` | `agwf_complete` | `complete` | `DeliveryAudit` çalıştırır; eksik ajan, R1/R2 açığı, bağımsız `verifier` yokluğu veya hash kaymasında exit `2` (`INCOMPLETE_DELIVERY`) ile reddeder |
| `pause_decision(run_id, question)` | `agwf_pause_decision` | `pause-decision --question "..."` | Checkpoint alır, `status="awaiting_user_decision"` + `hold_reason="user_decision"` mühürler, daemon'u durdurur, aktif Goal'u duraklatır ve `thread/goal/get` ile teyit eder |
| `resume(run_id, trigger)` | `agwf_resume` | `resume` | Yalnızca izinli nedenlerle devam ettirir (kota sıfırlaması `user_decision`/`explicit_stop` için sert ret) |
| `confirm_quota(run_id, ...)` | *(hook içi)* | *(otomatik `UserPromptSubmit`)* | `<%15` / maliyet marjı uyarısı sonrası düz dil kullanıcı onayını mühürler |
| `on_session_start / on_user_prompt / on_pre_tool / on_post_tool / on_subagent_start / on_subagent_stop / on_stop` | *(hook katmanı)* | `v2_hook_shim.py` | Görünmez hook olay işleyicileri |

- **PATH Varsayımı Yok:** Codex `~/.codex/config.toml:213` içinde `PATH`'i ezdiği için `SKILL.md` asla çıplak `agwf` komutuna güvenmez. Birincil arayüz etkinse `agwf_*` MCP araçlarıdır; MCP yoksa `SessionStart` hook'u tek satırlık çözülmüş başlatıcıyı enjekte eder: `AGWF_CMD="& '<bundled_python>' -I -X utf8 -B '<stable_dir>/agwf_v2.py'"` (ayrıca `install_hooks.py` opsiyonel olarak Codex `PATH` dizinine `agwf-v2.cmd` bırakır).

#### Sabit v1.1 Model / Effort Politikası (`adapters/codex/policy.py`)
`agwf_core/` dışında, yalnızca `adapters/codex/policy.py` içinde kilitlidir:

| Rol | İzinli Modeller | Zorunlu Reasoning Effort | Yasaklı Effort | Otomatik Fallback |
|---|---|---|---|---|
| `coordinator` | `gpt-6.2-sol`, `gpt-6.2-astra` | **`xhigh`** | `none`, `minimal`, `low`, `medium`, `high` | **YOK (Sert Ret)** |
| `architect` | `gpt-6.2-sol`, `gpt-6.2-astra` | **`xhigh`** | `none`, `minimal`, `low`, `medium`, `high` | **YOK (Sert Ret)** |
| `verifier` | `gpt-6.2-sol`, `gpt-6.2-astra` | **`xhigh`** | `none`, `minimal`, `low`, `medium`, `high` | **YOK (Sert Ret)** |
| `implementer` | `gpt-6.2-sol`, `gpt-6.2-astra` | **`medium`** | `none`, `minimal`, `low` | **YOK (Sert Ret)** |
| `researcher` | `gpt-6.2-sol`, `gpt-6.2-astra` | **`medium`** | `none`, `minimal`, `low` | **YOK (Sert Ret)** |
| `limit_watcher` | `gpt-6.1-terra` | **`medium`** | `none`, `minimal`, `low` | **YOK (Sert Ret)** |

> **Dil Kuralı:** Tüm alt ajan görevlendirmeleri, R1/R2 tartışmaları ve iç değerlendirmeler **İngilizce**; kullanıcıya sunulan sentezler, uyarılar ve `INCOMPLETE_DELIVERY` bildirimleri **Türkçe** yürütülür.

---

### 1.3 Görünmez Hook Yaşam Döngüsü ve `.orca` İndeks Koruma Sözleşmesi

#### Gecikme, Bütünlük ve Güven Bütçesi
- **Doğrudan Python Çağrısı (`commandWindows`):** v1.1 `route.py:456-460`'taki her hook olayında 200–600 ms harcayan `powershell.exe -EncodedCommand` sarmalayıcısı kaldırılır. Codex 0.173 `ConfiguredHookHandler.commandWindows` alanı ile doğrudan paketlenmiş `python.exe -I -X utf8 -B <sabit_yol>/v2_hook_shim.py` çağrılır. Senkron hook hedefi **`<50 ms`**, enjekte edilen `additionalContext` bütçesi **`<=300 token`** (Codex'in `2.500 token` disk-spill sınırının çok altında).
- **`<5 ms` Bütünlük Doğrulama Ritmi:** Her hook çağrısında 44+ dosyayı iki kez hash'lemek yerine (`#5` §3.3), `v2_hook_shim.py` `<5 ms` içinde yalnızca `active-line.json` → `current.json` release ID → `manifest.json` SHA-256 == `receipt.manifest_sha256` zincirini doğrular. **Tam 44+ dosya ağacı SHA-256 doğrulaması** `agwf start`, `agwf resume`, birleşik daemon başlangıcı ve her watcher ölçüm döngüsünde çalıştırılır.
- **Sabit Shim Yolu:** `~/.codex/hooks.json` içinde kayıtlı `v2_hook_shim.py` yolu v2.0 sürüm güncellemelerinde değişmez; böylece Codex `[hooks.state.<key>] trusted_hash` onayı her sürümde yeniden bozulmaz.

#### Kesin `~/.codex/hooks.json` Dizi-İndeks Haritası (`.orca` Güven Koruması)
Codex `~/.codex/config.toml:379-457` hook güvenini tam dizi indeksine (`hooks.json:<event>:<group_idx>:<handler_idx>`) sabitler. `.orca/agent-hooks/codex-hook.cmd` güven hash'lerini bozmamak için `install_hooks.py` şu yerleşimi **değişmez kural** olarak uygular:

| Hook Olayı | `.orca` İndeksi (KORUNUR) | AGWF v2.0 İndeksi & Yerleşim Kuralı | Zaman Aşımı / Not |
|---|---|---|---|
| `SessionStart` | `[0]` | **`[1]` (sona eklenir)** | `5s` — Boş sohbetlerde daemon başlatmaz |
| `UserPromptSubmit` | `[1]` | **`[0]` (v1.1 slotu yerinde değiştirilir)** | `5s` — v1.1 bağlı sohbetlerde v1.1'e delege eder |
| `PreToolUse` | `[1]` | **`[0]` (v1.1 slotu TEK birleşik regex ile yerinde değiştirilir)** | `5s` — Ek grup açılmaz, `.orca` `[1]`'de kalır |
| `PostToolUse` | `[0]` | **`[1]` (sona eklenir)** | `5s` — Hızlı allowlist + koşulsuz yazma kontrolü |
| `SubagentStart` | `[0]` | **`[1]` (sona eklenir)** | `5s` — UUID ↔ `agent_path` korelasyonu |
| `SubagentStop` | `[0]` | **`[1]` (sona eklenir)** | `5s` — Taklit edilemez alt ajan bitiş kanıtı |
| `Stop` | `[0]` | **`[1]` (sona eklenir)** | `15s` — Senkron devre kesici + `DeliveryAudit` |
| `PermissionRequest` / `Interrupt` | `[0]` | **Dokunulmaz** | `.orca` olduğu gibi kalır |
| `PreModelRequest` *(koşullu)* | *(yok)* | **`[0]` (yalnızca Faz 0 senkron `Stop`'un 4.5s Goal zamanlayıcısını bekletmediğini kanıtlarsa eklenir)** | `10s` — `awaiting_user_decision`/`breaker_tripped` için `<5ms` kontrol + `pause_native_goal` + `{"continue": false}` |

**`PreToolUse[0]` Tek Birleşik Regex Eşleştiricisi (noktasız v2 işbirliği araç adları dahil):**
```regex
^(?:update_goal|apply_patch|edit_file|write_file|create_file|Bash|exec_command|write_stdin|Agent|(?:[\w.-]+\.|collaboration)?(?:spawn_agent|followup_task|send_message))$
```

#### 7 Hook Olayının Tam Çalışma Tablosu

| Hook | Hook / Runtime İçinde Ne Çalışır? | Çıktı / Yaptırım ve Özel Durumlar |
|---|---|---|
| **`SessionStart`** | Opt-out tercihini kontrol eder (kayıt yoksa **otomatik-açık**). Var olan run durumunu okur; boş sohbetlerde daemon **başlatmaz**. | ~60–120 token `additionalContext`: kompakt v2.0 sözleşmesi, çözülmüş `AGWF_CMD` (veya MCP araç adları), varsa bekleyen `awaiting_user_decision` veya önceki `INCOMPLETE_DELIVERY` uyarısı. |
| **`UserPromptSubmit`** | Çapalı doğal dil opt-out/opt-in/durum komutlarını algılar (`"AGWF kapat"`, `"disable AGWF"`, `"AGWF aç"`, `"AGWF durum"`). Gerçek kullanıcı istemi ile Goal otomatik turunu ayırır. Gerçek kullanıcı yanıtında: (a) `awaiting_user_decision` bekletmesini temizler ve spin sayacını sıfırlar; (b) `awaiting_quota_confirm` varsa ve istem iptal/dur/kapat/hayır/cancel/stop/no içermiyorsa `preflight_confirmed_at = now` mühürler (sıfır bayraklı onay). Ön sınıflandırma (`Fast`/`Debate`/`Build`) ve hafif `git status --porcelain` tabanı kaydeder; önbellekteki kota eskiyse asenkron yenileme tetikler. | `<=200` token mod + pre-flight uyarı yönergesi enjekte eder. `Fast` modunda LLM'den **0 CLI çağrısı** gerekir. |
| **`PreToolUse[0]`** | **Önce `agent_id != null` dalını işler:** Çocuk araç çağrıları asla ebeveynin `progress_tools_this_turn` sayacına yazılmaz ve yetkili `implementer` yazımı ana ajan hatası sayılmaz. `agent_id` SQLite `subagent_events`'te yoksa `$CODEX_HOME/sessions/YYYY/MM/DD/rollout-*-<agent_id>.jsonl` (önce bugün+dün UTC `<1ms`, sonra sınırlı glob) üzerinden tembel çözümlenir; **çözülemezse yazma araçlarında fail-closed ret!** Faz 0 alt ajan içi `PreToolUse` doğruluyorsa: salt okunur rollerin (`verifier`/`researcher`/`architect`/`coordinator`) tüm dosya yazmaları reddedilir, `implementer` yalnızca kendi `claimed_writes` dosyalarına yazabilir.<br>**Ana ajan (`agent_id == null`) denetimleri:** (1) `update_goal(status="blocked")` → sert ret (`pause-decision` yönlendirmesi); (2) aktif `Build` + dosya sahipliği dışında `apply_patch`/dosya-yazma veya açıkça yazan `Bash`/`write_stdin` → sert ret; (3) `spawn_agent`: birleşik daemon `healthy && refreshHealthy && refreshEpoch == control.epoch` ve `now - lastRefreshAt < adaptive_deadline` değilse VEYA kota `<=10%` ise VEYA `<15%`/maliyet-marjı onaysızsa VEYA `adapters/codex/policy.py` ihlali varsa VEYA görev plansız/çift-talepli ise → sert ret; (4) `send_message`: boşta (idle) tartışma ajanlarına gönderiliyorsa → sert ret (`followup_task` kullan uyarısı); (5) `followup_task`: R1 tamamlanmadan veya 1 eleştiri turunu aşarak çağrılıyorsa → sert ret. | Sert `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "..."}}`. Senkron `codex app-server` RPC'si **ASLA** `PreToolUse` içinde çağrılmaz. |
| **`PostToolUse`** | `agent_id == null` iken yalnızca ilerleme sağlayan araçlarda (yazma/delegasyon; salt okunur sorgulama/bekleme hariç) `progress_tools_this_turn` artırır. **Gecikme Korumalı `workspace_diff`:** AGWF'nin kendi CLI çağrıları ve katı salt okunur allowlist (`git status/diff/log`, `rg`, `Get-Content`, `Select-String`, `ls`/`dir` — yönlendirme `>`/`>>`, yazıcıya pipe veya `;`/`&&`/`||` içermiyorsa) için `workspace_diff` atlanır. `apply_patch`/dosya-yazma, `write_stdin`, allowlist dışı `Bash`, MCP yazma araçları, `spawn_agent`, `Stop` ve `complete` üzerinde **koşulsuz `workspace_diff`** çalışır. `.agent-workflow-v2-0/` dışında dosya değişikliği yakalanırsa `Fast`/`Debate` otomatik olarak `Build`'a yükselir (`dirty_unverified_files` mühürlenir). | Durumu SQLite WAL (`BEGIN IMMEDIATE`) içine yazar; Faz 0 `PostToolUse` `additionalContext` desteğini doğrularsa yükseltme uyarısını enjekte eder. |
| **`SubagentStart` / `SubagentStop`** | Faz 0 ham anahtarları belirler; eğer `agent_path`/`task_name` payload'da yoksa `SubagentStart`, `$CODEX_HOME/sessions/YYYY/MM/DD/rollout-*-<agent_id>.jsonl` 1. satırından (`session_meta.payload.source.subagent.thread_spawn.agent_path`, `#5` / `#7` #4) deterministik eşleme yapar. SQLite WAL `subagent_events` tablosuna `{agent_id, agent_path, task_id, role, status, started_at, stopped_at}` yazar. | Ana LLM tarafından taklit edilemeyen, kesin alt ajan çalıştırma ve tamamlanma kanıtı oluşturur. |
| **`Stop`** | **Kesin 6 Adımlı Öncelik Sırası:**<br>1. `agent_id != null` → hemen `{}` dön (alt ajan kapanışını `SubagentStop` yönetir).<br>2. **2-Tur Spin-Loop Devre Kesici:** Rollout kuyruğundan `task_started.turn_attribution.turn_trigger == "goal"` oku; eğer yerel Goal `active` AND `turn_trigger == "goal"` AND `active_children == 0` AND `progress_tools_this_turn == 0` AND `state_transitions_this_turn == 0` ardışık **2 tur** gerçekleşmişse → acil checkpoint + `hold_reason="user_decision"` + daemon durdur + `goal_bridge.pause_native_goal(reason="spin_breaker")` + `thread/goal/get` teyidi → `breaker_tripped=True` mühürle ve `{}` dön (**asla bloklama**).<br>3. `status in {halted, awaiting_user_decision, awaiting_quota_confirm, complete}` VEYA `remaining <= 10%` VEYA `user_stop_pending` → `{}` dön (**%10 altında veya temiz duruşta ASLA ek model turu zorlama**).<br>4. `DeliveryAudit` çalıştır: eksiksiz ise `{}` dön.<br>5. Eksik varsa `last_assistant_message` (veya rollout kuyruğundaki son asistan iletisi) ilk cümlesi `INCOMPLETE_DELIVERY:` ile başlayıp tüm eksikleri sayıyorsa → run durumunu `incomplete_delivery` yap (asla `complete` değil) ve `{}` dön.<br>6. Aksi halde (model yanlışlıkla tamamlandı iddia ettiyse veya bildirimi atladıysa): **önce** `if event.get("stop_hook_active") is True: return {}` kontrol et; sonra `(run_id, delivery_audit_fingerprint)` anahtarında `consecutive_stop_blocks < 1` ise sayacı artır (yalnızca gerçek kullanıcı istemi veya gerçek ilerleme sıfırlar — `turn_id` bazlı DEĞİL!) ve Faz 0 doğruluyorsa `{"decision": "block", "reason": "..."}` dön. | Faz 0 `Stop` bloklamasını desteklemezse ihlali SQLite'a yazar, bir sonraki `UserPromptSubmit`/`SessionStart`'ta zorunlu uyarı enjekte eder ve `agwf complete` her koşulda exit `2` ile reddeder. |

---

### 1.4 Monotonik Mod Makinesi (`Fast` / `Debate` / `Build`) ve Sert `INCOMPLETE_DELIVERY` Kapısı

```mermaid
flowchart LR
    Fast["Fast (Salt Okunur Q&A) - Snapshot yok, daemon yok"] -->|"Belirsizlik / Mimari / İnceleme"| Debate["Debate (3-Ajan İngilizce) - Metadata-only, snapshot yok"]
    Fast -->|"Herhangi bir kod/dosya yazımı"| Build["Build (Sıkı Kod Modu) - Tek yazar + Checkpoint + xhigh Verifier"]
    Debate -->|"Kod düzenleme veya kirli ağaç"| Build
    Build -.->|"ASLA düşürülmez"| Build
```

1. **`Fast` (Hafif — Salt Okunur Soru-Cevap):** Doğrudan yanıt verilir; ağır dosya kopyalaması ve arka plan daemon'u başlatılmaz. Ancak `PostToolUse` ve `Stop` üzerindeki `workspace_diff` çalışmaya devam eder; gizli bir dosya değişikliği yakalanırsa anında `Build` (`dirty_unverified_files`) durumuna yükselir.
2. **`Debate` (Hafif Depolama — 3 Ajanlı Hub-and-Spoke İngilizce Tartışma):**
   - **`DEBATE_INIT`:** Birleşik `watcher` + `UsageFetcher` daemon'unu başlatır; ağır dosya snapshot'ı **almaz** (yalnızca metadata/state kaydı). Herhangi bir ajan spawn etmeden önce `<%15` + maliyet-marjı pre-flight kapısını uygular.
   - **Varsayılan Kadro (Kota Verimli & Kilitli Politika Uyumlu):** **1× `xhigh` + 2× `medium`** — mimari/tasarım için `architect` (`xhigh`) [veya kod incelemesi için `verifier` (`xhigh`)] + `researcher` (`medium`, ampirik/kod tabanı merceği) + `researcher` (`medium`, adversariyel/uç-durum merceği). **2× `xhigh`** (`architect` + `verifier` + `researcher`) yalnızca yüksek riskli / güvenlik incelemelerinde ve kalan kota **`>= %25`** iken seçilir.
   - **`R1_POSITIONS`:** `slot_limit` kontrol edilir (`max_parallel = min(3, slot_limit - 1)`): yeterli slot varsa 3 paralel, `slot_limit == 3` ise `2 + 1` dalga, `slot_limit == 2` ise `1 + 1 + 1` seri yürütülür. Her ajan `fork_turns="none"` ile akranlarını görmeden `<=400 kelime` yapısal İngilizce pozisyon üretir. Tur zaman aşımı: **180 sn**.
   - **Sert Mid-Debate Kapısı (R1 → R2):** R1 bitiminde canlı watcher durumu yeniden okunur. Kalan kota `<= %10` veya %10'a tükenme ufku `<= 120s` ise R2 iptal edilir, R1 özeti checkpoint'lenir, çalışma güvenli durdurulur ve `INCOMPLETE_DELIVERY: debate R2 halted at quota floor` bildirilir.
   - **`R2_CRITIQUE`:** Ana ajan R1 çıktılarını `<=600 kelime` tek İngilizce özet haline getirip aynı 3 sıcak ajana `collaboration.followup_task` ile gönderir (`O(N)=3` çağrı, sıfır akran kilitlenmesi, ajan başı `<=300 kelime` çapraz eleştiri, 1 tur kesin üst sınır, `send_message` hook tarafından reddedilir). Tur zaman aşımı: **120 sn**. Zaman aşımına düşen ajan `collaboration.interrupt_agent` ile kesilir, `agent_timeout` kaydedilir ve `INCOMPLETE_DELIVERY` durumuna geçilir.
     - *Faz 0 Fallback Yolları:* Faz 0 `followup_task` için 2. `SubagentStop` oluşmadığını gösterirse R2 tamamlama kanıtı çocuk rollout `turn_context >= 2` + turn-2 `task_complete` + `list_agents` çıktı hash farkı ile doğrulanır; tamamlanmış ajanlar yeniden kullanılamıyorsa R2 için yalnızca `<=600` kelimelik R1 özetiyle 3 taze ajan (`fork_turns="none"`) başlatılır.
   - **`R3_SYNTHESIS`:** Yalnızca 6 kilometre taşının (`3× R1 + 3× R2`) tamamı doğrulandığında açılır. Ana koordinatör Türkçe sentez (uzlaşılan noktalar, itirazlar, ödünleşimler, net öneri) sunar ve `complete` çağırır.
3. **`Build` (Sıkı Kod-Düzenleme Modu — Toplu Doğrulama):**
   - **`BUILD_INIT`:** Birleşik daemon başlatılır, pre-flight kapısı uygulanır, proje-göreli tek-yazarlı `writes` sahiplikleri kilitlenir (çakışan yazma talebi reddedilir).
   - **`IMPLEMENTING`:** Yetkili yazar (`implementer` `medium` veya planlı sınırlı ana düzenleme) sahip olduğu dosyalarda **toplu (batched)** düzenlemeleri yapar ve yerel testleri çalıştırır (her tekil yama için ayrı `xhigh` verifier çalıştırılmaz).
   - **`CHECKPOINTING`:** Yazar durulunca `checkpoint.py` SQLite okuma transaction'ı içinden kanonik `state.json` ihraç eder (asla canlı WAL `.db` dosyasına `shutil.copy2` yapmaz; isteğe bağlı `sqlite3.Connection.backup()` kullanır), değişen/silinen dosyaları hash'leyip kopyalar, ayrı geçici dizinde **geri yükleme provası (restore rehearsal)** yapar ve güncel + önceki checkpoint'i koruyarak eskisini budar.
   - **`VERIFYING`:** Bağımsız `verifier` (`xhigh`, `fork_turns="none"`, üreticiden farklı `agent_id`) çağrılır. Girdisi **kesin olarak sınırlandırılmıştır**: `{git diff, değişen yollar + output_hashes, kabul kriterleri, test özeti}` — asla tam sohbet dökümü verilmez.
   - **`COMPLETE`:** Yalnızca `verifier` onayı + `current_disk_hashes == verified_hashes` + `dirty_unverified_files == ∅` + doğrulanmış checkpoint sağlandığında açılır. Doğrulama sonrası herhangi bir dosya değişimi onayı anında geçersiz kılar (`CHECKPOINTING -> VERIFYING` yeniden zorunlu olur).
4. **Sert `INCOMPLETE_DELIVERY` Kapısı (`agwf_core/delivery.py`):**
   - `agwf complete` şu koşullardan herhangi biri ihlal edilirse exit kodu `2` ile kesin reddeder: planlanan bir ajan veya Debate R1/R2 slotu `subagent_events` içinde doğrulanmış bitiş kaydına sahip değilse; `Build` için üreticiden farklı `agent_id`'ye sahip bağımsız verifier onayı yoksa; dosya hash'leri doğrulamadan sonra kaydıysa veya kirli/doğrulanmamış dosya varsa.
   - Ana ajan kendi kendini doğrulayamaz ve eksik kalan ajanın rolünü sessizce üstlenemez; ilk cümlesinde `INCOMPLETE_DELIVERY: <eksik kalemler>` beyanı zorunludur.

---

### 1.5 Kota, Birleşik Epoch-Bağlı Daemon ve Spin-Loop Mimarisi

#### Tek Birleşik Epoch-Bağlı Daemon (`watcher.py` + `usage_provider.py`)
v1.1'deki 2 ayrı daemon mimarisi (`monitor.py` + opsiyonel `usage_refresh.py`) `lifecycle.lock` öz-kilitlenmesi, devir yarışı ve LLM tarafından atlanabilme açıklarına yol açıyordu (`#5` §3.1, `#7` #8). v2.0 bunu tek bir epoch-bağlı daemon altında birleştirir:
- **Süreç Gözetimi (`process.py`):** `CREATE_NO_WINDOW | CREATE_SUSPENDED` + Win32 Job Object (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`) → `AssignProcessToJobObject` → `ResumeThread` → PID + `GetProcessTimes` (`windows-filetime`) canlılık ve ilk heartbeat doğrulaması → `detach()`. Başlatma hatasında yetim süreç bırakmaz, başarıda hook çıkışından sonra güvenle yaşar.
- **Kilit-İzole `UsageFetcher` İş Parçacığı:** Ana döngü her 1 saniyede heartbeat yazar ve kota/lease değerlendirir (`HEARTBEAT_MAX_AGE = 5s`). Ayrı `UsageFetcher` thread'i `codex.exe app-server --listen stdio:// --disable hooks --disable plugins` RPC'sini (`account/rateLimits/read`) **hiçbir kilidi tutmadan**, kendi `OwnedProcess` Win32 Job Object'i içinde **15 saniye timeout** ile yürütür. Yalnızca dönen veriyi duruma işlemek ve atomik `health.json` yazmak için `<1 ms` yazma kilidi alır. Böylece yavaş RPC'ler 1s heartbeat döngüsünü asla dondurmaz.
- **Dead-Zone Düzeltmesi:** v1.1 `usage_refresh.py:97` (`if now < refresh_at or now >= deadline: continue`) hatası düzeltilir; yenileme `now >= refresh_at` olduğu sürece (`deadline` geçilmiş olsa bile, `SAVE_AND_STOP` mandallanmadığı sürece) sürekli denenir.
- **Kabuksuz `<5 ms` `codex.exe` Keşfi (`discovery.py`):** PowerShell/Appx çağrısı yapmadan Win32 `CreateToolhelp32Snapshot` + `QueryFullProcessImageNameW` ile ata PID'ler yürünerek çalışan `codex.exe` `<5 ms`'de bulunur (yalnızca Codex altında değilse `CODEX_EXECUTABLE` env / önbellekli Appx fallback), symlink/hardlink kontrolünden geçirilir ve epoch boyunca SHA-256 ile sabitlenir.
- **Sert Dispatch Kapısı:** Daemon `health.json` içine `{healthy, refreshHealthy, refreshEpoch, lastRefreshAt, lastRefreshError, accountKey}` yazar. Hem `AgwfEngine` hem `PreToolUse(spawn_agent)` şu koşul sağlanmıyorsa dispatch'i reddeder: `healthy and refreshHealthy and refreshEpoch == control.epoch and (now - lastRefreshAt) < adaptive_deadline`.

#### Kota Eşikleri ve Dinamik Maliyet Marjı (`agwf_core/quota.py`)
v1.1'deki tüm `25%` / `20%` / `(80 - used) / rate` sabitleri (`workflow.py:574-593, 1277, 1359, 2009, 2089, 2300`; `monitor.py:580, 670`) temizlenerek v2.0 sözleşmesine geçirilir:
- **Pre-Flight Uyarı Kapısı (Spawn Öncesi):** `remaining_300m < 15%` (kilitli 5 saatlik pencere kuralı) **VEYA** `min(decision_windows) - estimated_run_cost <= 10%` olduğunda hiçbir ajan spawn edilmeden kullanıcı uyarılır (yüzde + sıfırlama zamanı ile). Muhafazakâr maliyet tabanları: `Build = %6`, varsayılan `Debate (1×xhigh+2×medium) = %8`, yüksek riskli `Debate (2×xhigh) = %12` (veya gözlenen tüketim hızı `observed_drain_rate * est_mins` daha yüksekse o kullanılır). Örnek: `%16` kota ile Debate açılmak istenirse `16 - 8 = 8 <= 10%` olduğundan `%16 → %0` uçurumuna düşmeden önce durdurulup onay istenir.
- **`awaiting_quota_confirm` + Aktif Goal Koruması:** Pre-flight uyarısı tetiklendiğinde `goals_1.sqlite` (`<2 ms` read-only) üzerinde aktif bir yerel Goal varsa hemen `status="awaiting_quota_confirm"`, `hold_reason="user_decision"` mühürlenir ve `goal_bridge.pause_native_goal(reason="user_decision")` + `thread/goal/get` teyidi ile Goal duraklatılır. Böylece kullanıcı onayı beklenirken Codex Goal zamanlayıcısının 4–11 saniyede bir boş tur çevirmesi (`OLAY.md`) imkânsız hale gelir.
- **`<= %20` (`CHECKPOINT_REQUIRED`):** Bir sonraki görev/toplu düzenleme öncesi doğrulanmış checkpoint tetiklenir. Uyarlamalı yenileme aralığı sıkılaşır: `>35% → 240s`, `>20% → 120s`, `>15% → 60s`, `>10% → 30s`.
- **`<= %10` veya Tükenme Ufku `<= 120s` (`SAVE_AND_STOP`):** `horizon = max(0, (90 - used) / rate)` `min(300m, 10080m)` pencerelerinde (veya aktif sınırlı haftalık istisna altında yalnızca `300m`) hesaplanır. Mandallandığında yeni dispatch donar, checkpoint alınır, daemon durdurulur, aktif Goal `hold_reason="quota_wait"` ile duraklatılır ve geri okuma teyidi yapılır.

#### `awaiting_user_decision` ve 2-Tur Spin-Loop Devre Kesici (`decision_hold.py` + `goal_bridge.py`)
1. **1. Tur — Kooperatif Duraklatma (`pause-decision --question "..."`):** Bağımsız iş kalmadığında model çağırır → `Build` ise checkpoint (değilse metadata) alınır → `status="awaiting_user_decision"`, `hold_reason="user_decision"` yazılır → daemon durdurulur → `goals_1.sqlite` hızlı yolunda aktif Goal varsa `goal_bridge.pause_native_goal(reason="user_decision")` çağrılır ve `thread/goal/get` ile `status == "paused"` geri okunarak doğrulanır.
2. **2. Tur — Deterministik Devre Kesici (`Stop` Hook):** Model `pause-decision` çağırmayı unutursa, `Stop` hook'u `rollout-*-<session_id>.jsonl` kuyruğundan `task_started.turn_attribution.turn_trigger == "goal"` okur. Ardışık 2 turda `turn_trigger == "goal" and active_children == 0 and progress_tools_this_turn == 0 and state_transitions_this_turn == 0` saptandığında devre kesici otomatik ateşlenir, checkpoint + `hold_reason="user_decision"` + `goal_bridge.pause_native_goal(reason="spin_breaker")` (post-`task_complete` `turn_id` kabulüyle, 10s `OwnedProcess` timeout) + `thread/goal/get` teyidi çalıştırılır. (Faz 0 senkron `Stop`'un 4.5s Goal zamanlayıcısını bekletmediğini gösterirse `PreModelRequest[0]` backstop'ı 1 ek tur içinde aynı duraklatmayı tamamlar.)
3. **Kesin Otomatik Devam İzolasyonu:** Kota sıfırlama / `account_wake` tetikleyicileri yalnızca `state.hold_reason == "quota_wait"` kayıtlarını açabilir. `user_decision` ve `explicit_stop` kayıtları gerçek bir kullanıcı mesajı gelene dek **sonsuza kadar** otomatik devamdan muaftır.

---

### 1.6 Kullanıma Hazır ~1 Sayfalık `skills/agent-workflow-v2-0/SKILL.md` Taslağı

```markdown
---
name: agent-workflow-v2-0
description: Zero-command autonomous orchestrator for Codex. Auto-enabled per chat (opt-out).
---
# AGWF v2.0
Active automatically in every new chat (opt-out: user says "AGWF kapat" / "disable AGWF"). Invoke AGWF via `agwf_*` MCP tools or the `AGWF_CMD` launcher injected at session start. Hooks and Python enforce mechanics, model policy, quota, checkpoints, and locks — never bypass denied hooks or edit state directly.

## Modes (auto-selected from user intent)
- **Fast** (read-only Q&A): Answer directly. No file edits, no snapshot overhead.
- **Debate** (ambiguity, architecture, review): Start with `start --mode debate --objective "<task>"`.
  1. Spawn 3 independent specialists in parallel (`fork_turns: "none"`) for English positions (<=400 words each): default **1× `xhigh`** (`architect`, or `verifier` for code review) + **2× `medium`** (`researcher` empirical + `researcher` adversarial); use 2× `xhigh` only for high-stakes/security review when quota >=25%.
  2. After all 3 finish and mid-debate quota >10%, send 1 bounded English cross-critique round via `followup_task` (never `send_message`) to the same 3 agents (<=300 words each).
  3. Deliver Turkish synthesis (consensus, objections, trade-offs, recommendation), then run `complete`.
- **Build** (EVERY code-touching task): Before editing any file, run `start --mode build --objective "<task>" --files <paths>`.
  - Single-writer ownership per file. Batch edits cleanly, run tests, then run `checkpoint`.
  - Spawn an independent `verifier` (`xhigh`, `fork_turns: "none"`) with bounded `{git diff, changed paths + output_hashes, criteria, test summary}`, then run `complete`.
  - Any file mutation in Fast/Debate auto-escalates to Build; Build never downgrades.

## Hard Rules
1. **INCOMPLETE_DELIVERY:** Never claim completion if any planned agent or `verifier` did not finish or files drifted after verification. Never silently fill in for missing agents. If incomplete, your **very first sentence** MUST begin with `INCOMPLETE_DELIVERY:` listing every missing item.
2. **Quota:** Automatic `usage-refresh` is hard-gated (dispatch refused if unhealthy). Before Debate/Build, if 5h quota <15% (or projected margin <=10%), warn the user BEFORE spawning any agent (active native Goals pause under `user_decision`). At <=20%, checkpoint. At <=10%, stop immediately, checkpoint, and halt.
3. **User Decisions:** When blocked on user input with no independent work left, immediately call `pause-decision --question "<q>"` (checkpoints, stamps `user_decision`, pauses native Goal and verifies read-back). Never call `update_goal(status="blocked")`.
4. **Fixed Model Policy (no fallback):** `coordinator`/`architect`/`verifier`=`xhigh`; `implementer`/`researcher`=`medium`; models `gpt-6.2-sol`/`gpt-6.2-astra` (`limit_watcher`=`gpt-6.1-terra`/`medium`); `none`/`minimal`/`low` forbidden. Peer comms in English; user output in Turkish.
```

---

## 2. Kritik Eleştiriler ve Alınan Önlemler

### 2.1 Kapatılan Tüm Kritik Bulgular (`#7` Maddeleri 1–12 + `#9` Bug A/B & 3 Windows Kuralı)

| # | Kaynak & Kritik Bulgu (Kanıtlı) | Kabul Edilen Kesin Mühendislik Çözümü (`#8` + `#10`) |
|---|---|---|
| **1** | **%16 Kota Uçurumu & 2× `xhigh` Debate Tüketimi** (`#7` #1 — `spin-review-20261207/state.json:675-698`: tek `researcher` + ana ajan 456s'de %23 / `4.07%/dk` tüketti; 2×`xhigh` Debate %16'dan %0-4'e çakılıyordu; v1.1 `25/20/(80-used)` sabitleri) | Varsayılan Debate kadrosu **1× `xhigh` + 2× `medium`** (2× `xhigh` yalnızca `>=%25` yüksek riskli incelemede); pre-flight `<%15` (5h) **VE/VEYA** `min(decision_windows) - est_cost <= %10` (`Build=6%`, `Debate=8%`, `2×xhigh=12%`); **R1→R2 arası sert Mid-Debate kapısı** (`<=%10` veya `<=120s` → iptal + `INCOMPLETE_DELIVERY`); tüm v1.1 sabitleri `20/10/(90-used)/rate` ile değiştirildi; `Build` `verifier` girdisi `{git diff, paths+output_hashes, criteria, test summary}` ile sınırlandı. |
| **2** | **`agwf` CLI `PATH` Üzerinde Yok & Her `Bash`'ta Gecikme Vergisi** (`#7` #2 — `config.toml:213` `PATH`'i eziyor; her `Bash`'ta `git status` Windows'ta 50–300ms ekler) | Birincil arayüz `agwf_*` MCP araçları; MCP yoksa `SessionStart` tek satır çözülmüş `AGWF_CMD` enjekte eder (+ opsiyonel `agwf-v2.cmd`). `PostToolUse(Bash)` AGWF CLI'ı ve yönlendirmesiz/zincirsiz katı salt-okunur allowlist için `workspace_diff`'i atlar; tüm yazma araçları, `write_stdin`, allowlist dışı `Bash`, `spawn_agent`, `Stop` ve `complete`'te koşulsuz çalıştırır. |
| **3** | **`write_stdin`/MCP Yazma Kaçağı & `agent_id != null` Eksikliği** (`#7` #3 — `native-agent-gpt54.json`, `config.toml:129,331`, `native-agent-acceptance.json:675-779`) | `PreToolUse[0]` tek regex'ine `write_stdin` eklendi; `Stop` + `complete` koşulsuz `workspace_diff` MCP/shell kaçaklarını yakalayıp `Build`'a yükseltir. `agent_id != null` dalı ebeveyn sayaçlarını kirletmez, yetkili `implementer` yazımını ana ajan hatası saymaz; alt ajan içi `PreToolUse` doğrulandığında salt-okunur rollerde tüm yazmaları reddeder ve `implementer`'ı `claimed_writes` ile kısıtlar. |
| **4** | **`SubagentStart`/`SubagentStop` UUID ↔ `task_name` Kopukluğu** (`#7` #4 — `spawn_agent` `task_name` döner, hook'lar yalnızca `agent_id` UUID verir) | Faz 0 tüm ham anahtarları döker; `agent_path` yoksa `SubagentStart`, `$CODEX_HOME/sessions/YYYY/MM/DD/rollout-*-<agent_id>.jsonl` 1. satırındaki `session_meta.payload.source.subagent.thread_spawn.agent_path` alanından deterministik korelasyon yapıp SQLite WAL `subagent_events` tablosuna yazar. |
| **5** | **`Stop` Hook'un %10 Altında Ek Tur Zorlaması & Sonsuz Blok Riski** (`#7` #5) | Kesin 6 adımlı `Stop` öncelik sırası: (1) `agent_id != null` atla, (2) 2-tur devre kesici → pause + `{}`, (3) `halted`/`awaiting_user_decision`/`awaiting_quota_confirm`/`complete`/`<=10%`/`user_stop_pending` → ASLA bloklama, (4) `DeliveryAudit`, (5) ilk cümle `INCOMPLETE_DELIVERY:` varsa `incomplete_delivery` yapıp temiz çık, (6) yalnızca ihlalde tek seferlik blok. |
| **6** | **Sıfır Komutlu `<%15` Onayı & `UserPromptSubmit`'ten Bağımsız Goal Turu Tespiti** (`#7` #6 — Goal otomatik turları `UserPromptSubmit` tetiklemeyebilir) | Pre-flight uyarısı `status="awaiting_quota_confirm"` mühürler; bir sonraki gerçek kullanıcı mesajı iptal kelimesi içermiyorsa `UserPromptSubmit` bayraksız `preflight_confirmed_at` mühürler. `Stop` devre kesici `UserPromptSubmit`'e güvenmek yerine doğrudan `rollout-*-<session_id>.jsonl` içindeki `task_started.turn_attribution.turn_trigger == "goal"` (`goal_card.py:98`) alanını okur. |
| **7** | **`followup_task` Belirsizliği, `send_message` Deadlock, `slot_limit < 4` & Asılı Ajan** (`#7` #7 — `send_message` yeni tur başlatmaz; `workflow.py:2007` `slot_limit-1`) | Faz 0 `followup_task` yeniden kullanımı ve 2. `SubagentStop` olayını dener; deterministik 2 fallback tanımlı (rollout `turn_context>=2` + `task_complete` veya R1 özetli taze R2 ajanları). `PreToolUse` boşta tartışma ajanına `collaborationsend_message`'ı reddeder; `slot_limit < 4` için otomatik `2+1` / `1+1+1` dalga gruplaması yapılır; R1=180s / R2=120s zaman aşımında `interrupt_agent` → `INCOMPLETE_DELIVERY`. |
| **8** | **Auto `usage-refresh` Başlatma Öz-Kilitlenmesi, Dead-Zone Hatası, Yetim `codex.exe` & 2-Daemon Bölünmesi** (`#7` #8 — `candidate.py:665`, `usage_refresh.py:35,97`, `account_wake.py:55`) | `monitor` + `usage-refresh` **tek epoch-bağlı daemon** içinde birleştirildi (`agwf_core/watcher.py` + enjekte `UsageFetcher` thread). `lifecycle.lock` öz-kilitlenmesi ve çift daemon yarışları yok oldu. Her `codex app-server` çağrısı Win32 Job Object (`OwnedProcess`, `timeout=15s`) içine alındı; `usage_refresh.py:97` `now >= deadline` dead-zone hatası giderildi; `codex.exe` Win32 `CreateToolhelp32Snapshot` + `QueryFullProcessImageNameW` ile `<5ms`'de kabuksuz keşfedilir. |
| **9** | **Canlı SQLite WAL Checkpoint Bozulması & `O_EXCL` Kilit TOCTOU** (`#7` #9 — canlı WAL `.db`'ye `shutil.copy2` bozuk snapshot üretir; PID-reap `O_EXCL` yarışa açıktır) | Tüm yazmalar kısa ömürlü `closing()` bağlantılarıyla SQLite `BEGIN IMMEDIATE` (`busy_timeout=5000`); `checkpoint.py` asla canlı WAL'a `shutil.copy2` yapmaz — okuma transaction'ı içinden kanonik `state.json` ihraç eder (+ opsiyonel `sqlite3.Connection.backup()`). Kilitler OS-kernel advisory (`msvcrt.locking` / `fcntl.flock`) ile sıfır TOCTOU sağlar. |
| **10** | **`goal_bridge` (`stop-main-turn`) `Stop` İçinde Kırılıyor & 4.5s Goal Zamanlayıcısı ile Yarışıyor** (`#7` #10 — `account_wake.py:1169-1225`, `OLAY.md` 4.5s) | `goals_1.sqlite` `<2ms` read-only hızlı yolu (aktif Goal yoksa `codex app-server` hiç açılmaz); `pause_native_goal` `quota_wait \| user_decision \| spin_breaker` için genelleştirildi ve `task_complete` sonrası `Stop` `turn_id`'sini (son 60s + goal eşleşmesi ile) kabul eder; `Stop` içinde senkron (`timeout: 15`) çalışır + Faz 0 yarış probu ve koşullu `PreModelRequest[0]` backstop'ı eklendi. |
| **11** | **`hooks.json` Dizi-İndeks Kayması `.orca` Güven Hash'lerini Bozuyor** (`#7` #11 — `config.toml:379-457`) | `install_hooks.py`, `UserPromptSubmit[0]` ve `PreToolUse[0]` slotlarını yerinde değiştirir (`.orca` `[1]`'de kalır), diğer 5 olayı `[1]`'e ekler (`.orca` `[0]`'da kalır), `PermissionRequest`/`Interrupt`'a dokunmaz, zaman damgalı yedek alır ve `hooks/list` ile tüm `.orca` girdilerinin `trustStatus: "trusted"` kaldığını doğrular. |
| **12** | **`<50ms` Hook İçinde Tam Manifest Hash Maliyeti, `route.py` Kırılması & Eksik Rollback** (`#7` #12 — `test_candidate_coexistence.py:99`, `config.toml:303`) | `route.py` tüm v1.1 CLI bayraklarıyla %100 geriye uyumlu korunur; v2.0 `v2_hook_shim.py` + `agwf_v2.py` kullanır. `agent-workflow-current/SKILL.md` sürüm farkındalıklı giriş olur. Hook'ta `<5ms` `active-line -> current -> manifest_sha256` doğrulaması, yaşam döngüsü/ölçüm sınırlarında tam ağaç SHA-256 yapılır. `agwf-v2 rollback` atomik `active-line.json` dönüşü + daemon durdurma + `.agent-workflow-v2-0/` koruma + `--restore-hooks` sağlar. |
| **Bug A** | **`Stop` max-1 Mandalı Yeni `turn_id` ile Kırılıyor** (`#9` #1 — zorlanan düzeltme turu yeni `turn_id` alırsa 2., 3. blok döngüsü oluşur) | İlk kontrol `if event.get("stop_hook_active") is True: return {}` olarak kilitlendi; max-1 sayacı `turn_id` yerine **`(run_id, delivery_audit_fingerprint)`** anahtarına (`consecutive_stop_blocks < 1`) bağlandı (yalnızca gerçek kullanıcı istemi veya gerçek ilerleme sıfırlar). |
| **Bug B** | **Aktif Goal Altında `awaiting_quota_confirm` Yeni Bir `OLAY.md` Spin-Loop Başlatıyor** (`#9` #2 — <%15 uyarısı beklerken aktif Goal 4-11s'de bir kalan kotayı yakar) | `<%15` / maliyet-marjı uyarısı tetiklendiğinde `goals_1.sqlite` aktif yerel Goal gösteriyorsa anında `hold_reason="user_decision"` mühürlenir, `goal_bridge.pause_native_goal(reason="user_decision")` + `thread/goal/get` teyidi yapılır, daemon durdurulur ve kullanıcı onayına kadar kota sıfırlamasıyla otomatik devam yasaklanır. |
| **Win-1** | **OS Advisory Kilit Dosyasının `finally:` İçinde Silinmesi** (`#9` #3a — Windows açık tutamacı silmeyi reddeder; POSIX `flock` inode dışlamasını kırar) | `agwf_core/locks.py`: her run/store için kalıcı sabit `.lock` dosyası (`msvcrt.locking` / `fcntl.flock`); `finally:` içinde **ASLA `unlink()` edilmez**, yalnızca kilit çözülüp fd kapatılır. |
| **Win-2** | **Bilinmeyen `agent_id != null` İçin Fail-Open Riski** (`#9` #3b — `SubagentStart` öncesi veya yarış anında `PreToolUse` gelmesi) | `hooks.py`: bilinmeyen `agent_id` için `sessions/YYYY/MM/DD/rollout-*-<agent_id>.jsonl` (önce bugün+dün UTC `<1ms`, sonra sınırlı glob) tembel çözümlemesi; hâlâ çözülemezse tüm dosya yazma araçlarında **fail-closed (`permissionDecision: "deny"`)**. |
| **Win-3** | **15s `codex app-server` RPC Sırasında 1s Heartbeat Tıkanması** (`#9` #3c — `HEARTBEAT_MAX_AGE = 5s` düşerse yanlış sağlıksızlık oluşur) | `watcher.py` & `usage_provider.py`: `UsageFetcher` 15s `OwnedProcess` RPC'sini tamamen kilit dışında yürütür; yazma kilidini yalnızca `<1 ms` durum güncellemesi ve atomik `health.json` yazımı için alır. |

### 2.2 Kalan 4 Risk (Faz 0 ve Faz 4 Kapılarına Bağlı)

1. **Codex 0.173+ Çalışma Zamanı Hook Sözleşmeleri (Faz 0 Bloklayıcı Kapı):** `apply_patch` `PreToolUse` kapsamı, `Stop` `decision: "block"` + `last_assistant_message`, `SubagentStart`/`SubagentStop` tam anahtarları + `followup_task` 2. tur yeniden kullanımı/olayları, senkron `Stop` vs 4.5s Goal zamanlayıcısı sıralaması, `commandWindows` doğrudan Python gecikmesi ve `hooks.json` için `trusted_content_hash` davranışı repoda henüz ampirik olarak test edilmemiştir. Her biri için Faz 0 probu ve önceden tasarlanmış deterministik fallback hazırdır.
2. **Konak Platformunun Atomik Olmayan Sınırları:** (a) `PreToolUse` onayı ile yerel `spawn_agent` tahsisi arasında host CAS yoktur (`#5` §2); (b) `thread/goal/set` beklenen-durum CAS desteklemez (`#5` §4), otomatik duraklatma ile kullanıcının aynı milisaniyede Goal değiştirmesi arasında dar bir yarış kalır; (c) Codex senkron `Stop` hook'unu beklemeden yeni Goal turu başlatırsa `PreModelRequest` backstop'ı `native-hook-boundary.json`'da gözlendiği gibi en fazla 1 ek istek sonrası duraklatır (en kötü senaryoyu 31 turdan 2–3 tura indirir).
3. **Tek Seferlik Kullanıcı Hook Güven Onayı (Faz 4 Doğrulamalı):** `~/.codex/hooks.json` içine yeni v2.0 girdilerinin yazılması Codex'te tek seferlik kullanıcı onayı (`config.toml [hooks.state]`) gerektirir. Sabit `v2_hook_shim.py` yolu sayesinde sonraki v2.0 sürüm güncellemelerinde yeniden güven istemi doğmaz.
4. **Uçuş Sırasında Kota Aşımı (In-Flight Overshoot):** Halihazırda çalışan bir `xhigh` üretim turu yerel watcher tarafından orta yerde kesilemez; aynı hesaptaki *başka* açık Codex sohbetlerinden gelen yoğun paralel tüketim %10 tabanını uçuş sırasında aşabilir (dinamik maliyet-marjı pre-flight + 120s erken rezerv ufku + R1→R2 mid-debate kapısı ile sınırlandırılmıştır).

---

## 3. Faz-Bazlı Uygulama Planı (Faz 0 → Faz 4)

> **Paralellik Notu:** **Faz 0**, **Faz 2** (`adapters/codex/`) başlamadan önce **zorunlu bloklayıcı kapıdır**. Buna karşılık **Faz 1 (`agwf_core/`)** %100 konak-bağımsız saf Python olduğundan Faz 0 ile paralel veya Faz 0 hemen ardından sıfır riskle geliştirilebilir.

---

### Faz 0: Ampirik Codex 0.173+ Hook & Goal-Timer Probu *(Faz 2 Öncesi Zorunlu Kapı)*

- **Amaç:** Repoda henüz kanıtlanmamış 7 Codex 0.173+ çalışma zamanı davranışını izole geçici `CODEX_HOME` üzerinde ampirik olarak ölçüp kilitlemek ve gerekirse önceden tanımlı fallback yollarını seçmek.
- **Dosya Sınırları:**
  - **Oluşturulacak:** `tooling/probes/phase0_codex_hook_probe.py`, `reports/agwf-v2-phase0-probe/probe-results.json`, `reports/agwf-v2-phase0-probe/SUMMARY.md`.
  - **Değiştirilecek:** Yok.
  - **Dokunulmaz:** `skills/agent-workflow-v1-1/**`, `skills/agent-workflow-current/**`, `tooling/tests/**`, canlı `~/.codex/**`.
- **v1.1'den Taşınacak vs Yeni:** Yeni prob betiği; izole loopback App Server başlatma deseni mevcut `tooling/` probe örneklerinden (`native-hook-boundary.py`, `native-agent-probe.py`, `goal-block-guard-desktop.py`) esinlenir ama mevcut dosyaları değiştirmez.
- **7 Zorunlu Ampirik Prob ve Deterministik Fallback Matrisi:**

| Prob | Ölçülen Gerçeklik (`codex-cli 0.173.0-alpha.4.1`) | Beklenen İdeal Yol | Olumsuz Sonuçta Kilitli Fallback (Faz 2'ye Girer) |
|---|---|---|---|
| **P0-1** | Yazılabilir sandbox'ta `apply_patch`, `Bash`/`exec_command`, `write_stdin` için `PreToolUse` tam `tool_name`/`tool_input` ve alt ajanlarda (`agent_id != null`) `PreToolUse` tetiklenmesi | Tüm yazmalar `PreToolUse` ile engellenir; alt ajan içi yazma sahipliği `PreToolUse`'ta zorlanır | `apply_patch` gelmezse `PostToolUse` + `Stop` + `complete` koşulsuz `workspace_diff` + `Build` eskalasyonu; alt ajan `PreToolUse` yoksa `SubagentStop` sonrası owned-path diff denetimi |
| **P0-2** | `PostToolUse` `additionalContext` enjeksiyonu ve `tool_output` varlığı | Yükseltme uyarısı anında `PostToolUse` çıktısıyla enjekte edilir | Uyarı SQLite'a yazılıp bir sonraki `PreToolUse`/`UserPromptSubmit` veya `Stop` akışında zorunlu bildirilir |
| **P0-3** | `SubagentStart`/`SubagentStop` ham stdin JSON tüm anahtarları (`agent_path`/`task_name` var mı?) | Varsa doğrudan payload'dan okunur | Yoksa `SubagentStart` içinde `$CODEX_HOME/sessions/YYYY/MM/DD/rollout-*-<agent_id>.jsonl` 1. satır `session_meta` korelasyonu (`<1ms` UTC bugün/dün + glob) |
| **P0-4** | Tamamlanmış R1 ajanının `followup_task` ile yeniden kullanımı + 2. `SubagentStart`/`SubagentStop` olayı | Aynı 3 sıcak ajana `followup_task`, 6 `SubagentStop` kaydı | Yeniden kullanılabilir ama 2. `SubagentStop` yoksa → çocuk rollout `turn_context >= 2` + turn-2 `task_complete` + `list_agents` hash farkı; yeniden kullanılamıyorsa → R1 özetiyle 3 taze R2 ajanı (`fork_turns="none"`) |
| **P0-5** | `Stop` hook `{"decision": "block", "reason": "..."}` desteği + `last_assistant_message` ve `stop_hook_active` stdin alanları | Eksik `INCOMPLETE_DELIVERY:` beyanı 1 kez bloklanıp düzelttirilir | `last_assistant_message` yoksa rollout kuyruğundan okunur; `block` yoksayılıyorsa ihlal SQLite'a yazılıp sonraki turda enjekte edilir ve `agwf complete` kesin exit `2` reddeder |
| **P0-6** | Senkron `Stop` (`timeout: 15`) vs Codex 4.5s Goal otomatik tur zamanlayıcısı + Goal turlarının `UserPromptSubmit` tetikleyip tetiklemediği | Codex senkron `Stop`'u bekler; 2. turda 0 ek turla duraklatılır | Beklemiyorsa `PreModelRequest[0]` backstop'ı etkinleştirilir (`<5ms` kontrol + `pause_native_goal` + `{"continue": false}`); `UserPromptSubmit` tetiklenmese bile `turn_trigger == "goal"` rollout'tan okunur |
| **P0-7** | `commandWindows` doğrudan `python.exe` başlatma gecikmesi vs `powershell.exe` + `hooks.json` betiklerinde `trusted_content_hash` kontrolü | `commandWindows` `<50ms`, sabit shim yolu güveni korur | `commandWindows` desteklenmiyorsa minimal `.cmd` sarmalayıcı (`<30ms`, PowerShell yok); `trusted_content_hash` etkinse `v2_hook_shim.py` değişmez ince delegatör olarak kilitlenir |

- **Kabul Kriterleri:** 7 probun tamamı izole `CODEX_HOME` üzerinde koşar, makine okunur `probe-results.json` ve karar matrisli `SUMMARY.md` üretir, canlı `~/.codex/` değişmemiştir.
- **Doğrulama Komutu:**
```powershell
python -X utf8 -B tooling/probes/phase0_codex_hook_probe.py --output-dir reports/agwf-v2-phase0-probe
```

---

### Faz 1: `agwf_core/` — Saf Python Çekirdek ve Kaos Test Paketi

- **Amaç:** Sıfır dış bağımlılıklı, %100 konak-bağımsız `agwf_core/` kütüphanesini tüm Windows atomiklik, SQLite WAL, OS advisory lock, kota, tek birleşik watcher, monotonik mod, 3-ajan tartışma, checkpoint, `INCOMPLETE_DELIVERY`, `decision_hold` ve `AgwfEngine`/`schemas` sözleşmeleriyle eksiksiz kurmak.
- **Dosya Sınırları:**
  - **Oluşturulacak:**
    - `agwf_core/__init__.py`
    - `agwf_core/io_atomic.py`, `paths.py`, `locks.py`, `store.py`, `manifest.py`, `process.py`
    - `agwf_core/quota.py`, `watcher.py`, `modes.py`, `tasks.py`, `debate.py`, `checkpoint.py`, `delivery.py`, `decision_hold.py`
    - `agwf_core/engine.py`, `schemas.py`
    - `tests/v2/__init__.py`
    - `tests/v2/test_core_isolation.py` (AST sıfır Codex/model bekçisi)
    - `tests/v2/test_core_io_locks_store.py` (Win32 `ReplaceFileW`, SQLite WAL eşzamanlılık + handle kapanışı, no-`unlink` OS advisory lock)
    - `tests/v2/test_core_quota_watcher.py` (`20%/10%/15%` + cost-margin, `(90-used)/rate`, birleşik daemon + kilit-izole `UsageFetcher` heartbeat)
    - `tests/v2/test_core_modes_tasks_checkpoint.py` (monotonik modlar, DAG, tek-yazar, `FaultControl` checkpoint provası, canlı WAL snapshot güvenliği)
    - `tests/v2/test_core_debate_delivery.py` (R1→MidGate→R2→R3, `slot_limit<4`, `INCOMPLETE_DELIVERY`, `(run_id, delivery_audit_fingerprint)` max-1 mandalı)
    - `tests/v2/test_core_decision_hold_engine.py` (`awaiting_user_decision`, `awaiting_quota_confirm`, 2-tur devre kesici, `quota_wait` vs `user_decision` izolasyonu, `AgwfEngine` + `schemas` uyumu)
  - **Değiştirilecek:** Yok.
  - **Dokunulmaz:** `skills/agent-workflow-v1-1/**`, `skills/agent-workflow-current/**`, `adapters/**`, `tooling/**`, `~/.codex/**`.
- **v1.1'den Taşınacak Modüller (Temiz Port — Kopyala/Yapıştır Değil) vs Sıfırdan Yazılacaklar:**
  - **v1.1'den temiz port (`#5` §1 kanıtlarıyla):**
    - `workflow.py` L60–278 (katı JSON/şema doğrulayıcı), L354–377 & L989–1005 (symlink/junction/hardlink/Windows-reserved/case-fold korumaları → `paths.py`), L379–515 (`shared_binary`, `CreateFileW 0x7`, `ReplaceFileW` + 0.5s retry, `FaultControl` → `io_atomic.py`), L571–596 (`usage_schedule` → parametrik `20/10/15` + `(90-used)/rate` olarak `quota.py`), L599–614 & L1465–1606 (DAG, döngü, `assignment_hash`, `pin_files`, `output_hashes`, `invalidate` → `tasks.py`), L1093–1111 & L1380–1396 (bağımsız verifier kabulü → `delivery.py`), L1607–1681 (geri yükleme provalı checkpoint + prune → SQLite-güvenli `checkpoint.py`), L1966–1979 (tek-yazar çakışma kontrolü → `tasks.py`), L1141–1256 (seçici bağlam → `tasks.py`).
    - `candidate.py` L67–173 (`Runtime.verify_files`, değişmez `run-binding.json`), L189–265 (`stage_install`, Win32 `icacls /reset` → `manifest.py`).
    - `monitor.py` L62–165 (Win32 atomik okuma/yazma + `winerror 2` yeniden denemesi → `io_atomic.py`), L167–206 (`OpenProcess`/`GetProcessTimes` `FILETIME` OS kimliği → `process.py`), L224–339 (`OwnedProcess` Win32 Job Object / pgid gözetmeni → `process.py`), L452–1072 (epoch/lease/heartbeat/save-latch/replay koruması → `UsageFetcher` thread'i ile birleştirilmiş `watcher.py`).
  - **Sıfırdan yazılacaklar:** `locks.py` (no-`unlink` `msvcrt.locking`/`fcntl.flock`), `store.py` (SQLite WAL `BEGIN IMMEDIATE` + `closing()`), `modes.py`, `debate.py`, `decision_hold.py`, `engine.py`, `schemas.py`.
- **Kaos & Regresyon Test Senaryoları:**
  1. AST taraması: `agwf_core/` altında 0 Codex/model/adaptör referansı.
  2. Win32 `ReplaceFileW` + eşzamanlı çok-iş-parçacıklı okuyucular (`FILE_SHARE_DELETE`, `winerror 2/5/32/33` fırtınasında 0 bozulma).
  3. SQLite WAL 8 paralel süreç yazma çekişmesi (`BEGIN IMMEDIATE`, `busy_timeout=5000`) + tüm işlemler kapandıktan hemen sonra proje/run dizininin `WinError 32` almadan silinebilmesi.
  4. OS advisory lock: ölen alt sürecin kilidinin çekirdek tarafından otomatik serbest bırakılması + canlı sahip varken asla kilit çalınmaması + `.lock` dosyasının `finally`'de silinmemesi.
  5. `FaultControl` ile checkpoint yazımı ve geri yükleme provası ortasında yapay çökme → önceki geçerli checkpoint sağlam kalır, bozuk checkpoint kabul edilmez; canlı WAL `.db` açıkken alınan checkpoint'in tutarlı kanonik JSON ve eksiksiz dosya hash'leri içerdiğinin kanıtı.
  6. 15s uyuyan sahte `UsageFetcher` çalışırken birleşik watcher'ın 1s heartbeat döngüsünün hiç durmadığının (`heartbeat_age < 2s`) ve dead-zone (`now >= deadline`) sonrası yenilemenin devam ettiğinin kanıtı.
  7. `%16` kalan kota + `%8` Debate maliyeti → pre-flight engeli; R1→R2 arası `%10`'a düşüş → R2 iptal + `INCOMPLETE_DELIVERY`; R2 ortasında 1 ajan eksik → `complete` exit `2`; `Build` doğrulaması sonrası 1 bayt dosya kayması → kabul geçersizleşir; `stop_hook_active=True` ve `(run_id, delivery_audit_fingerprint)` yeni `turn_id` altında max-1 blok testi.
  8. `user_decision` ve `awaiting_quota_confirm` beklemelerinin kota sıfırlaması (`quota_reset`) ile asla devam etmediği, yalnızca `quota_wait` beklemelerinin devam ettiği; 2 ardışık sıfır-ilerleme Goal turunda devre kesicinin tetiklendiği.
- **Kabul Kriterleri:** Tüm `tests/v2/test_core_*.py` yeşil + mevcut **477** v1.1 testi değişmeden yeşil (`0` hata, `0` atlama).
- **Doğrulama Komutları:**
```powershell
python -X utf8 -B -m unittest discover -s tests/v2 -p "test_core_*.py" -v
python -X utf8 -B -m unittest discover -s skills/agent-workflow-v1-1/tests
python -X utf8 -B -m unittest discover -s tooling/tests
```

---

### Faz 2: `adapters/codex/` ve İzole Loopback Entegrasyon Paketi *(Faz 0 Geçişi Zorunlu)*

- **Amaç:** Faz 0 ampirik sonuçlarına göre kilitlenen Codex 0.173+ adaptörünü (`policy`, `discovery`, `usage_provider`, `goal_bridge`, `workspace_diff`, `hooks`, `install_hooks`, `roles`) ve takılabilir `adapters/base.py` protokolünü inşa etmek; 31 turluk spin-loop dahil tüm uçtan uca senaryoları izole loopback Codex testleriyle doğrulamak.
- **Dosya Sınırları:**
  - **Oluşturulacak:**
    - `adapters/__init__.py`, `adapters/base.py`
    - `adapters/codex/__init__.py`, `policy.py`, `discovery.py`, `usage_provider.py`, `goal_bridge.py`, `workspace_diff.py`, `hooks.py`, `install_hooks.py`
    - `adapters/codex/roles/*.toml`, `roles/*/SKILL.md`, `roles/*/MEMORY.md`
    - `adapters/claude_code/__init__.py` (stub), `adapters/antigravity/__init__.py` (stub)
    - `tests/v2/test_codex_policy_discovery.py`
    - `tests/v2/test_codex_hooks_and_escalation.py`
    - `tests/v2/test_codex_usage_and_quota.py`
    - `tests/v2/test_codex_debate_and_delivery.py`
    - `tests/v2/test_codex_spin_loop_regression.py`
    - `tests/v2/test_codex_install_hooks_orca.py`
  - **Değiştirilecek:** Yalnızca Faz 0 bulguları gerektirdiyse `agwf_core/` içinde küçük arayüz genişletmeleri (ör. `PreModelRequest` olayı); v1.1'e dokunulmaz.
  - **Dokunulmaz:** `skills/agent-workflow-v1-1/**`, canlı `~/.codex/**`.
- **v1.1'den Taşınacak Modüller vs Sıfırdan Yazılacaklar:**
  - **v1.1'den temiz port (`#5` §1):**
    - `workflow.py` L21–22, L518–568, L1889–1910 (`ALLOWED_ROLE_MODELS`, `ALLOWED_ROLE_EFFORTS`, `model/list` → `adapters/codex/policy.py`), L335–351 & L1034–1040 (`collaboration.list_agents` ayrıştırıcı → `hooks.py`).
    - `monitor.py` L353–398 (`rateLimitsByLimitId.codex`, `ordinaryUsageAllowed`, `accountId` → `usage_provider.py`).
    - `usage_refresh.py` L1–122 (stdio `codex app-server` `account/rateLimits/read` → `OwnedProcess` 15s + dead-zone düzeltmesiyle `usage_provider.py`). *(Not: `agwf/v2-0` worktree'si `main` üzerinden açıldıysa `usage_refresh.py` ve `goal_card.py` için salt-okunur referans olarak `C:\Users\Doruk\.codex\worktrees\agwf-p1-5\agent-workflow\skills\agent-workflow-v1-1\scripts\` incelenebilir.)*
    - `goal_card.py` L18–29 (`goals_1.sqlite` `?mode=ro` + `PRAGMA query_only=ON`) & L98 (`turn_trigger == "goal"`) + `account_wake.py` L1158–1293 (`comparable_rollout_path`, `stop-main-turn` → `quota_wait|user_decision|spin_breaker` için genelleştirilmiş `goal_bridge.py`).
  - **Sıfırdan yazılacaklar:** `adapters/base.py`, Win32 ata-PID yürüyüşlü `discovery.py`, allowlist'li `workspace_diff.py`, tam 7+1 olaylı `hooks.py`, `.orca`-indeks-koruyuculu `install_hooks.py`.
- **Kaos & Regresyon Test Senaryoları (İzole Loopback / Sahte App Server + Gerçek Codex Loopback):**
  1. **Öldürülen `usage-refresh` / Bozuk Epoch Kapısı:** `UsageFetcher` hata verdiğinde veya `refreshEpoch != control.epoch` olduğunda `PreToolUse(collaborationspawn_agent)` kesin `deny` döner; hiçbir yetim `codex.exe` kalmaz.
  2. **Kota Kapıları:** `<%15` veya `%16` Debate (maliyet marjı ihlali) → spawn öncesi ret + aktif yerel Goal varsa `awaiting_quota_confirm` için otomatik `pause_native_goal(reason="user_decision")`; gerçek kullanıcı `"devam et"` yanıtı bayraksız onaylar; `<=%10` → `SAVE_AND_STOP` + `Stop` hook %10 altında asla bloklamaz.
  3. **Gizli Yazma & Alt Ajan İzolasyonu:** `Fast` modda `apply_patch`, gizlenmiş `Bash` (`python -c "open(...)"`), `write_stdin` veya MCP dosya yazımı → `Build` (`dirty_unverified_files`) otomatik eskalasyonu. Bilinmeyen `agent_id != null` için `<1ms` UTC rollout çözümlemesi ve çözülemeyende fail-closed yazma reddi; `verifier`/`researcher` yazması ret, `implementer` kapsam dışı yazması ret.
  4. **3-Ajan Debate + `INCOMPLETE_DELIVERY`:** 3 paralel (ve `slot_limit=3` için `2+1`) R1 → R2 `followup_task` (`collaborationsend_message` ret) → R3 Türkçe sentez; 1 ajan eksik veya `Stop` çıktısında `INCOMPLETE_DELIVERY:` eksikse max-1 blok (yeni `turn_id` gelse dahi 2. blok yok) ve `agwf complete` exit `2`.
  5. **31-Turluk `OLAY.md` Spin-Loop Regresyonu:** Aktif yerel Goal altında model `pause-decision` çağırmayı unutur ve 2 ardışık sıfır-ilerleme Goal turu (`turn_trigger=="goal"`) üretir → 2. tur `Stop` hook'u senkron olarak checkpoint + `hold_reason="user_decision"` + `thread/goal/set(paused, automatic)` + `thread/goal/get` teyidi yapar (0 ek tur; Faz 0 bekletmeme durumunda `PreModelRequest` backstop'ı <=1 ek turda durdurur). Ardından gelen kota sıfırlama olayı `user_decision` bekletmesini **kesinlikle yeniden başlatmaz**.
  6. **`.orca` İndeks Koruma Testi:** Gerçek `~/.codex/hooks.json` yapısını taklit eden fikstür üzerinde `install_hooks.py` çalıştırılır → `.orca` girdilerinin `SessionStart[0]`, `UserPromptSubmit[1]`, `PreToolUse[1]`, `PostToolUse[0]`, `SubagentStart[0]`, `SubagentStop[0]`, `Stop[0]`, `PermissionRequest[0]`, `Interrupt[0]` indeksleri %100 birebir korunur ve yedek geri yüklenebilir.
- **Kabul Kriterleri:** Tüm `tests/v2/test_codex_*.py` ve `test_core_*.py` yeşil + 477 v1.1 testi yeşil; `policy.py` dışı hiçbir yerde model/effort sabiti yok; `PreToolUse` gecikmesi sıcak çağrıda `<50 ms`.
- **Doğrulama Komutları:**
```powershell
python -X utf8 -B -m unittest discover -s tests/v2 -p "test_codex_*.py" -v
python -X utf8 -B -m unittest discover -s tests/v2 -p "test_core_*.py"
python -X utf8 -B -m unittest discover -s skills/agent-workflow-v1-1/tests
python -X utf8 -B -m unittest discover -s tooling/tests
```

---

### Faz 3: `skills/agent-workflow-v2-0/`, Çok-Sürümlü Yönlendirici, `agwf_mcp/` ve Paketleme

- **Amaç:** Kullanıcıya görünen ~1 sayfalık `v2.0` becerisini, geriye %100 uyumlu çok-sürümlü `agent-workflow-current` yönlendiricisini + sabit `v2_hook_shim.py` delegatörünü, opsiyonel `agwf_mcp/server.py` sunucusunu, deterministik `tooling/build-v2.py` paketleyicisini ve tam `agwf-v2 rollback` mekanizmasını teslim etmek.
- **Dosya Sınırları:**
  - **Oluşturulacak:**
    - `skills/agent-workflow-v2-0/SKILL.md` (Bölüm 1.6'daki ~36 satırlık nihai taslak)
    - `skills/agent-workflow-v2-0/candidate-profile.json` (`identity: "agent-workflow-v2-0"`, `version: "2.0"`, `namespace: ".agent-workflow-v2-0"`)
    - `skills/agent-workflow-v2-0/scripts/agwf_cli.py`
    - `skills/agent-workflow-current/scripts/v2_hook_shim.py` (sabit yol, `<5ms` manifest-pin doğrulayıcı + v1.1/v2.0 sohbet yönlendirici)
    - `skills/agent-workflow-current/scripts/agwf_v2.py` (çözülmüş CLI girişi + `agwf-v2 rollback [--restore-hooks]`)
    - `agwf_mcp/__init__.py`, `agwf_mcp/server.py` (≤150 satır stdlib stdio JSON-RPC 2.0)
    - `tooling/build-v2.py`
    - `tests/v2/test_coexistence_and_rollback.py`
    - `tests/v2/test_mcp_server.py`
    - `tests/v2/test_v2_packaging.py`
  - **Değiştirilecek (Minimum, Tam Geriye Uyumlu):**
    - `skills/agent-workflow-current/SKILL.md` (sürüm farkındalıklı kompakt yönlendirme — `config.toml:303` nedeniyle etkin giriş noktasıdır)
    - `skills/agent-workflow-current/scripts/route.py` (yalnızca gerekirse parametrik genişletme; mevcut TÜM v1.1 CLI bayrakları ve `test_candidate_coexistence.py:99` sözleşmesi %100 kırılmadan korunur; `read_object`/`write_atomic` Win32 `FILE_SHARE_DELETE`/`ReplaceFileW` güvenliğine yükseltilebilir)
  - **Dokunulmaz:** `skills/agent-workflow-v1-1/**` (ve tüm 352 testi), `tooling/tests/**` (tüm 125 testi), canlı `~/.codex/**`.
- **Kaos & Regresyon Test Senaryoları:**
  1. **477 v1.1 Testi Sıfır Regresyon:** `skills/agent-workflow-v1-1/tests` (352) + `tooling/tests` (125) birebir geçer (`WORKFLOW_PIN` dahil `test_watcher_engine.py:21` ve `test_candidate_coexistence.py:99`).
  2. **Yan Yana Çalışma (`v1.1` + `v2.0` + `.orca`):** Aynı izole `CODEX_HOME` içinde v1.1 bağlı sohbet `v1.1` `goal-block-guard`/`route.py`'ye, yeni sohbet opt-out `v2.0`'a yönlenir; `"AGWF kapat"` diyen yeni sohbet v2.0'ı yalnızca o sohbet için kapatır.
  3. **Deterministik Paketleme & `<5ms` Bütünlük:** `build-v2.py` iki ardışık derlemede özdeş `manifest_sha256` üretir; bozulan `manifest.json` `<5ms` shim kontrolünde yakalanır; değiştirilen iç `.py` dosyası `agwf start` tam ağaç doğrulamasında reddedilir.
  4. **Tam Rollback Tatbikatı:** `agwf-v2 rollback --restore-hooks` atomik olarak `active-line.json`'ı `agent-workflow-v1-1`'e çevirir, çalışan v2.0 daemon PID'ini sonlandırıp çıkışını doğrular, `.agent-workflow-v2-0/` verilerini silmeden korur ve `hooks.json` yedeğini geri yükler.
  5. **MCP Sunucusu Round-Trip:** `agwf_mcp/server.py` `initialize` / `tools/list` / `tools/call` (`agwf_start`, `agwf_status`, `agwf_checkpoint`, `agwf_complete`, `agwf_pause_decision`) çağrılarında `schemas.py` ile birebir uyumlu JSON-RPC 2.0 yanıtı döner; satır sayısı ≤150'dir.
- **Kabul Kriterleri:** Tüm `tests/v2/` + **477** v1.1 testi yeşil; `build-v2.py` deterministik; `agwf_mcp/server.py` ≤150 satır ve harici paket yok.
- **Doğrulama Komutları:**
```powershell
python -X utf8 -B tooling/build-v2.py --check-determinism
python -X utf8 -B -m unittest discover -s tests/v2 -v
python -X utf8 -B -m unittest discover -s skills/agent-workflow-v1-1/tests
python -X utf8 -B -m unittest discover -s tooling/tests
```

---

### Faz 4: İzole Desktop `CODEX_HOME` Kabul, Güven, Gecikme ve Rollback Tatbikatı *(Canlı Geçiş Öncesi Son Kapı)*

- **Amaç:** Canlı `~/.codex/` dizinine dokunmadan önce, geçici ve izole bir Desktop `CODEX_HOME` kopyasında gerçek Codex 0.173+ ile uçtan uca kabul, `.orca` güven doğrulaması, gecikme kıyaslaması ve rollback tatbikatı yapmak.
- **Dosya Sınırları:**
  - **Oluşturulacak:** `reports/agwf-v2-acceptance/acceptance-matrix.json`, `reports/agwf-v2-acceptance/latency-benchmark.json`, `reports/agwf-v2-acceptance/rollback-drill.md`, `reports/agwf-v2-acceptance/CUTOVER-CHECKLIST.md`.
  - **Değiştirilecek:** Yok (yalnızca kabulde bug çıkarsa ilgili faz dosyalarına hedefli düzeltme).
  - **Dokunulmaz:** Kullanıcı açık onayı olmadan canlı `~/.codex/**` değiştirilmez.
- **Kabul Matrisi ve Ölçümler:**
  1. **`.orca` Hook Güven Doğrulaması:** İzole `CODEX_HOME`'a `.orca` + v1.1 `hooks.json` ve `config.toml` kopyalanır, `install_hooks.py` çalıştırılır, `hooks/list` RPC ile tüm `.orca` girdilerinin `trustStatus == "trusted"` kaldığı ve v2.0 shim'inin tek seferlik onay sonrası sürüm güncellemesinde güvenini kaybetmediği kanıtlanır.
  2. **Hook Gecikme Kıyaslaması (`p50` / `p95`):** `UserPromptSubmit`, `PreToolUse` (izin ve ret), `PostToolUse` (allowlist atlama vs yazma eskalasyonu) için `commandWindows` doğrudan Python çağrılarında hedef **`p95 < 50 ms`** (PowerShell sarmalayıcısının 200–600 ms maliyetiyle karşılaştırmalı rapor).
  3. **Canlı Uçtan Uca Senaryolar (İzole `CODEX_HOME`):**
     - `Fast` salt-okunur soru: 0 CLI çağrısı, 0 daemon, 0 snapshot.
     - `Fast` içinde gizli dosya yazımı → otomatik `Build` yükseltme + checkpoint + `xhigh` `verifier`.
     - `Debate` 3 ajan (1×`xhigh` + 2×`medium`) R1→R2→R3 Türkçe sentez + kasıtlı 1 ajan düşürülerek `INCOMPLETE_DELIVERY:` doğrulaması.
     - `<%15` / maliyet-marjı uyarısı + aktif Goal pause + düz dil onay.
     - 2-tur spin-loop devre kesici + kota sıfırlamasında `user_decision` korunumu.
  4. **Rollback Tatbikatı:** Çalışan v2.0 daemon'u varken `agwf-v2 rollback --restore-hooks` çalıştırılır; v1.1 sohbetlerinin kesintisiz sürdüğü, v2.0 verilerinin korunduğu ve `hooks.json`'ın orijinal haline döndüğü kanıtlanır.
- **Kabul Kriterleri:** Tüm kabul matrisi maddeleri `PASS`, `p95 < 50 ms`, `.orca` 9/9 `trusted`, rollback tatbikatı temiz. Yalnızca bu rapor kullanıcı tarafından onaylandıktan sonra canlı `~/.codex/` geçişi yapılır.
- **Doğrulama Komutları:**
```powershell
python -X utf8 -B -m unittest discover -s tests/v2 -v
python -X utf8 -B -m unittest discover -s skills/agent-workflow-v1-1/tests
python -X utf8 -B -m unittest discover -s tooling/tests
```

---

## 4. Codex'e Doğrudan Verilecek Faz-0 & Faz-1 Başlangıç Promptu

Aşağıdaki **Birincil Prompt**, `%100` konak-bağımsız olduğu için hemen başlatılabilecek **Faz 1 (`agwf_core/`)** uygulaması için doğrudan Codex'e kopyala-yapıştır verilecek şekilde hazırlanmıştır. Hemen ardından gelen **Eşlik Eden Faz 0 Probu Promptu**, Faz 1 ile paralel olarak veya Faz 2 (`adapters/codex/`) başlamadan hemen önce çalıştırılmalıdır.

### 4.1 Birincil Prompt — Faz 1 (`agwf_core/`) Codex Başlangıç Promptu

````text
Bu görevde bu çalışma dizininde **AGWF v2.0 — Faz 1 (`agwf_core/` saf Python çekirdek + kaos test paketi)** uygulamasını sıfırdan, eksiksiz ve test güdümlü olarak geliştir.

### 1. KESİN SINIRLAR VE YASAKLAR
- **DOKUNULMAZ ALANLAR (1 bayt bile değiştirme):**
  - `skills/agent-workflow-v1-1/**`
  - `skills/agent-workflow-current/**`
  - `tooling/tests/**`
  - Canlı `C:\Users\Doruk\.codex\**` dizini (okuma dışında dokunma; `hooks.json` veya `config.toml` değiştirme)
- **Bu fazda YALNIZCA şu yolları oluşturabilirsin:**
  - `agwf_core/` altındaki modüller (`__init__.py` + aşağıda listelenen 16 modül)
  - `tests/v2/` altındaki çekirdek testleri (`__init__.py` + `test_core_*.py`)
- **Harici bağımlılık ve konak sızıntısı YASAK:** `agwf_core/` yalnızca Python 3.11+ standart kütüphanesi kullanır. `agwf_core/` içinde `adapters`, `codex`, `CODEX_HOME`, `goals_1.sqlite`, `app-server`, `mcp__codex`, model adları (`gpt-6.2-*`, `gpt-6.1-*`) veya effort sabitleri (`xhigh`) kesinlikle geçmeyecek — bunu `tests/v2/test_core_isolation.py` içinde AST taramasıyla zorunlu kıl.
- **Git commit veya push yapma** (yalnızca çalışma ağacında oluştur ve doğrula).

### 2. REFERANS ALINACAK MEVCUT v1.1 MANTIKLARI (Salt-Okunur İncele ve Temiz Port Et)
Aşağıdaki kanıtlanmış Windows/çekirdek mekanizmalarını `skills/agent-workflow-v1-1/` içinden yalnızca okuyarak incele ve `agwf_core/` içine temiz, konak-bağımsız şekilde taşı (v1.1 dosyalarını asla düzenleme):
- `skills/agent-workflow-v1-1/scripts/workflow.py`: katı JSON/şema doğrulayıcı (L60-278), symlink/junction/hardlink/Windows-reserved/case-fold korumaları (L354-377, L989-1005), Win32 `CreateFileW(0x7)` `FILE_SHARE_DELETE` + `ReplaceFileW` retry + `FaultControl` (L379-515), kota hız/ufuk matematiği (L571-596 — v2.0 `20/10/15` + `(90-used)/rate` olarak parametrikleştir), DAG/döngü/`assignment_hash`/`pin_files`/`output_hashes`/`invalidate` (L599-614, L1465-1606), bağımsız verifier kabulü (L1093-1111, L1380-1396), geri yükleme provalı checkpoint + budama (L1607-1681), tek-yazar çakışma kontrolü (L1966-1979), seçici bağlam (L1141-1256).
- `skills/agent-workflow-v1-1/scripts/candidate.py`: harici manifest SHA-256 doğrulama + değişmez `run-binding.json` (L67-173), aşamalı kurulum + Win32 `icacls /reset` (L189-265).
- `skills/agent-workflow-v1-1/private/limit-watcher/scripts/monitor.py`: Win32 `ReplaceFileW` + `winerror 2` yeniden denemesi (L62-165), PID-reuse korumalı `OpenProcess`/`GetProcessTimes` `FILETIME` OS kimliği (L167-206), `OwnedProcess` Win32 Job Object / pgid gözetmeni (`CREATE_NO_WINDOW|CREATE_SUSPENDED -> Assign -> Resume -> verify -> detach()`, L224-339), epoch/lease/heartbeat/save-latch/replay koruması (L452-1072).

### 3. OLUŞTURULACAK 16 `agwf_core/` MODÜLÜ VE KESİN SÖZLEŞMELERİ
1. `agwf_core/io_atomic.py`: Win32 `CreateFileW` (`FILE_SHARE_READ|WRITE|DELETE = 0x7`) + `msvcrt.open_osfhandle` paylaşımlı okuma, `ReplaceFileW` + `winerror 2/5/32/33` için 0.5s retry'lı atomik JSON yazımı, katı JSON ayrıştırıcı (duplicate key / NaN / Infinity ret) ve test amaçlı `FaultControl` hata enjeksiyonu.
2. `agwf_core/paths.py`: Proje-göreli yol normalizasyonu, `.casefold()` çakışma kontrolü, Windows rezerve adları (`con/prn/aux/nul/com1-9/lpt1-9`), symlink/junction (`FILE_ATTRIBUTE_REPARSE_POINT`)/hardlink (`st_nlink > 1`) reddi ve rezerve kök kümesi `{".agent-workflow", ".agent-workflow-v1-0", ".agent-workflow-v1-1", ".agent-workflow-v2-0"}`.
3. `agwf_core/locks.py`: OS-kernel advisory kilitler (`msvcrt.locking` Windows'ta, `fcntl.flock` POSIX'te). Her run/store için kalıcı sabit `.lock` dosyası kullan; `finally:` bloğunda **ASLA `unlink()` ÇAĞIRMA** — yalnızca kilidi çöz ve fd'yi kapat (sıfır TOCTOU, sıfır yetim kilit).
4. `agwf_core/store.py`: SQLite WAL (`PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000; PRAGMA foreign_keys=ON; schema_version=3`). Tüm yazmalar `BEGIN IMMEDIATE` ile; tüm bağlantılar işlem sonunda hemen `contextlib.closing()` ile kapatılır (Windows `-wal`/`-shm` handle sızıntısı ve `WinError 32` engellenir). Tablolar: `runs`, `tasks`, `subagent_events`, `debate_rounds`, `checkpoints`, `decision_holds`, `stop_blocks`, `audit_log`.
5. `agwf_core/manifest.py`: Harici `manifest_sha256` doğrulaması, hızlı `<5ms` `active-line -> current -> manifest_sha256` kontrolü, tam ağaç SHA-256 doğrulaması, değişmez `run-binding.json`, aşamalı kurulum + Win32 `icacls /reset`.
6. `agwf_core/process.py`: PID-reuse korumalı OS süreç kimliği (`FILETIME` / `/proc+boot_id`) ve `OwnedProcess` (Win32 Job Object `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` + `detach()`).
7. `agwf_core/quota.py`: Parametrik kota değerlendiricisi. v2.0 varsayılanları: `checkpoint_pct=20`, `stop_pct=10`, `preflight_warn_pct=15`, `early_reserve_sec=120`, `horizon = max(0.0, (90.0 - used) / rate)` `min(300m, 10080m)` pencerelerinde (veya sınırlı haftalık istisnada yalnızca `300m`). Dinamik pre-flight kapısı: `remaining_300m < 15%` VEYA `min(decision_windows) - estimated_run_cost <= 10%` (`Build=6%`, default `Debate=8%`, `high_stakes_debate=12%`, veya `observed_drain_rate * est_mins` hangisi büyükse). Uyarlamalı yenileme aralığı: `>35%→240s`, `>20%→120s`, `>15%→60s`, `>10%→30s`.
8. `agwf_core/watcher.py`: Tek birleşik epoch-bağlı daemon çekirdeği. 1s heartbeat (`HEARTBEAT_MAX_AGE = 5s`) + kota/lease/save-latch/replay değerlendirici döngüsü VE enjekte edilen `UsageFetcher` callback'ini çalıştıran ayrı iş parçacığı. **KRİTİK KURAL:** `UsageFetcher` çağrısı (15s'ye kadar sürebilir) hiçbir kilidi tutmadan yürütülür; yazma kilidi yalnızca `<1ms` durum güncellemesi ve atomik `health.json` yazımında alınır. Dead-zone hatası (`now >= deadline` iken durma) olmayacak: `now >= refresh_at` olduğu sürece (`SAVE_AND_STOP` mandallanmadıkça) yenileme devam eder. `health.json` alanları: `{healthy, refreshHealthy, refreshEpoch, lastRefreshAt, lastRefreshError, accountKey}`; `is_dispatch_allowed()` bunların hepsini + `lastRefreshAt` tazeliğini sert zorunlu kılar.
9. `agwf_core/modes.py`: Monotonik durum makinesi `Fast | Debate | Build`. Geçişler: `Fast -> Debate`, `Fast -> Build`, `Debate -> Build`; `Build` asla düşürülemez. Herhangi bir kirli dosya / yazma olayı anında `Build` (`dirty_unverified_files`) durumuna yükseltir.
10. `agwf_core/tasks.py`: DAG ve döngü kontrolü, tek-yazarlı dosya sahipliği (`claimed_writes` çakışma reddi), `file_inputs` ve `output_hashes` sabitleme, dosya kaymasında kalıcı geçersizleştirme (`invalidate`), plan sürümleme ve sınırlı bağlam derleme (`{git_diff, changed_paths, output_hashes, criteria, test_summary}`).
11. `agwf_core/debate.py`: 3-Ajan Tartışma makinesi: `DEBATE_INIT -> R1_POSITIONS -> MID_GATE -> R2_CRITIQUE -> R3_SYNTHESIS -> COMPLETE | INCOMPLETE_DELIVERY`. `slot_limit` tabanlı dalga planlayıcı (`min(3, slot_limit - 1)`: 3 paralel, `2+1`, veya `1+1+1`), R1 (<=400 kelime) / özet (<=600 kelime) / R2 (<=300 kelime) bütçe meta takibi, R1→R2 sert kota kapısı (`<=10%` veya `<=120s` → R2 iptal + `INCOMPLETE_DELIVERY`), tur zaman aşımı (180s R1 / 120s R2 → `agent_timeout` + `INCOMPLETE_DELIVERY`) ve R2 doğrulama stratejisi (2. `SubagentStop` veya fallback `turn_context>=2` / taze R2 ajanları).
12. `agwf_core/checkpoint.py`: `Build` için zorunlu geri yükleme provalı checkpoint, `Fast`/`Debate` için hafif metadata-only kayıt (dosya kopyalaması yok). **KRİTİK KURAL:** Canlı SQLite WAL `.db` dosyasına ASLA `shutil.copy2` yapılmaz; SQLite okuma transaction'ı içinden kanonik `state.json` ihraç edilir (+ opsiyonel `sqlite3.Connection.backup()`), değişen dosyalar ve silme kayıtları hash'lenir, ayrı geçici dizinde geri yükleme provası doğrulanır ve güncel + önceki checkpoint kalacak şekilde budanır.
13. `agwf_core/delivery.py`: Sert `INCOMPLETE_DELIVERY` değerlendiricisi. Planlı ajanlar, Debate 6 kilometre taşı (3×R1 + 3×R2), `Build` için üreticiden farklı `agent_id`'ye sahip bağımsız verifier onayı, güncel disk hash'lerinin doğrulanmış `output_hashes` ile birebir eşleşmesi ve kirli dosya yokluğunu kontrol eder. Deterministik `delivery_audit_fingerprint` üretir; `Stop` max-1 mandalı `(run_id, delivery_audit_fingerprint)` anahtarına (`consecutive_stop_blocks < 1`, yalnızca gerçek kullanıcı istemi veya gerçek ilerleme ile sıfırlanır) ve `stop_hook_active is True` öncelikli atlamasına dayanır. İlk cümlenin `INCOMPLETE_DELIVERY:` ile başlayıp eksikleri listelediğini doğrulayan yardımcı içerir.
14. `agwf_core/decision_hold.py`: `HoldReason` enum (`quota_wait | user_decision | explicit_stop | telemetry_expired`), `awaiting_user_decision` ve `awaiting_quota_confirm` (aktif yerel Goal varsa `hold_reason="user_decision"` zorunlu) durumları, `can_auto_resume(trigger)` (kota sıfırlaması YALNIZCA `quota_wait` için `True`; `user_decision` ve `explicit_stop` için KESİN `False`), düz dil onay/iptal sınıflandırıcı (`iptal/dur/kapat/stop/cancel/no/hayır`) ve ardışık 2 sıfır-ilerleme Goal turunda ateşlenen spin-loop devre kesici.
15. `agwf_core/engine.py`: Konak-bağımsız `AgwfEngine` cephesi (`start`, `status`, `checkpoint`, `complete`, `pause_decision`, `resume`, `confirm_quota`, `evaluate_pre_tool`, `evaluate_post_tool`, `record_subagent_start`, `record_subagent_stop`, `evaluate_stop`). Tüm politika, kullanım verisi, Goal köprüsü ve çalışma alanı farkı çağrıları enjekte edilen protokollerle soyutlanır.
16. `agwf_core/schemas.py`: `AgwfEngine`'in dışa dönük tüm fiilleri (`agwf_start`, `agwf_status`, `agwf_checkpoint`, `agwf_complete`, `agwf_pause_decision`, `agwf_resume`) için saf stdlib JSON Schema sözlükleri ve hafif girdi doğrulayıcısı.

### 4. ZORUNLU KAOS & REGRESYON TEST PAKETİ (`tests/v2/test_core_*.py`)
Aşağıdaki test dosyalarını gerçek senaryolarla (mock'la geçiştirmeden) yaz:
- `test_core_isolation.py`: `agwf_core/` AST taraması — sıfır dış bağımlılık, sıfır Codex/model/effort referansı.
- `test_core_io_locks_store.py`: Win32 `ReplaceFileW` eşzamanlı okuyucu/yazıcı stres testi; SQLite WAL 8 paralel süreç yazma çekişmesi + hemen ardından geçici run dizininin `WinError 32` almadan temizlenmesi; OS advisory lock (ölen alt sürecin kilidinin otomatik bırakılması, canlı sahibe saygı, `.lock` dosyasının silinmemesi).
- `test_core_quota_watcher.py`: `%20`/`%10`/`<%15` + maliyet-marjı (`%16` Debate uyarısı), `(90-used)/rate` <= 120s, dead-zone (`now >= deadline`) sonrası yenilemenin devamı, 3s uyuyan `UsageFetcher` sırasında 1s heartbeat'in kesintisiz taze kalması, sağlıksız/epoch-uyumsuz daemon'da dispatch reddi.
- `test_core_modes_tasks_checkpoint.py`: Monotonik yükseltme (`Build` düşürülemez), tek-yazar çakışma reddi, `FaultControl` ile checkpoint/prova ortasında çökme sonrası önceki checkpoint bütünlüğü, canlı WAL açıkken tutarlı JSON snapshot.
- `test_core_debate_delivery.py`: 3-ajan R1→MidGate→R2→R3, `slot_limit=3` `2+1` dalga, R1→R2 `%10` kesintisi, eksik ajan / hash kayması → `complete` ret, `stop_hook_active=True` ve `(run_id, delivery_audit_fingerprint)` yeni `turn_id` altında max-1 blok.
- `test_core_decision_hold_engine.py`: `awaiting_user_decision`, aktif Goal altında `awaiting_quota_confirm` → `hold_reason="user_decision"`, kota sıfırlamasının `user_decision`'ı asla açmaması, 2 sıfır-ilerleme Goal turunda devre kesici, `AgwfEngine` + `schemas` uçtan uca akışı.

### 5. DOĞRULAMA KOMUTLARI (Hepsi %100 Yeşil Olmalı)
```powershell
python -X utf8 -B -m unittest discover -s tests/v2 -p "test_core_*.py" -v
python -X utf8 -B -m unittest discover -s skills/agent-workflow-v1-1/tests
python -X utf8 -B -m unittest discover -s tooling/tests
```

### 6. KULLANICI KARARI GEREKİRSE DURAKLATMA KURALI (`awaiting_user_decision`)
Eğer belirtilen sözleşmelerle çelişen gerçek bir belirsizlik veya kullanıcı kararı gerektiren bloklayıcı bir durumla karşılaşırsan: kendi başına varsayım yapma, ASLA `update_goal(status="blocked")` çağırma; yalnızca mevcut bağımsız işi tamamlayıp net, kısa tek bir soruyla duraklat (aktif bir yerel Goal varsa duraklama durumunu kullanıcı kararını bekleyecek şekilde bırak) ve onay bekle. Aksi halde Faz 1'in tüm modül ve testlerini kesintisiz tamamlayıp doğrulama çıktılarıyla birlikte Türkçe özet sun.
````

---

### 4.2 Eşlik Eden Kompakt Prompt — Faz 0 Ampirik Codex 0.173+ Hook & Goal-Timer Probu *(Faz 1'e Paralel veya Faz 2 Öncesi)*

```text
Bu çalışma dizininde **AGWF v2.0 — Faz 0 Ampirik Codex 0.173+ Hook & Goal-Timer Probu** betiğini oluştur ve YALNIZCA geçici, izole bir `CODEX_HOME` üzerinde çalıştır.

### KESİN SINIRLAR
- Canlı `C:\Users\Doruk\.codex\**`, `skills/agent-workflow-v1-1/**` ve `tooling/tests/**` dizinlerine KESİNLİKLE DOKUNMA (yalnızca okuma).
- Yalnızca şu dosyaları oluştur:
  - `tooling/probes/phase0_codex_hook_probe.py`
  - `reports/agwf-v2-phase0-probe/probe-results.json`
  - `reports/agwf-v2-phase0-probe/SUMMARY.md`
- Git commit/push yapma.

### ÖLÇÜLECEK 7 AMPİRİK PROB (Mevcut `tooling/` loopback prob desenlerinden yararlan)
1. **P0-1 (`PreToolUse`):** Yazılabilir sandbox'ta `apply_patch`, `Bash`/`exec_command`, `write_stdin` için gelen tam `tool_name` ve `tool_input` yapısı; ayrıca alt ajan içinde (`agent_id != null`) `PreToolUse` tetiklenip tetiklenmediği.
2. **P0-2 (`PostToolUse`):** `additionalContext` enjeksiyonunun modele ulaşıp ulaşmadığı ve `tool_output` alanının stdin'de bulunup bulunmadığı.
3. **P0-3 (`SubagentStart` / `SubagentStop`):** Gelen ham JSON stdin'deki TÜM anahtarların dökümü (`agent_path`/`task_name` var mı, yoksa `rollout-*-<agent_id>.jsonl` 1. satır `session_meta` korelasyonu mu gerekiyor?).
4. **P0-4 (`followup_task`):** Tamamlanmış R1 alt ajanının `followup_task` ile yeniden kullanılıp kullanılamadığı ve 2. `SubagentStart`/`SubagentStop` olayının tetiklenip tetiklenmediği.
5. **P0-5 (`Stop`):** `{"decision": "block", "reason": "..."}` yanıtının Codex tarafından uygulanıp uygulanmadığı; `last_assistant_message` ve `stop_hook_active` alanlarının stdin'de gelip gelmediği.
6. **P0-6 (Goal Zamanlayıcısı Yarışı):** 3 saniye uyuyan senkron bir `Stop` hook'u (`timeout: 15`) çalışırken Codex'in bir sonraki Goal otomatik turunu bekletip bekletmediği (4.5s penceresi; bekletmiyorsa `PreModelRequest` backstop gerekli) + Goal otomatik turlarının `UserPromptSubmit` tetikleyip tetiklemediği.
7. **P0-7 (Başlatma Gecikmesi & Güven):** `commandWindows` doğrudan `python.exe -I -X utf8 -B` çağrısının `p50`/`p95` gecikmesi vs `powershell.exe -EncodedCommand`; ayrıca `hooks.json` betiklerinde `trusted_content_hash` denetimi yapılıp yapılmadığı.

### ÇIKTI VE DURAKLATMA KURALI
- `python -X utf8 -B tooling/probes/phase0_codex_hook_probe.py --output-dir reports/agwf-v2-phase0-probe` komutunu çalıştır, her 7 probun ham kanıtını `probe-results.json` içine ve Faz 2 için seçilen kesin yol/fallback karar matrisini Türkçe `SUMMARY.md` içine yaz.
- Canlı `~/.codex/` değişmediğini doğrula. Kullanıcı onayı veya canlı ortam izni gerektiren bir engel çıkarsa kendi başına geçme, `update_goal(status="blocked")` çağırma, net tek soruyla duraklat.
```
