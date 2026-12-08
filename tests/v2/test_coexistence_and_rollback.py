import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib
import unittest
from uuid import uuid4

from adapters.codex.install_hooks import ORCA_INDEX, install_hooks
from agwf_core.process import ProcessIdentity
from tooling.probes import phase0_codex_hook_probe as phase0
from test_codex_install_hooks_orca import declarations
from test_v2_packaging import PackagedFixture, ROOT, V1, V2, sha


class CoexistenceTests(PackagedFixture):
    def _legacy_guard(self):
        guard = self.scripts / "goal-block-guard" / "hook.py"
        guard.parent.mkdir()
        guard.write_text(
            "import json,sys\n"
            "packet=json.load(sys.stdin)\n"
            "print(json.dumps({'legacy_store':sys.argv[1], 'legacy_session':packet['session_id']}))\n",
            encoding="utf-8",
        )

    def _bind_legacy(self, thread):
        run = self.project / ("." + V1) / "runs" / "legacy-run"
        run.mkdir(parents=True)
        (run / "state.json").write_text(json.dumps({"status": "halted", "thread_id": thread}), encoding="utf-8")
        (run / "run-binding.json").write_text(json.dumps({
            "identity": V1, "version": "1.1", "run_id": "legacy-run", "project": str(self.project),
        }), encoding="utf-8")

    def _orca(self):
        initial = declarations()
        path = self.home / "hooks.json"
        path.write_text(json.dumps(initial, indent=2), encoding="utf-8")
        original = path.read_bytes()
        install_hooks(self.home, Path(sys.executable), self.shim)
        current = json.loads(path.read_bytes())["hooks"]
        for event, index in ORCA_INDEX.items():
            self.assertEqual(current[event][index], initial["hooks"][event][index])
        self.assertNotIn("PreModelRequest", current)
        return original

    def test_legacy_binding_and_selection_precede_new_chat_opt_out(self):
        self.stage()
        self._legacy_guard()
        self._orca()
        old_chat, selected_chat = str(uuid4()), str(uuid4())
        self._bind_legacy(old_chat)
        selections = self.store / V1 / "chat-selections"
        selections.mkdir(parents=True)
        choice = selections / (sha(selected_chat.encode()) + ".json")
        choice.write_text(json.dumps({"thread_id": selected_chat, "enabled": True}), encoding="utf-8")
        observed = self.hook("UserPromptSubmit", old_chat, prompt="Explain")
        self.assertEqual(observed["legacy_session"], old_chat)
        self.assertEqual(Path(observed["legacy_store"]), self.store / V1)
        self.assertEqual(self.call("line", thread=old_chat)["selection"], "bound")
        self.assertEqual(self.call("line", thread=selected_chat)["selection"], "chat-selection")
        self.assertEqual(self.hook("SessionStart", selected_chat)["legacy_session"], selected_chat)
        intro = self.hook("SessionStart")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("AGWF_CMD", intro)
        self.assertIn(str(self.launcher), intro)
        self.assertEqual(self.call("line")["line"], V2)
        stopped = self.hook("UserPromptSubmit", prompt="AGWF kapat")
        self.assertIn("kapalı", stopped["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.hook("SessionStart"), {})
        self.assertIn("AGWF_CMD", self.hook("SessionStart", thread=str(uuid4()))[
            "hookSpecificOutput"]["additionalContext"])
        self.assertIn("disabled", self.call("start", "--mode", "fast", "--objective", "Read", expected=2)["error"])

    def test_cli_configures_the_automatic_same_chat_run(self):
        self.stage()
        self.hook("UserPromptSubmit", prompt="Explain a term")
        auto = self.call("status")
        self.assertTrue(auto["provisional"])
        self.assertEqual(auto["run_id"], self.thread)
        configured = self.call("start", "--mode", "fast", "--objective", "Specific terminology")
        self.assertEqual(configured["run_id"], auto["run_id"])
        self.assertFalse(configured["provisional"])
        self.assertEqual(configured["objective"], "Specific terminology")
        checkpoint = self.call("checkpoint", "--label", "checked")
        self.assertTrue(checkpoint["metadata_only"])
        self.assertEqual(self.call("complete", "--summary", "Finished.")["exit_code"], 0)

    def test_legacy_router_remains_byte_identical(self):
        result = subprocess.run(
            ["git", "show", "HEAD:skills/agent-workflow-current/scripts/route.py"],
            check=True, cwd=ROOT, capture_output=True,
        )
        self.assertEqual((ROOT / "skills/agent-workflow-current/scripts/route.py").read_bytes(), result.stdout)

    def test_new_publication_does_not_repoint_a_bound_v2_chat(self):
        self.stage()
        self.call("start", "--mode", "fast", "--objective", "Pinned first release")
        source, updated = self.root / "second-source", self.root / "second-build"
        for tree in ("adapters", "agwf_core", "agwf_mcp", "skills/agent-workflow-v2-0",
                     "skills/agent-workflow-current"):
            shutil.copytree(ROOT / tree, source / tree, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        skill = source / "skills" / V2 / "SKILL.md"
        with skill.open("a", encoding="utf-8") as stream:
            stream.write("\nSecond release fixture.\n")
        result = self.python(ROOT / "tooling/build-v2.py", "--source", source, "--output", updated)
        self.assertEqual(result.returncode, 0, result.stderr)
        second = self.call("publish", "--package", updated / V2, "--receipt", updated / "build-receipt.json",
                           "--activate")
        self.assertNotEqual(second["manifest_sha256"], self.receipt["manifest_sha256"])
        self.assertEqual(self.call("line")["manifest_sha256"], self.receipt["manifest_sha256"])
        self.assertEqual(self.call("line", thread=str(uuid4()))["manifest_sha256"], second["manifest_sha256"])
        self.assertEqual(self.call("status")["objective"], "Pinned first release")

    def test_rollback_stops_the_real_v2_watcher_and_restores_hooks_even_with_a_broken_manifest(self):
        self.stage()
        self._legacy_guard()
        old_chat = str(uuid4())
        self._bind_legacy(old_chat)
        original = self._orca()
        # A local fake executable makes sampling fail without reaching an account service.
        binary = self.root / ("codex.exe" if os.name == "nt" else "codex")
        binary.write_bytes(b"isolated fixture")
        self.env["CODEX_EXECUTABLE"] = str(binary)
        self.env["CODEX_APP_RUNTIME_CLI_PATH"] = str(binary)
        response = self.hook("UserPromptSubmit", prompt="Compare the two designs")
        self.assertIn("Debate", response["hookSpecificOutput"]["additionalContext"])
        project_state = self.project / ("." + V2)
        watcher = project_state / "runs" / self.thread / "watcher"
        health = json.loads((watcher / "health.json").read_bytes())
        owner = ProcessIdentity(**health["owner"])
        self.assertTrue(owner.is_live())
        self.addCleanup(lambda: self.call("rollback"))
        binding = watcher.parent / "run-binding.json"
        evidence = binding.read_bytes()
        state_data = project_state / "state.sqlite"
        self.assertTrue(state_data.is_file())
        (self.release_root / "manifest.json").write_bytes(b"corrupt release")
        rolled = self.call("rollback", "--restore-hooks")
        self.assertIn(owner.pid, rolled["stopped_watcher_pids"])
        self.assertFalse(owner.is_live())
        self.assertEqual((self.home / "hooks.json").read_bytes(), original)
        self.assertEqual(binding.read_bytes(), evidence)
        self.assertTrue(state_data.is_file())
        self.assertEqual(self.call("line", thread=str(uuid4()))["line"], V1)
        self.assertEqual(self.hook("SessionStart", old_chat)["legacy_session"], old_chat)

    def test_rollback_restores_displaced_approval_and_preserves_unrelated_config(self):
        self.stage()
        original = self._orca()
        backup, = self.home.glob("hooks.json.agwf-v2-*.bak")
        restored = "sha256:" + "1" * 64
        approved_v2 = "sha256:" + "2" * 64
        orca = "sha256:" + "3" * 64
        key = f"{self.home / 'hooks.json'}:pre_tool_use:0:0"
        sibling = f"{self.home / 'hooks.json'}:pre_tool_use:1:0"
        backup.with_suffix(".trust.json").write_text(json.dumps({"hooks_sha256": sha(original),
            "trust": {key: {"before": restored, "after": approved_v2}},
        }), encoding="utf-8")
        config = self.home / "config.toml"
        config.write_text(f"[hooks.state.'{key}']\ntrusted_hash = {json.dumps(approved_v2)}\nenabled = true\n"
                          f"[hooks.state.{json.dumps(sibling)}]\ntrusted_hash = {json.dumps(orca)}\n",
                          encoding="utf-8")
        result = self.call("rollback", "--restore-hooks")
        self.assertEqual(result["restored_trust_keys"], [key])
        self.assertEqual(tomllib.loads(config.read_text(encoding="utf-8"))["hooks"]["state"], {
            key: {"trusted_hash": restored, "enabled": True}, sibling: {"trusted_hash": orca},
        })
        self.assertEqual((self.home / "hooks.json").read_bytes(), original)

    @unittest.skipUnless(os.name == "nt" and os.environ.get("CODEX_APP_RUNTIME_CLI_PATH"),
                         "requires the Windows Codex App Server")
    def test_native_loopback_executes_the_published_stable_shim(self):
        self.stage()
        self._orca()
        env = phase0.isolated_env(self.root)

        class Model(phase0.Fixture):
            def choose(self, body, headers, record):
                source = json.dumps(body.get("input", []))
                record["role"] = "generic"
                record["launcher_visible"] = "AGWF_CMD" in source
                return phase0.message_item("Ready")

        fixture = Model(self.project)
        exe = phase0.executable()
        with phase0.loopback(fixture) as endpoint:
            phase0.write_config(self.home, endpoint)
            with phase0.AppServer(exe, self.project, env, {"stderr": []}) as app:
                groups = app.call("hooks/list", {"cwds": [str(self.project)]})["data"]
                trust = [(row["key"], row["currentHash"]) for group in groups
                         for row in group.get("hooks", [group]) if row["statusMessage"] == "AGWF v2"]
            self.assertEqual(len(trust), 7)
            phase0.write_config(self.home, endpoint, trust)
            with phase0.AppServer(exe, self.project, env, {"stderr": []}) as app:
                thread = app.thread(self.project)
                app.completed(thread, app.prompt(thread, "Explain a term"))
                self.assertEqual(self.call("status", thread=thread)["mode"], "Fast")
                self.assertTrue(any(record["launcher_visible"] for record in fixture.requests))
                app.completed(thread, app.prompt(thread, "AGWF kapat"))
                self.assertIn("disabled", self.call("status", thread=thread, expected=2)["error"])
