"""Build the deterministic AGWF v2 release and separate stable launchers."""

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import zipfile
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agwf_core.io_atomic import canonical_json
from agwf_core.paths import check_ancestry, unique_paths

IDENTITY = "agent-workflow-v2-0"
VERSION = "2.0"
PACKAGE_ROOTS = ("agwf_core", "adapters", "agwf_mcp")
SKILL_FILES = ("SKILL.md", "candidate-profile.json", "scripts/agwf_cli.py")
STABLE_FILES = ("agwf_v2.py", "v2_hook_shim.py")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def payload(source):
    skill = source / "skills" / IDENTITY
    stable = source / "skills" / "agent-workflow-current" / "scripts"
    sources = {name: skill / name for name in SKILL_FILES}
    for dirname in PACKAGE_ROOTS:
        directory = check_ancestry(source / dirname)
        if not directory.is_dir():
            raise ValueError(f"missing package directory {dirname}")
        for path in directory.rglob("*"):
            relative = path.relative_to(source)
            if "__pycache__" in relative.parts or path.suffix not in {".py", ".md", ".toml"}:
                continue
            sources[relative.as_posix()] = path
    unique_paths(sources)
    files = {name: check_ancestry(path).read_bytes() for name, path in sorted(sources.items())}
    launchers = {name: check_ancestry(stable / name).read_bytes() for name in STABLE_FILES}
    launchers["SKILL.md"] = check_ancestry(stable.parent / "SKILL.md").read_bytes()
    return files, launchers


def _archive(path, entries):
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED, compresslevel=9) as stream:
        for name, data in sorted(entries.items()):
            member = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            member.compress_type = zipfile.ZIP_DEFLATED
            stream.writestr(member, data, compresslevel=9)


def build(source, output):
    source, output = check_ancestry(source), check_ancestry(output)
    if output.exists() or any(output.is_relative_to(source / directory)
                              for directory in (*PACKAGE_ROOTS, "skills")):
        raise ValueError("build destination must be new and outside the payload directories")
    files, launchers = payload(source)
    manifest = canonical_json({"schema_version": 1, "identity": IDENTITY, "version": VERSION,
                               "files": {name: digest(data) for name, data in files.items()}})
    receipt = {"schema_version": 1, "identity": IDENTITY, "version": VERSION,
               "manifest_sha256": digest(manifest), "files": len(files),
               "stable_files": {name: digest(data) for name, data in launchers.items()}}
    files["manifest.json"] = manifest
    files["build-receipt.json"] = canonical_json(receipt)
    entries = {f"{IDENTITY}/{name}": data for name, data in files.items()}
    entries.update({f"stable/{name}": data for name, data in launchers.items()})
    output.mkdir(parents=True)
    for name, data in entries.items():
        destination = output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    archive = output / (IDENTITY + ".zip")
    _archive(archive, entries)
    receipt["zip_sha256"] = digest(archive.read_bytes())
    receipt["activated"] = False
    (output / "build-receipt.json").write_bytes(canonical_json(receipt))
    return receipt


def check_determinism(source):
    with tempfile.TemporaryDirectory(prefix="agwf-v2-build-") as folder:
        one, two = (Path(folder) / name for name in ("first", "second"))
        first, second = build(source, one), build(source, two)
        outputs = [{child.relative_to(root): child.read_bytes() for child in root.rglob("*") if child.is_file()}
                   for root in (one, two)]
        if first != second or outputs[0] != outputs[1]:
            raise ValueError("two clean builds differ")
        return {**first, "deterministic": True}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, default=ROOT)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--output", type=Path)
    action.add_argument("--check-determinism", action="store_true")
    args = cli.parse_args()
    try:
        result = build(args.source, args.output) if args.output else check_determinism(args.source)
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
