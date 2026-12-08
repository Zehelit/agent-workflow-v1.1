"""Externally pinned releases, immutable run bindings and staged installation."""

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
from types import MappingProxyType
from typing import Mapping

from .io_atomic import atomic_write_json, read_bytes, read_json, strict_loads, sync_directory
from .locks import FileLock
from .paths import check_ancestry, checked_stat, identifier, normalize_path, safe_path, sha256_file, unique_paths


_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_METADATA = frozenset({"manifest.json", "build-receipt.json", ".installation.json"})


def require_sha256(value) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise ValueError("a SHA-256 digest is required")
    return value


@dataclass(frozen=True)
class Manifest:
    path: Path
    sha256: str
    identity: str
    version: str
    files: Mapping[str, str]

    @classmethod
    def load(cls, path: Path, expected_sha256: str):
        path = check_ancestry(path)
        expected = require_sha256(expected_sha256)
        data = read_bytes(path)
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("manifest differs from the external digest")
        document = strict_loads(data)
        if (not isinstance(document, dict) or set(document) != {"schema_version", "identity", "version", "files"}
                or type(document["schema_version"]) is not int or document["schema_version"] != 1):
            raise ValueError("unsupported manifest format")
        line = identifier(document["identity"])
        version = document["version"]
        files = document["files"]
        if not isinstance(version, str) or not version or not isinstance(files, dict) or not files:
            raise ValueError("manifest must contain its version and file inventory")
        unique_paths(files)
        for name, digest in files.items():
            if normalize_path(name) != name or name.casefold() in _METADATA:
                raise ValueError(f"invalid manifest member: {name}")
            require_sha256(digest)
        return cls(path, expected, line, version, MappingProxyType(files))

    def verify_tree(self) -> None:
        if sha256_file(check_ancestry(self.path)) != self.sha256:
            raise ValueError("manifest changed after loading")
        allowed = {self.path.name, "build-receipt.json"} - set(self.files)
        if tree_hashes(self.path.parent, excluded=allowed) != self.files:
            raise ValueError("release inventory or file hashes changed")

    def binding(self, run_id: str, project: Path):
        return {"schema_version": 1, "identity": self.identity, "version": self.version,
                "run_id": identifier(run_id), "project": str(check_ancestry(project)),
                "manifest_path": str(self.path), "manifest_sha256": self.sha256,
                "dependencies": dict(self.files)}


def tree_hashes(root: Path, *, excluded=frozenset()) -> dict[str, str]:
    root = check_ancestry(root)
    files = {}
    observed = []
    pending = [root]
    while pending:
        directory = pending.pop()
        for path in directory.iterdir():
            name = path.relative_to(root).as_posix()
            observed.append(name)
            state = checked_stat(path)
            if state is None:
                raise ValueError(f"file disappeared from release inventory: {name}")
            if stat.S_ISDIR(state.st_mode):
                pending.append(path)
            elif name not in excluded:
                files[name] = sha256_file(path)
    unique_paths(observed)
    return files


def read_active_release(root: Path, *, expected_sha256: str | None = None) -> Manifest:
    """Read pointers and the manifest only. Full tree verification is explicit."""
    root = check_ancestry(root)
    line = identifier(read_json(safe_path(root, "active-line.json", check_case=False))["default_line"])
    base = safe_path(root, line, check_case=False)
    release_id = identifier(read_json(safe_path(base, "current.json", check_case=False))["release_id"])
    release = safe_path(base, f"versions/{release_id}", check_case=False)
    receipt = read_json(safe_path(release, "build-receipt.json", check_case=False))
    pin = require_sha256(receipt["manifest_sha256"])
    if expected_sha256 is not None and pin != require_sha256(expected_sha256):
        raise ValueError("release receipt disagrees with the supplied manifest digest")
    manifest = Manifest.load(safe_path(release, "manifest.json", check_case=False), pin)
    if manifest.identity != line:
        raise ValueError("active line and manifest identity disagree")
    return manifest


def pin_binding(path: Path, payload: dict) -> None:
    target = check_ancestry(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(target.with_suffix(".lock")):
        if checked_stat(target) is None:
            atomic_write_json(target, payload, replace=False)
        elif read_json(target) != payload:
            raise ValueError("immutable run binding mismatch")


def _inherit_permissions(root: Path) -> None:
    if os.name == "nt":
        exe = Path(os.environ["SystemRoot"]) / "System32" / "icacls.exe"
        subprocess.run([str(exe), str(root), "/reset"], capture_output=True, check=True)


def stage_install(manifest: Manifest, destination: Path, *, update: bool = False) -> bool:
    dest = check_ancestry(destination)
    source = manifest.path.parent
    if dest.name != manifest.identity or dest.is_relative_to(source) or source.is_relative_to(dest):
        raise ValueError("destination must match the release identity and be separate from its source")
    dest.parent.mkdir(parents=True, exist_ok=True)
    expected = {**manifest.files, "manifest.json": manifest.sha256}
    receipt_name = ".installation.json"
    manifest.verify_tree()
    with FileLock(dest.with_name(f".{dest.name}.install.lock")):
        installation_exists = checked_stat(dest) is not None
        if installation_exists:
            marker = safe_path(dest, receipt_name)
            current = tree_hashes(dest, excluded={receipt_name})
            if not marker.is_file() or read_json(marker) != {"identity": manifest.identity, "files": current}:
                raise ValueError("destination is not an unmodified owned installation")
            if current == expected:
                return False
            if not update:
                raise ValueError("updating the installation requires explicit authorization")
        transaction = Path(tempfile.mkdtemp(dir=dest.parent, prefix=".install-"))
        staged, previous = transaction / "staged", transaction / "previous"
        retain_backup = False
        try:
            _inherit_permissions(transaction)
            staged.mkdir()
            for name in expected:
                target = safe_path(staged, name)
                target.parent.mkdir(parents=True, exist_ok=True)
                origin = manifest.path if name == "manifest.json" else safe_path(source, name)
                shutil.copyfile(origin, target)
            if tree_hashes(staged) != expected:
                raise ValueError("staged files differ from the pinned release")
            atomic_write_json(staged / receipt_name, {"identity": manifest.identity, "files": expected},
                              replace=False)
            if installation_exists:
                dest.rename(previous)
                retain_backup = True
            try:
                staged.rename(dest)
            except OSError:
                if retain_backup:
                    previous.rename(dest)
                    retain_backup = False
                raise
            retain_backup = False
            sync_directory(dest.parent)
        finally:
            if not retain_backup and check_ancestry(transaction).resolve().parent == dest.parent.resolve():
                shutil.rmtree(transaction)
        return True
