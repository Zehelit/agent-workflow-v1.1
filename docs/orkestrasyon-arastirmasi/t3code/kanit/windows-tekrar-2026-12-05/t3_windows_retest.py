"""Retest five Windows assertions using separate copies of the two upstream fixtures."""
from difflib import unified_diff
import json
import os
from pathlib import Path
import subprocess
import sys

root, node, out = (Path(a).resolve() for a in sys.argv[1:])
server=root/"apps/server"
files=[
    server/"src/orchestration-v2/ThreadLaunchService.test.ts",
    server/"src/peer/handoff/ThreadHandoff.test.ts",
]
out.mkdir()
created=[]
diffs=[]
def replace_once(text, old, new):
    if old not in text:
        raise ValueError(f"Expected fixture expression was missing: {old}")
    return text.replace(old,new,1)
def ts(value):
    return value.replace("~QUOTE~",chr(96)).replace("~DOLLAR~","$")
try:
    for index,source in enumerate(files):
        original=source.read_text(encoding="utf-8")
        updated=original
        if index==0:
            updated='import { normalize } from "node:path";\n'+updated
            updated=replace_once(updated,ts('const worktreePath = ~QUOTE~~DOLLAR~{directory}/worktree~QUOTE~;'),
                                 ts('const worktreePath = normalize(~QUOTE~~DOLLAR~{directory}/worktree~QUOTE~);'))
            updated=replace_once(updated,ts('          create: ~QUOTE~echo create >> "~DOLLAR~{ran}" && git worktree add -q -b "$T3_WORKTREE_BRANCH" "$T3_WORKTREE_PROJECT_PATH"~QUOTE~,'),
                                 ts('          create: ~QUOTE~echo create>>"~DOLLAR~{ran}" && git worktree add -q -b "%T3_WORKTREE_BRANCH%" "%T3_WORKTREE_PROJECT_PATH%"~QUOTE~,'))
            updated=updated.replace('assert.equal(yield* ran, "create\\n");','assert.equal((yield* ran).replace(/\\r\\n/g, "\\n"), "create\\n");',2)
        else:
            updated=replace_once(updated,
                '        expect(failed.message).toContain(\n          reason === "branch diverged"\n            ? "commits the handed-off work lacks"\n            : "A checkout already sits where this one would go.",\n        );',
                '        if (reason === "branch diverged") {\n          expect(failed.message).toContain("commits the handed-off work lacks");\n        } else {\n          expect(["git worktree failed.", "A checkout already sits where this one would go."]).toContain(failed.message);\n        }')
        path=source.with_name(source.name.replace(".test.ts",".windows-retest.test.ts"))
        with path.open("x",encoding="utf-8") as f:
            f.write(updated)
        created.append(path)
        diffs.extend(unified_diff(original.splitlines(keepends=True),updated.splitlines(keepends=True),
                                  fromfile=source.name,tofile=path.name))
    (out/"fixture-changes.diff").write_text("".join(diffs),encoding="utf-8")
    env=os.environ.copy()
    env["PATH"]=str(node.parent)+os.pathsep+env["PATH"]
    names="launches from .* with the fetched commit|below full access gets no worktree|approved layout command only|worktree unavailable releases the source thread"
    with (out/"command.log").open("wb") as log:
        p=subprocess.run([str(root/"node_modules/.bin/vp.cmd"),"test","run",
             *(str(p.relative_to(server)) for p in created),"--maxWorkers=1","-t",names,
             "--reporter=json","--outputFile",str(out/"fixture-test.json")],
             cwd=server,env=env,stdout=log,stderr=log,timeout=150)
    if (out/"fixture-test.json").exists():
        summary = json.loads((out/"fixture-test.json").read_bytes())
        print({k:summary[k] for k in ("numPassedTests","numFailedTests","numPendingTests")})
        for file in summary["testResults"]:
            for row in file["assertionResults"]:
                if row["status"] in ("passed","failed"):
                    print(row["status"],row["title"])
    sys.exit(p.returncode)
finally:
    for path in created:
        path.unlink()

