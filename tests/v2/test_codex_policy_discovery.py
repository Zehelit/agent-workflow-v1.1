import ast
import os
from pathlib import Path
import tempfile
import time
import unittest

from adapters.codex.discovery import ExecutablePin, codex_home, discover_executable
from adapters.codex.policy import CodexPolicy, ROLE_POLICY


class PolicyDiscoveryTests(unittest.TestCase):
    def test_fixed_policy_catalog_and_role_documents(self):
        policy = CodexPolicy()
        expected = {"coordinator", "architect", "implementer", "researcher", "verifier", "limit_watcher"}
        self.assertEqual(set(ROLE_POLICY), expected)
        for role, (models, effort) in ROLE_POLICY.items():
            for model in models:
                self.assertTrue(policy.validate(role, model, effort))
                self.assertFalse(policy.validate(role, model, None))
                self.assertFalse(policy.validate(role, None, effort))
                self.assertFalse(policy.validate(role, "unsupported", effort))
            self.assertIn("English", policy.instructions(role).developer_instructions)
        model, effort = next(iter(ROLE_POLICY["researcher"][0])), ROLE_POLICY["researcher"][1]
        reply = {"data": [{"model": model, "supportedReasoningEfforts": [{"reasoningEffort": effort}]}]}
        self.assertTrue(CodexPolicy(reply).validate("researcher", model, effort))
        self.assertFalse(CodexPolicy({"data": []}).validate("researcher", model, effort))

    def test_host_policy_literals_are_localized(self):
        base = Path(__file__).resolve().parents[2] / "adapters"
        models = {name for models, _effort in ROLE_POLICY.values() for name in models}
        efforts = {effort for _models, effort in ROLE_POLICY.values()}
        for path in base.rglob("*"):
            if path.name == "policy.py" or path.suffix not in {".py", ".toml", ".md"}:
                continue
            data = path.read_text(encoding="utf-8")
            if path.suffix == ".py":
                values = {node.value for node in ast.walk(ast.parse(data))
                          if isinstance(node, ast.Constant) and isinstance(node.value, str)}
                self.assertFalse(values & (models | efforts), path)
            else:
                self.assertTrue(all(model not in data for model in models), path)

    def test_explicit_fallback_and_epoch_pin_reject_drift_and_links(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            executable = root / ("codex.exe" if os.name == "nt" else "codex")
            executable.write_bytes(b"version A")
            env = {"CODEX_EXECUTABLE": str(executable), "CODEX_HOME": str(root)}
            self.assertEqual(codex_home(env), root)
            self.assertEqual(discover_executable(env, pid=0), executable)
            pin = ExecutablePin.create(executable, "epoch")
            self.assertEqual(pin.verify("epoch"), executable)
            with self.assertRaises(ValueError):
                pin.verify("other")
            executable.write_bytes(b"version B")
            with self.assertRaises(ValueError):
                pin.verify("epoch")
            os.link(executable, root / "alias")
            with self.assertRaises(ValueError):
                discover_executable(env, pid=0)

    def test_warm_discovery_uses_native_process_snapshot(self):
        if os.name != "nt" or not os.environ.get("CODEX_APP_RUNTIME_CLI_PATH"):
            self.skipTest("requires the Windows Desktop runtime")
        path = Path(os.environ["CODEX_APP_RUNTIME_CLI_PATH"])
        env = {"CODEX_EXECUTABLE": str(path)}
        discover_executable(env, pid=os.getpid())
        measurements = []
        for _ in range(16):
            started = time.perf_counter()
            self.assertEqual(discover_executable(env, pid=os.getpid()).name, path.name)
            measurements.append((time.perf_counter() - started) * 1000)
        print(f"CODEX_DISCOVERY_WARM_MS p50={sorted(measurements)[7]:.3f}")
