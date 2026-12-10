"""Install Herdr's Windows Codex hook in isolation and send a synthetic SessionStart to a real pane."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
from time import monotonic, sleep
from uuid import uuid4

binary, evidence = map(Path, sys.argv[1:])
root = Path(mkdtemp(prefix="herdr-hook-fixture-"))
for name in ("codex-home", "work"):
    (root / name).mkdir()
conf = root / "config.toml"
conf.write_text('[terminal]\ndefault_shell = "cmd.exe"\n[session]\nresume_agents_on_restore = false\n[update]\nmanifest_check = false\n', encoding="utf-8")
env = {k: v for k, v in os.environ.items() if not k.startswith(("HERDR_", "CODEX_"))}
sid = "fixture-herdr-hook-" + uuid4().hex[:10]
env.update(HERDR_CONFIG_PATH=str(conf), XDG_CONFIG_HOME=str(root/"config"), XDG_STATE_HOME=str(root/"state"),
           CODEX_HOME=str(root/"codex-home"), HERDR_SESSION=sid)
flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
def cli(*args):
    return subprocess.run([str(binary), *args], cwd=root, env=env, text=True, encoding="utf-8", errors="replace",
                          capture_output=True, timeout=12, creationflags=flags)
def api(*args):
    p = cli(*args)
    if not p.returncode:
        return json.loads(p.stdout)["result"]
    raise RuntimeError(" ".join(args) + " failed")
def wait_ready():
    deadline = monotonic() + 15
    while monotonic() < deadline:
        if cli("workspace","list").returncode == 0:
            return
        sleep(.25)
    raise TimeoutError("Herdr server did not open")
def write_report(result):
    evidence.write_text(json.dumps(result, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")

install = cli("integration","install","codex")
assert install.returncode == 0, install.stdout + install.stderr
hook = next((root/"codex-home").rglob("herdr-agent-state.ps1"))
hooks_file = root/"codex-home"/"hooks.json"
settings = json.loads(hooks_file.read_text(encoding="utf-8"))
data = {"installed": install.returncode == 0, "hooks": settings, "workspace": str(root)}
with (root/"server.log").open("w", encoding="utf-8") as log:
    server = subprocess.Popen([str(binary), "server"], env=env, cwd=root, stdin=subprocess.DEVNULL,
                              stdout=log, stderr=log, creationflags=flags)
    try:
        wait_ready()
        pane = api("workspace","create","--cwd",str(root/"work"),"--label","hook-fixture")["root_pane"]["pane_id"]
        before = api("pane","get",pane)
        fake = str(uuid4())
        trace = root/"work"/"synthetic-rollout.jsonl"
        trace.write_text('{"fixture":true}\n', encoding="utf-8")
        payload = {"hook_event_name":"SessionStart","session_id":fake,"source":"startup","transcript_path":str(trace)}
        hook_env = dict(env, HERDR_ENV="1", HERDR_PANE_ID=pane, HERDR_BIN_PATH=str(binary), CODEX_THREAD_ID=fake)
        command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(hook), "session"]
        mismatched = subprocess.run(command, input=json.dumps(dict(payload, session_id=str(uuid4()))), env=hook_env,
                                   capture_output=True, text=True, timeout=12, creationflags=flags)
        control = api("pane","get",pane)
        sent = subprocess.run(command, input=json.dumps(payload), env=hook_env, capture_output=True, text=True,
                              timeout=12, creationflags=flags)
        after = api("pane","get",pane)
        data.update(pane=pane, fake=fake, before=before, control=control, after=after,
                    mismatched_exit=mismatched.returncode, matching_exit=sent.returncode)
        assert fake not in json.dumps(before) and fake not in json.dumps(control)
        assert fake in json.dumps(after), "Herdr pane did not record session reference"
    finally:
        cli("server","stop")
        if server.poll() is None:
            try:
                server.wait(timeout=8)
            except subprocess.TimeoutExpired:
                server.terminate()
                server.wait(timeout=8)
        data["server_exit"] = server.returncode
        write_report(data)
