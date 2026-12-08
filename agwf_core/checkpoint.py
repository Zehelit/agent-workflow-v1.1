"""Restore-rehearsed checkpoints with a consistent SQLite read snapshot."""

from contextlib import closing
from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
import time
from uuid import uuid4

from .io_atomic import (FaultControl, atomic_write_json, read_json, shared_binary,
                        strict_loads, sync_directory)
from .locks import FileLock
from .manifest import tree_hashes
from .modes import Mode
from .paths import check_ancestry, identifier, project_hashes, safe_path, sha256_file, unique_paths
from .store import Store


_ID = re.compile("[0-9a-f]{32}")


@dataclass(frozen=True)
class CapturedCheckpoint:
    run_id: str
    checkpoint_id: str
    directory: Path
    manifest_hash: str


def _copy(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with shared_binary(source) as incoming, destination.open("xb") as outgoing:
        shutil.copyfileobj(incoming, outgoing)
        outgoing.flush()
        os.fsync(outgoing.fileno())
    sync_directory(destination.parent)


class CheckpointManager:
    def __init__(self, store: Store, project: Path, root: Path):
        self.store = store
        self.project = check_ancestry(project)
        self.root = check_ancestry(root)

    def _base(self, run_id):
        return safe_path(self.root, identifier(run_id))

    @staticmethod
    def _target(base, checkpoint_id, *, stage=False):
        if not isinstance(checkpoint_id, str) or not _ID.fullmatch(checkpoint_id):
            raise ValueError("invalid checkpoint id")
        return safe_path(base, f".stage-{checkpoint_id}" if stage else checkpoint_id)

    @staticmethod
    def _cleanup(target, parent):
        if (target.exists() and check_ancestry(target).resolve().parent == parent.resolve()):
            shutil.rmtree(target)

    def capture(self, run_id, mode, label, changed_paths=(), *, backup=False,
                fault: FaultControl | None = None) -> CapturedCheckpoint:
        mode = Mode.parse(mode)
        if not isinstance(label, str) or not label.strip():
            raise ValueError("checkpoint label is required")
        base = self._base(run_id)
        base.mkdir(parents=True, exist_ok=True)
        checkpoint_id = uuid4().hex
        stage = self._target(base, checkpoint_id, stage=True)
        stage.mkdir()
        metadata_only = mode != Mode.BUILD
        try:
            manifest = {
                "id": checkpoint_id, "run_id": run_id, "created_ns": time.time_ns(), "label": label,
                "mode": mode.value, "metadata_only": metadata_only, "files": {},
            }
            with self.store.transaction() as snapshot:
                state = self.store.snapshot(run_id, snapshot)
                atomic_write_json(stage / "state.json", state, fault=fault, replace=False)
                if not metadata_only and backup:
                    with closing(sqlite3.connect(stage / "state.sqlite")) as copy:
                        snapshot.backup(copy)
                        copy.execute("PRAGMA journal_mode=DELETE")
                    manifest["backup_sha256"] = sha256_file(stage / "state.sqlite")
            if fault:
                fault.check("checkpoint.after_state")
            manifest["state_sha256"] = sha256_file(stage / "state.json")
            if not metadata_only:
                names = unique_paths(changed_paths)
                hashes = project_hashes(self.project, names)
                for name, digest in hashes.items():
                    if digest is not None:
                        _copy(safe_path(self.project, name), safe_path(stage / "files", name))
                if project_hashes(self.project, names) != hashes:
                    raise ValueError("project changed during checkpoint capture")
                manifest["files"] = hashes
                self._rehearse(stage, manifest, fault)
            if fault:
                fault.check("checkpoint.before_manifest")
            manifest_path = stage / "manifest.json"
            atomic_write_json(manifest_path, manifest, replace=False)
            return CapturedCheckpoint(run_id, checkpoint_id, stage, sha256_file(manifest_path))
        except BaseException:
            self._cleanup(stage, base)
            raise

    def _rehearse(self, stage, manifest, fault):
        with tempfile.TemporaryDirectory(prefix=".restore-", dir=stage.parent) as name:
            restored = Path(name)
            _copy(stage / "state.json", restored / "state.json")
            if sha256_file(restored / "state.json") != manifest["state_sha256"]:
                raise ValueError("state restore verification failed")
            for name, digest in manifest["files"].items():
                path = safe_path(restored / "files", name)
                if digest is None:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.touch(exist_ok=False)
                    path.unlink()
                else:
                    _copy(safe_path(stage / "files", name), path)
                if fault:
                    fault.check("checkpoint.restore_file")
            if project_hashes(restored / "files", manifest["files"]) != manifest["files"]:
                raise ValueError("file restore verification failed")
            if "backup_sha256" in manifest:
                backup = restored / "state.sqlite"
                _copy(stage / backup.name, backup)
                with closing(sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True)) as connection:
                    if (sha256_file(backup) != manifest["backup_sha256"]
                            or connection.execute("PRAGMA quick_check").fetchone() != ("ok",)):
                        raise ValueError("database restore verification failed")
                    payload = connection.execute("SELECT data FROM runs WHERE run_id=?",
                                                 (manifest["run_id"],)).fetchone()[0]
                    if strict_loads(payload) != read_json(restored / "state.json")["run"]:
                        raise ValueError("database restore disagrees with the exported run")

    def create(self, run_id, mode, label, changed_paths=(), *, backup=False, fault=None):
        base = self._base(run_id)
        base.mkdir(parents=True, exist_ok=True)
        with FileLock(base / ".checkpoint.lock"):
            image = self.capture(run_id, mode, label, changed_paths, backup=backup, fault=fault)
            return self._publish(image, base, fault)

    def publish(self, image: CapturedCheckpoint):
        base = self._base(image.run_id)
        with FileLock(base / ".checkpoint.lock"):
            return self._publish(image, base, None)

    @staticmethod
    def _validate(directory, manifest_hash, run_id, checkpoint_id):
        manifest_path = safe_path(directory, "manifest.json")
        if sha256_file(manifest_path) != manifest_hash:
            raise ValueError("checkpoint manifest changed")
        manifest = read_json(manifest_path)
        if (manifest["run_id"] != run_id or manifest["id"] != checkpoint_id
                or manifest["state_sha256"] != sha256_file(safe_path(directory, "state.json"))):
            raise ValueError("checkpoint identity or state digest changed")
        if project_hashes(directory / "files", manifest["files"]) != manifest["files"]:
            raise ValueError("checkpoint file digests changed")
        expected = {"manifest.json": manifest_hash, "state.json": manifest["state_sha256"]}
        if "backup_sha256" in manifest:
            expected["state.sqlite"] = manifest["backup_sha256"]
        expected.update({f"files/{name}": digest for name, digest in manifest["files"].items()
                         if digest is not None})
        if tree_hashes(directory) != expected:
            raise ValueError("unexpected checkpoint files")
        return manifest

    def _publish(self, image, base, fault):
        stage = self._target(base, image.checkpoint_id, stage=True)
        target = self._target(base, image.checkpoint_id)
        if image.directory != stage:
            raise ValueError("checkpoint staging path is outside its expected run")
        with self.store.transaction() as tx:
            registered = self.store.get("checkpoints", image.run_id, image.checkpoint_id, tx)
        if registered and registered["manifest_hash"] == image.manifest_hash and not registered.get("retired"):
            self._validate(target, image.manifest_hash, image.run_id, image.checkpoint_id)
            return registered
        promoted = False
        try:
            manifest = self._validate(stage, image.manifest_hash, image.run_id, image.checkpoint_id)
            stage.rename(target)
            promoted = True
            sync_directory(base)
            if fault:
                fault.check("checkpoint.before_register")
            record = {**manifest, "manifest_hash": image.manifest_hash, "verified": True}
            with self.store.transaction(write=True) as tx:
                self.store.put("checkpoints", image.run_id, image.checkpoint_id, record, tx, immutable=True)
        except BaseException:
            self._cleanup(target if promoted else stage, base)
            raise
        self._prune(image.run_id, base)
        return record

    def _prune(self, run_id, base):
        with self.store.transaction(write=True) as tx:
            records = self.store.records("checkpoints", run_id, tx)
            ordered = sorted((row for row in records.values() if not row.get("retired")),
                             key=lambda row: (row["created_ns"], row["id"]), reverse=True)
            retired = [row for row in records.values() if row.get("retired")] + ordered[2:]
            for row in retired:
                self.store.put("checkpoints", run_id, row["id"], {**row, "retired": True}, tx)
        for row in retired:
            directory = self._target(base, row["id"])
            if directory.exists():
                manifest = safe_path(directory, "manifest.json")
                if not manifest.exists() or sha256_file(manifest) != row["manifest_hash"]:
                    continue
                self._cleanup(directory, base)
            with self.store.transaction(write=True) as tx:
                self.store.delete("checkpoints", run_id, row["id"], tx)

    def latest(self, run_id, tx=None):
        if tx is None:
            with self.store.transaction() as tx:
                return self.latest(run_id, tx)
        rows = self.store.records("checkpoints", run_id, tx).values()
        return max((row for row in rows if not row.get("retired")),
                   key=lambda row: (row["created_ns"], row["id"]), default=None)

    def verify_record(self, run_id, record):
        if not record or record.get("retired") or record.get("verified") is not True:
            return False
        try:
            base = self._base(run_id)
            manifest = self._validate(self._target(base, record["id"]), record["manifest_hash"],
                                      run_id, record["id"])
            return all(record[key] == value for key, value in manifest.items())
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def verify(self, run_id, checkpoint_id):
        with self.store.transaction() as tx:
            record = self.store.get("checkpoints", run_id, checkpoint_id, tx)
        return self.verify_record(run_id, record)
