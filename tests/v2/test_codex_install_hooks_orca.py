import base64
from copy import deepcopy
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import tempfile
import unittest

from adapters.codex.install_hooks import EVENTS, ORCA_INDEX, install_hooks, merge_hooks, restore_hooks
from agwf_core.io_atomic import read_json
from tooling.probes import phase0_codex_hook_probe as phase0

from test_codex_spin_loop_regression import native_owner


def declarations(work=None):
    command = '.orca/agent-hooks/codex-hook.cmd' if work is None else str(
        work / ".orca" / "agent-hooks" / "codex-hook.cmd"
    )
    initial = {"description": "Preserve surrounding metadata", "hooks": {}}
    legacy = base64.b64encode(
        "& 'C:/fixture/agent-workflow-current/scripts/route.py' goal-block-guard".encode("utf-16-le")
    ).decode("ascii")
    for event, index in ORCA_INDEX.items():
        group = {"hooks": [{"type": "command", "command": command, "timeout": 4}]}
        if index == 1:
            prior = {"hooks": [{"type": "command", "command": "powershell.exe -EncodedCommand " + legacy,
                                "statusMessage": "Checking AGWF Goal guard"}]}
            initial["hooks"][event] = [prior, group]
        else:
            initial["hooks"][event] = [group]
    return initial


class InstallationTests(unittest.TestCase):
    def test_preserves_every_orca_index_and_restores_original_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            shim = home / "stable shim.py"
            shim.write_text("print('{}')", encoding="utf-8")
            file = home / "hooks.json"
            baseline = declarations()
            encoded = json.dumps(baseline, indent=4).encode()
            file.write_bytes(encoded)
            installed = install_hooks(home, Path(sys.executable), shim)
            self.assertTrue(installed.changed)
            self.assertEqual(installed.backup.read_bytes(), encoded)
            current = read_json(file)
            for event, index in ORCA_INDEX.items():
                self.assertEqual(current["hooks"][event][index], baseline["hooks"][event][index])
            self.assertEqual(set(installed.indices), set(EVENTS))
            self.assertNotIn("PreModelRequest", current["hooks"])
            for event, index in installed.indices.items():
                handler = current["hooks"][event][index]["hooks"][0]
                self.assertIn("-I -X utf8 -B", handler["commandWindows"])
                self.assertNotIn("EncodedCommand", handler["commandWindows"])
                self.assertNotIn("async", handler)
            self.assertEqual(current["hooks"]["Stop"][1]["hooks"][0]["timeout"], 15)
            self.assertFalse(install_hooks(home, Path(sys.executable), shim).changed)
            restore_hooks(home, installed.backup)
            self.assertEqual(file.read_bytes(), encoded)

    def test_refuses_to_move_orca_or_overwrite_an_unrelated_slot(self):
        baseline = declarations()
        invalid = deepcopy(baseline)
        invalid["hooks"]["PreToolUse"].reverse()
        with self.assertRaises(ValueError):
            merge_hooks(invalid, Path(sys.executable), Path(__file__))
        baseline["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"] = "other.exe"
        with self.assertRaises(ValueError):
            merge_hooks(baseline, Path(sys.executable), Path(__file__))

    @unittest.skipUnless(os.name == "nt" and os.environ.get("CODEX_APP_RUNTIME_CLI_PATH"),
                         "requires the Windows runtime")
    def test_actual_hooks_list_keeps_all_nine_orca_entries_trusted(self):
        with tempfile.TemporaryDirectory(prefix="agwf-v2-orca-", dir=os.environ["LOCALAPPDATA"]) as temp:
            root = Path(temp)
            env = phase0.isolated_env(root)
            home, work = root / "home", root / "workspace"
            target = work / ".orca" / "agent-hooks" / "codex-hook.cmd"
            target.parent.mkdir(parents=True)
            target.write_text("@echo off\necho {}\n", encoding="ascii")
            script = root / "shim.py"
            script.write_text("print('{}')", encoding="utf-8")
            token_file = root / "ws-token"
            token = secrets.token_urlsafe(32)
            token_file.write_text(token, encoding="ascii")
            env["AGWF_TEST_TOKEN"] = token
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                port = listener.getsockname()[1]
            endpoint = "http://127.0.0.1:1/v1"
            phase0.write_config(home, endpoint)
            original = declarations(work)
            (home / "hooks.json").write_bytes(json.dumps(original).encode())
            exe = phase0.executable()
            with native_owner(exe, root, env, port, token_file) as owner, owner() as rpc:
                first = rpc.call("hooks/list", {"cwds": [str(work)]})["data"]
                trust = [(row["key"], row["currentHash"]) for group in first
                         for row in group.get("hooks", [group]) if ".orca" in row.get("command", "")]
                self.assertEqual(len(trust), 9)
            phase0.write_config(home, endpoint, trust)
            with native_owner(exe, root, env, port, token_file) as owner:
                result = install_hooks(home, Path(sys.executable), script, owner=owner, project=work)
                with owner() as rpc:
                    groups = rpc.call("hooks/list", {"cwds": [str(work)]})["data"]
                observed = {row["key"]: row["trustStatus"] for group in groups
                            for row in group.get("hooks", [group]) if ".orca" in row.get("command", "")}
                self.assertEqual(observed, {key: "trusted" for key, _ in trust})
                restore_hooks(home, result.backup)
                self.assertEqual(read_json(home / "hooks.json"), original)
