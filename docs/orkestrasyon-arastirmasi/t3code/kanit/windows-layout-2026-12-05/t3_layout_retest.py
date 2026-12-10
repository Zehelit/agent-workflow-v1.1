"""Run both Windows ThreadLaunch layout cases with quoted and plain cmd fixtures."""
from difflib import unified_diff
import json
import os
from pathlib import Path
import subprocess
import sys

root, node, output = map(lambda value: Path(value).resolve(), sys.argv[1:])
server = root / "apps/server"
source = server / "src/orchestration-v2/ThreadLaunchService.test.ts"
original = source.read_text(encoding="utf-8")
base = chr(96) + 'echo create >> "' + chr(36) + '{ran}" && git worktree add -q -b "$T3_WORKTREE_BRANCH" "$T3_WORKTREE_PROJECT_PATH"' + chr(96)
quoted = chr(96) + 'echo create>>"' + chr(36) + '{ran}" && git worktree add -q -b "%T3_WORKTREE_BRANCH%" "%T3_WORKTREE_PROJECT_PATH%"' + chr(96)
plain = chr(96) + 'echo create>>' + chr(36) + '{ran}&&git worktree add -q -b %T3_WORKTREE_BRANCH% %T3_WORKTREE_PROJECT_PATH%' + chr(96)
if original.count(base) != 1:
    raise ValueError("Expected one project layout command")
created = []
try:
    for label, command in (("quoted", quoted), ("plain", plain)):
        text = original.replace(base, command, 1)
        for variable in ("full", "above"):
            original_check = (
                f'assert.equal({variable}.runs[0]?.status, "starting");\n'
                '        assert.equal(yield* ran, "create\\n");'
            )
            if text.count(original_check) != 1:
                raise ValueError(f"Expected one outcome for {variable}")
            log = (
                f'const {variable}Marker = (yield* ran).replace(/\\r\\n/g, "\\n");\n'
                f'        console.info(JSON.stringify({{ label: "{label}", branch: "{variable}", status: {variable}.runs[0]?.status, path: {variable}.thread.worktreePath, marker: {variable}Marker, turnItems: {variable}.turnItems }}));\n'
            )
            if label == "quoted":
                check = (
                    f'        assert.equal({variable}.runs[0]?.status, "failed");\n'
                    f'        assert.isNull({variable}.thread.worktreePath);\n'
                    f'        assert.equal({variable}Marker, "");'
                )
            else:
                check = (
                    f'        assert.equal({variable}.runs[0]?.status, "starting");\n'
                    f'        assert.isString({variable}.thread.worktreePath);\n'
                    f'        assert.equal({variable}Marker, "create\\n");'
                )
            text = text.replace(original_check, log + check, 1)
        path = source.with_name(f"ThreadLaunchService.windows-{label}-layout.test.ts")
        with path.open("x", encoding="utf-8") as target:
            target.write(text)
        created.append(path)
        (output / f"{label}.diff").write_text("".join(unified_diff(
            original.splitlines(keepends=True), text.splitlines(keepends=True),
            fromfile=source.name, tofile=path.name,
        )), encoding="utf-8")
    env = os.environ.copy()
    env["PATH"] = str(node.parent) + os.pathsep + env["PATH"]
    command = [
        str(root / "node_modules/.bin/vp.cmd"), "test", "run",
        *(str(path.relative_to(server)) for path in created), "--maxWorkers=1",
        "-t", "below full access gets no worktree|approved layout command only",
        "--reporter=default", "--reporter=json", "--outputFile.json", str(output / "test-report.json"),
    ]
    with (output / "test-run.log").open("wb") as log:
        result = subprocess.run(command, cwd=server, env=env, stdout=log, stderr=log, timeout=300)
    report = output / "test-report.json"
    if report.exists():
        stats = json.loads(report.read_bytes())
        print({key: stats[key] for key in ("numPassedTests", "numFailedTests", "numPendingTests")})
    sys.exit(result.returncode)
finally:
    for path in created:
        path.unlink()
