from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

from agwf_core.io_atomic import atomic_write_json, read_json, strict_loads
from agwf_core.locks import FileLock, LockTimeout
from agwf_core.manifest import Manifest, pin_binding, read_active_release, stage_install
from agwf_core.paths import UnsafePath, normalize_path, safe_path, sha256_file
from agwf_core.process import OwnedProcess, process_identity
from agwf_core.store import Store


def worker(code, *args):
    return subprocess.Popen([sys.executable, "-X", "utf8", "-B", "-c", code, *map(str, args)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)


class FoundationTests(unittest.TestCase):
    def test_atomic_windows_replace_under_shared_readers(self):
        with tempfile.TemporaryDirectory() as temp:
            dst = Path(temp) / "shared.json"
            atomic_write_json(dst, {"serial": 0, "text": "0" * 4096})

            def reader():
                for _ in range(200):
                    record = read_json(dst)
                    self.assertEqual(record["text"], str(record["serial"]) * 4096)

            def writer():
                for serial in range(1, 100):
                    atomic_write_json(dst, {"serial": serial, "text": str(serial) * 4096})

            with ThreadPoolExecutor(max_workers=6) as pool:
                jobs = [pool.submit(reader) for _ in range(5)] + [pool.submit(writer)]
                for job in jobs:
                    job.result(timeout=35)
            self.assertEqual(read_json(dst)["serial"], 99)
            self.assertEqual(list(dst.parent.iterdir()), [dst])

    def test_strict_json_and_windows_portable_paths(self):
        for bad in ('{"a":1,"a":2}', '{"a":NaN}', 'Infinity', '-Infinity', '1e999'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                strict_loads(bad)
        for bad in ("C:/a", "//a/b", "../a", "thing/NUL.txt", "COM¹", "com1 .txt",
                    "dir/f:stream", "file.", "file ", ".AGENT-WORKFLOW-V2-0/db"):
            with self.subTest(bad=bad), self.assertRaises(UnsafePath):
                normalize_path(bad)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "Actual").write_text("fixture")
            with self.assertRaises(UnsafePath):
                safe_path(root, "actual")
            os.link(root / "Actual", root / "alias")
            with self.assertRaises(UnsafePath):
                safe_path(root, "Actual")

    def test_lock_does_not_steal_from_live_worker_and_releases_after_death(self):
        with tempfile.TemporaryDirectory() as temp:
            lock = Path(temp) / "run.lock"
            ready = Path(temp) / "ready"
            proc = worker(
                "import sys,time; from pathlib import Path; from agwf_core.locks import FileLock\n"
                "with FileLock(Path(sys.argv[1])):\n"
                " Path(sys.argv[2]).touch(); time.sleep(60)\n", lock, ready,
            )
            try:
                deadline = time.monotonic() + 15
                while not ready.exists() and proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.03)
                self.assertTrue(ready.exists())
                with self.assertRaises(LockTimeout):
                    with FileLock(lock, timeout=0.1):
                        self.fail("live ownership was bypassed")
                inode = lock.stat().st_ino
            finally:
                if proc.poll() is None:
                    proc.kill()
                _, error = proc.communicate(timeout=10)
            self.assertFalse(error, error.decode(errors="replace"))
            with FileLock(lock, timeout=2):
                self.assertEqual(lock.stat().st_ino, inode)
            self.assertTrue(lock.is_file())

    def test_eight_processes_write_wal_and_handles_close(self):
        with tempfile.TemporaryDirectory() as temp:
            run_dir = Path(temp) / "run"
            db = run_dir / "state.sqlite"
            store = Store(db)
            store.create_run("run", {"counter": 0})
            code = (
                "import sys; from agwf_core.store import Store\n"
                "store=Store(sys.argv[1])\n"
                "for _ in range(25):\n"
                " with store.transaction(write=True) as tx:\n"
                "  row=store.run('run', tx); row['counter'] += 1; store.save_run('run', row, tx)\n"
            )
            processes = [worker(code, db) for _ in range(8)]
            try:
                for proc in processes:
                    _, err = proc.communicate(timeout=35)
                    self.assertEqual(proc.returncode, 0, err.decode(errors="replace"))
                self.assertEqual(store.run("run")["counter"], 200)
                with store.transaction() as tx:
                    self.assertEqual(tx.execute("PRAGMA journal_mode").fetchone()[0], "wal")
                    self.assertEqual(tx.execute("PRAGMA user_version").fetchone()[0], 3)
                    self.assertEqual(tx.execute("PRAGMA busy_timeout").fetchone()[0], 5000)
                    self.assertEqual(tx.execute("PRAGMA foreign_keys").fetchone()[0], 1)
                with self.assertRaises(sqlite3.ProgrammingError):
                    tx.execute("SELECT 1")
                shutil.rmtree(run_dir)
                self.assertFalse(run_dir.exists())
            finally:
                for proc in processes:
                    if proc.poll() is None:
                        proc.kill()
                        proc.communicate(timeout=5)

    def test_manifest_external_pin_chain_staged_install_and_immutable_binding(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            releases = root / "releases"
            package = releases / "line" / "versions" / "release-1"
            package.mkdir(parents=True)
            (package / "entry.py").write_bytes(b"example")
            manifest = package / "manifest.json"
            atomic_write_json(manifest, {"schema_version": 1, "identity": "line", "version": "2.0",
                                         "files": {"entry.py": sha256_file(package / "entry.py")}})
            pin = sha256_file(manifest)
            atomic_write_json(package / "build-receipt.json", {"manifest_sha256": pin})
            atomic_write_json(releases / "active-line.json", {"default_line": "line"})
            atomic_write_json(releases / "line" / "current.json", {"release_id": "release-1"})
            verified = Manifest.load(manifest, pin)
            self.assertEqual(read_active_release(releases), verified)
            verified.verify_tree()
            install = root / "installed" / "line"
            self.assertTrue(stage_install(verified, install))
            self.assertFalse(stage_install(verified, install))
            binding = root / "state" / "run-binding.json"
            payload = {"manifest_sha256": pin, "run_id": "run"}
            pin_binding(binding, payload)
            pin_binding(binding, payload)
            with self.assertRaises(ValueError):
                pin_binding(binding, {**payload, "run_id": "other"})
            (package / "extra.py").write_text("unlisted")
            with self.assertRaises(ValueError):
                verified.verify_tree()
            with self.assertRaises(ValueError):
                Manifest.load(manifest, "0" * 64)

    def test_owned_process_identity_and_detach(self):
        with tempfile.TemporaryDirectory() as temp:
            ready = Path(temp) / "ready"
            with OwnedProcess([sys.executable, "-B", "-c",
                               "import pathlib,sys,time; pathlib.Path(sys.argv[1]).touch(); time.sleep(10)",
                               str(ready)]) as child:
                identity = child.verify(lambda: ready.is_file(), timeout=6)
                self.assertTrue(identity.is_live())
                self.assertFalse(replace(identity, start="different").is_live())
                child.detach()
            try:
                self.assertEqual(process_identity(child.proc.pid), identity)
            finally:
                child.proc.kill()
                child.proc.wait(timeout=6)
            self.assertFalse(identity.is_live())

    def test_project_path_rejects_directory_links(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            real = root / "real"
            real.mkdir()
            alias = root / "alias"
            (real / "file").write_bytes(b"example")
            if os.name == "nt":
                subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/j", str(alias), str(real)],
                               capture_output=True, check=True)
            else:
                alias.symlink_to(real, target_is_directory=True)
            with self.assertRaises(UnsafePath):
                safe_path(root, "alias/file")
