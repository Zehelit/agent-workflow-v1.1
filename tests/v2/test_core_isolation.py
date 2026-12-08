import ast
from pathlib import Path
import re
import sys
import unittest


class CoreIsolationTests(unittest.TestCase):
    def test_all_modules_use_only_standard_library_and_neutral_contracts(self):
        root = Path(__file__).resolve().parents[2] / "agwf_core"
        expected = {
            "__init__", "io_atomic", "paths", "locks", "store", "manifest", "process",
            "quota", "watcher", "modes", "tasks", "debate", "checkpoint", "delivery",
            "decision_hold", "engine", "schemas",
        }
        self.assertEqual({path.stem for path in root.rglob("*.py")}, expected)
        banned = re.compile(r"adapters|codex|goals_1\.sqlite|app-server|gpt-[56]\.|xhigh", re.I)
        for path in sorted(root.rglob("*.py")):
            with self.subTest(module=path.name):
                tree = ast.parse(path.read_text(encoding="utf-8"))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        modules = [name.name for name in node.names]
                    elif isinstance(node, ast.ImportFrom) and not node.level:
                        modules = [node.module]
                    else:
                        modules = []
                    for module in modules:
                        self.assertIn(module.split(".")[0], sys.stdlib_module_names | {"agwf_core"})
                    if isinstance(node, ast.Constant) and isinstance(node.value, str):
                        self.assertIsNone(banned.search(node.value), node.value)
                    for value in (getattr(node, "id", None), getattr(node, "name", None),
                                  getattr(node, "attr", None), getattr(node, "arg", None)):
                        if isinstance(value, str):
                            self.assertIsNone(banned.search(value), value)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                        self.assertNotIn(node.func.id, {"__import__", "eval", "exec"})
