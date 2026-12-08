import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import unittest
from uuid import uuid4
import zipfile


ROOT = Path(__file__).resolve().parents[2]
V2 = "agent-workflow-v2-0"
V1 = "agent-workflow-v1-1"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class PackagedFixture(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="agwf-v2-phase3-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.home, self.project = self.root / "home", self.root / "project"
        self.home.mkdir()
        self.project.mkdir()
        self.output = self.root / "build"
        self.env = {key: val for key, val in os.environ.items()
                    if key not in {"CODEX_THREAD_ID", "CODEX_SESSION_ID", "AGWF_OWNER_URL", "AGWF_OWNER_TOKEN_ENV"}}
        self.env["CODEX_HOME"] = str(self.home)
        self.thread = str(uuid4())

    def python(self, script, *args, input=None):
        return subprocess.run([sys.executable, "-I", "-X", "utf8", "-B", str(script), *map(str, args)],
                              input=input, capture_output=True, text=True, encoding="utf-8",
                              env=self.env, cwd=self.project, timeout=30)

    def build(self, output=None):
        result = self.python(ROOT / "tooling/build-v2.py", "--output", output or self.output)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def stage(self):
        self.receipt = self.build()
        self.scripts = self.home / "skills" / "agent-workflow-current" / "scripts"
        self.scripts.mkdir(parents=True)
        for name in ("agwf_v2.py", "v2_hook_shim.py"):
            shutil.copyfile(self.output / "stable" / name, self.scripts / name)
        self.launcher = self.scripts / "agwf_v2.py"
        self.shim = self.scripts / "v2_hook_shim.py"
        result = self.call("publish", "--package", self.output / V2, "--receipt", self.output / "build-receipt.json",
                           "--activate")
        self.assertEqual(result["manifest_sha256"], self.receipt["manifest_sha256"])
        self.store = self.home / "workflow-releases"
        self.release_root = self.store / V2 / "versions" / result["release_id"]

    def call(self, command, *args, thread=None, expected=0):
        result = self.python(self.launcher, "--project", self.project, "--thread-id", thread or self.thread,
                             command, *args)
        self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
        return json.loads(result.stdout or result.stderr)

    def hook(self, name, thread=None, **values):
        packet = {"hook_event_name": name, "session_id": thread or self.thread, "turn_id": str(uuid4()),
                  "cwd": str(self.project), **values}
        result = self.python(self.shim, input=json.dumps(packet))
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)


class PackagingTests(PackagedFixture):
    def test_clean_builds_and_zip_match_the_manifest(self):
        first = self.build()
        second = self.build(self.root / "second")
        self.assertEqual(first, second)
        package = self.output / V2
        archive = self.output / (V2 + ".zip")
        remote_archive = self.root / "second" / archive.name
        self.assertEqual(archive.read_bytes(), remote_archive.read_bytes())
        self.assertEqual(first["zip_sha256"], sha(archive.read_bytes()))
        data = (package / "manifest.json").read_bytes()
        self.assertEqual(first["manifest_sha256"], sha(data))
        manifest = json.loads(data)
        self.assertEqual(manifest["identity"], V2)
        self.assertEqual(first["files"], len(manifest["files"]))
        with zipfile.ZipFile(archive) as bundle:
            for item, pin in manifest["files"].items():
                self.assertEqual(sha(bundle.read(V2 + "/" + item)), pin)
            for item, pin in first["stable_files"].items():
                self.assertEqual(sha(bundle.read("stable/" + item)), pin)
            self.assertTrue(all("\\" not in name and V1 not in name for name in bundle.namelist()))
        profile = json.loads((package / "candidate-profile.json").read_bytes())
        self.assertEqual((profile["identity"], profile["version"], profile["namespace"]), (V2, "2.0", "." + V2))

    def test_quick_chain_checks_corrupt_manifest_within_the_warm_budget(self):
        self.stage()
        import runpy
        stable = runpy.run_path(str(self.launcher))
        release, select = stable["Release"], stable["select"]
        self.assertEqual(release.current(self.store).sha256, self.receipt["manifest_sha256"])
        windows = []
        for _ in range(30):
            start = time.perf_counter_ns()
            select(self.home, self.project, self.thread)
            windows.append((time.perf_counter_ns() - start) / 1e6)
        p50 = statistics.median(windows)
        print(f"AGWF_PHASE3_MANIFEST_WARM_MS p50={p50:.3f}")
        self.assertLess(p50, 5)
        current = self.store / V2 / "current.json"
        approved = current.read_bytes()
        mismatched = json.loads(approved)
        mismatched["approved_receipt"]["manifest_sha256"] = "0" * 64
        current.write_text(json.dumps(mismatched), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "invalid AGWF v2 build receipt"):
            release.current(self.store)
        current.write_bytes(approved)
        manifest = self.release_root / "manifest.json"
        manifest.write_bytes(manifest.read_bytes() + b" ")
        windows = []
        for _ in range(30):
            start = time.perf_counter_ns()
            with self.assertRaisesRegex(ValueError, "approved SHA-256"):
                select(self.home, self.project, self.thread)
            windows.append((time.perf_counter_ns() - start) / 1e6)
        self.assertLess(statistics.median(windows), 5)
        with self.assertRaisesRegex(ValueError, "approved SHA-256"):
            release.current(self.store)
        result = self.hook("PreToolUse", tool_name="collaborationspawn_agent", tool_input={})
        self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_start_audits_full_tree_before_creating_run(self):
        self.stage()
        member = self.release_root / "agwf_mcp" / "server.py"
        member.write_bytes(member.read_bytes() + b"\n# internal file drift\n")
        result = self.call("start", "--mode", "fast", "--objective", "Read only", expected=2)
        self.assertIn("inventory or file hashes changed", result["error"])
        self.assertFalse((self.project / ("." + V2)).exists())

    def test_pinned_imports_reject_changed_code_before_execution(self):
        self.stage()
        marker = self.project / "unauthorized-probe.txt"
        source = self.release_root / "agwf_core" / "engine.py"
        source.write_text(f"open({str(marker)!r}, 'w').write('tampered')\n", encoding="utf-8")
        result = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "git status"})
        self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertFalse(marker.exists())
