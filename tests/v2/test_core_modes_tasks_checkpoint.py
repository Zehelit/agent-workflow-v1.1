from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest

from agwf_core.checkpoint import CheckpointManager
from agwf_core.io_atomic import FaultControl, canonical_json, read_json
from agwf_core.modes import Mode, ModeState
from agwf_core.store import Store
from agwf_core.tasks import TaskGraph, TaskSpec


class ModesTasksCheckpointTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / "project"
        self.project.mkdir()
        self.store = Store(self.root / "data" / "run.sqlite")
        self.store.create_run("run", {"plan_version": 0, "counter": 0})
        self.graph = TaskGraph(self.store, self.project)
        self.checkpoints = CheckpointManager(self.store, self.project, self.root / "checkpoints")

    def test_modes_only_advance_and_writes_are_dirty(self):
        state = ModeState()
        self.assertTrue(state.advance(Mode.DEBATE))
        self.assertFalse(state.advance(Mode.FAST))
        self.assertTrue(state.observe(["docs/example.md"]))
        self.assertFalse(state.advance(Mode.DEBATE))
        self.assertEqual(state.mode, Mode.BUILD)
        self.assertEqual(state.dirty_unverified_files, {"docs/example.md"})
        self.assertTrue(ModeState().observe(write=True))

    def test_dag_writer_conflicts_and_persistent_invalidation(self):
        with self.assertRaisesRegex(ValueError, "cycle"):
            self.graph.install("run", (TaskSpec("x", depends_on=("y",)), TaskSpec("y", depends_on=("x",))))
        for paths in (("output.txt", "OUTPUT.txt"), ("dir", "dir/file")):
            with self.assertRaises(ValueError):
                self.graph.install("run", (TaskSpec("a", claimed_writes=(paths[0],)),
                                           TaskSpec("b", claimed_writes=(paths[1],))))
        source = self.project / "input.txt"
        source.write_bytes(b"input")
        task = TaskSpec("build", claimed_writes=("output.txt",), file_inputs=("input.txt",),
                        criteria=("checked",))
        review = TaskSpec("review", role="verifier", depends_on=("build",))
        self.assertEqual(self.graph.install("run", (task, review)), 1)
        with self.assertRaises(ValueError):
            self.graph.begin("run", "review", "reviewer")
        self.graph.begin("run", "build", "worker")
        output = self.project / "output.txt"
        output.write_text("approved")
        hashes = self.graph.finish("run", "build", "worker")
        context = self.graph.verifier_context("run", "build", git_diff="diff", test_summary="passed")
        self.assertEqual(set(context), {"git_diff", "changed_paths", "output_hashes", "criteria", "test_summary"})
        self.assertEqual(context["output_hashes"], hashes)
        output.write_text("drift")
        self.assertEqual(self.graph.invalidate_drift("run"), ("build", "review"))
        output.write_text("approved")
        self.assertEqual(self.graph.invalidate_drift("run"), ("build", "review"))
        with self.assertRaises(ValueError):
            self.graph.begin("run", "build", "worker")
        self.assertEqual(self.graph.install("run", (task, review), expected_version=1), 2)
        self.graph.begin("run", "build", "new-worker")
        source.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.graph.finish("run", "build", "new-worker")
        self.assertEqual(self.graph.invalidate_drift("run"), ("build", "review"))

    def test_checkpoint_crash_keeps_previous_good_snapshot_and_prunes(self):
        artifact = self.project / "output.txt"
        artifact.write_bytes(b"first")
        first = self.checkpoints.create("run", Mode.BUILD, "first", ("output.txt", "deleted.txt"))
        for step in ("checkpoint.after_state", "checkpoint.restore_file", "checkpoint.before_register"):
            artifact.write_bytes(step.encode())
            with self.subTest(step=step), self.assertRaisesRegex(OSError, step):
                self.checkpoints.create("run", Mode.BUILD, "failure", ("output.txt",),
                                        fault=FaultControl(step))
            self.assertEqual(self.checkpoints.latest("run")["id"], first["id"])
            self.assertTrue(self.checkpoints.verify("run", first["id"]))
        second = self.checkpoints.create("run", Mode.BUILD, "second", ("output.txt",))
        third = self.checkpoints.create("run", Mode.BUILD, "third", ("output.txt",))
        self.assertTrue(self.checkpoints.verify("run", second["id"]))
        self.assertTrue(self.checkpoints.verify("run", third["id"]))
        self.assertFalse(self.checkpoints.verify("run", first["id"]))
        self.assertEqual(len(list((self.checkpoints.root / "run").glob("*/manifest.json"))), 2)

    def test_snapshot_reads_consistent_wal_while_another_writer_is_open(self):
        pending = threading.Event()
        release = threading.Event()

        def writer():
            with self.store.transaction(write=True) as tx:
                row = self.store.run("run", tx)
                row["counter"] = 500
                self.store.save_run("run", row, tx)
                pending.set()
                if not release.wait(10):
                    raise TimeoutError("snapshot never completed")

        (self.project / "output").write_bytes(b"tracked")
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(writer)
            try:
                self.assertTrue(pending.wait(3))
                # The snapshot and optional SQLite backup use an already-open read transaction.
                image = self.checkpoints.capture("run", Mode.BUILD, "wal", ("output",), backup=True)
                state_path = image.directory / "state.json"
                state = read_json(state_path)
                self.assertEqual(state["run"]["counter"], 0)
                self.assertEqual(state_path.read_bytes(), canonical_json(state))
                database = (image.directory / "state.sqlite").as_uri() + "?mode=ro"
                with closing(sqlite3.connect(database, uri=True)) as backup:
                    value = backup.execute("SELECT json_extract(data, '$.counter') FROM runs").fetchone()
                    self.assertEqual(value[0], 0)
            finally:
                release.set()
            future.result(timeout=5)
        self.assertEqual(self.store.run("run")["counter"], 500)
        saved = self.checkpoints.publish(image)
        self.assertTrue(self.checkpoints.verify("run", saved["id"]))

    def test_debate_and_fast_checkpoints_do_not_read_file_payloads(self):
        for mode in (Mode.FAST, Mode.DEBATE):
            row = self.checkpoints.create("run", mode, "metadata", ("not-present.txt",))
            self.assertTrue(row["metadata_only"])
            directory = self.checkpoints.root / "run" / row["id"]
            self.assertFalse((directory / "files").exists())
            self.assertTrue(self.checkpoints.verify("run", row["id"]))
