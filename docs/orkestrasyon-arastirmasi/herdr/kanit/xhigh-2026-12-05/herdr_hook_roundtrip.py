"""Exercise real Codex SessionStart and native resume with an isolated loopback provider."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import mkdtemp
from time import monotonic, sleep
from uuid import uuid4

herdr, codex, fixtures, evidence = map(Path, sys.argv[1:5])
isolated_launcher = "--no-daemon-resume" in sys.argv[5:]
sys.path.insert(0, str(fixtures))
from e00_live import Server
from native_fixture import Provider

root = Path(mkdtemp(prefix="herdr-hook-roundtrip-"))
home, work = root / "codex-home", root / "work"
home.mkdir()
work.mkdir()
conf = root / "config.toml"
conf.write_text('[terminal]\ndefault_shell = "cmd.exe"\n[session]\nresume_agents_on_restore = true\n[update]\nmanifest_check = false\n', encoding="utf-8")
env = {k: v for k, v in os.environ.items() if not k.startswith(("HERDR_", "CODEX_", "OPENAI_"))}
sid = "hdr-roundtrip-" + uuid4().hex[:10]
env.update(HERDR_CONFIG_PATH=str(conf), XDG_CONFIG_HOME=str(root/"config"), XDG_STATE_HOME=str(root/"state"),
           CODEX_HOME=str(home), HERDR_SESSION=sid, CDX_FIXTURE_TOKEN="local-fixture",
           PATH=str(codex.parent)+os.pathsep+env["PATH"])
flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
report = {"root": str(root), "provider": "scripted loopback", "model": "gpt-6.2-sol", "effort": "xhigh"}
if isolated_launcher:
    launcher = Path(os.environ["HERDR_FIXTURE_RESUME_BIN"])
    shutil.copy2(launcher, work / "codex.exe")
    env["HERDR_FIXTURE_CODEX_BIN"] = str(codex)
    report["resume_launcher"] = "temporary workdir codex.exe forwards UUID resume with --no-daemon --no-alt-screen"

def cli(*args):
    return subprocess.run([str(herdr), *args], cwd=root, env=env, text=True, encoding="utf-8",
                          errors="replace", capture_output=True, timeout=12, creationflags=flags)

def api(*args):
    p = cli(*args)
    if not p.returncode:
        return json.loads(p.stdout)["result"]
    raise RuntimeError(" ".join(args[:2]) + ": " + p.stderr[:500])

def until(request, seconds):
    end = monotonic() + seconds
    while monotonic() < end:
        value = request()
        if value:
            return value
        sleep(.3)
    raise TimeoutError("Expected observation did not arrive")

def start(label):
    with (root / ("server-"+label+".log")).open("w", encoding="utf-8") as log:
        process = subprocess.Popen([str(herdr), "server"], cwd=root, env=env, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=log, creationflags=flags)
    until(lambda: cli("workspace", "list").returncode == 0, 15)
    return process

def stop(process):
    cli("server", "stop")
    try:
        return process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.terminate()
        return process.wait(timeout=6)

def setup(backend):
    config = home / "config.toml"
    config.write_text(
        'model = "gpt-6.2-sol"\nmodel_reasoning_effort = "xhigh"\nmodel_provider = "fixture"\napproval_policy = "never"\nsandbox_mode = "read-only"\n'
        'check_for_update_on_startup = false\n'
        '[features]\nplugins = false\nhooks = true\n'
        '[model_providers.fixture]\nname = "Loopback fixture"\nbase_url = "http://127.0.0.1:' + str(backend.port) +
        '/v1"\nwire_api = "responses"\nenv_key = "CDX_FIXTURE_TOKEN"\nsupports_websockets = false\nrequest_max_retries = 0\nstream_max_retries = 0\n'
        '[projects.' + json.dumps(str(work).lower()) + ']\ntrust_level = "trusted"\n', encoding="utf-8")
    install=cli("integration","install","codex")
    assert install.returncode == 0, install.stderr
    hook=next(home.rglob("herdr-agent-state.ps1"))
    with (root/"app-server.log").open("w", encoding="utf-8") as log:
        server = subprocess.Popen([str(codex),"app-server","--listen","stdio://"], cwd=work, env=env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True,
                                  encoding="utf-8", creationflags=flags)
        rpc=Server(server)
        try:
            rpc.call("initialize", {"clientInfo":{"name":"herdr-hook-roundtrip","version":"1"},"capabilities":{"experimentalApi":True}})
            rpc.send({"method":"initialized"})
            request={"cwds":[str(work)]}
            data=rpc.call("hooks/list",request)["data"][0]
            matches=[h for h in data["hooks"] if h.get("eventName")=="sessionStart" and str(hook).lower() in h.get("command","").lower()]
            assert len(matches)==1, [h.get("source") for h in data["hooks"]]
            selected=matches[0]
            if selected.get("trustStatus") != "trusted":
                rpc.call("config/batchWrite", {"edits":[{"keyPath":"hooks.state","value":{selected["key"]:{"trusted_hash":selected["currentHash"]}},
                                                       "mergeStrategy":"upsert"}],"reloadUserConfig":True})
            report["hook"]={k:selected[k] for k in ("key","eventName","currentHash","trustStatus")}
        finally:
            server.terminate()
            server.wait(timeout=8)

def pane_session(pane):
    return api("pane","get",pane)["pane"].get("agent_session")

def rollout(thread):
    for path in (home/"sessions").rglob("rollout-*.jsonl"):
        if not path.name.endswith(thread+".jsonl"):
            continue
        result=[]
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                result.append(json.loads(line))
            except ValueError:
                continue
        return result
    return []

def ask(pane, prompt):
    assert cli("pane","send-text",pane,prompt).returncode == 0
    sleep(1.5)
    assert cli("pane","send-keys",pane,"Enter").returncode == 0

def count_terminal(thread):
    return sum(r["type"]=="event_msg" and r["payload"].get("type")=="task_complete" for r in rollout(thread))

process = None
try:
    with Provider("standalone") as backend:
        setup(backend)
        process = start("first")
        pane = api("workspace","create","--cwd",str(work),"--label","Codex hook runtime")["root_pane"]["pane_id"]
        report["pane"]=pane
        assert pane_session(pane) is None
        invoke = subprocess.list2cmdline([str(codex),"--no-daemon","--no-alt-screen"])
        assert cli("pane","run",pane,invoke).returncode == 0
        sleep(4)
        ask(pane,"HERDR-HOOK-FIRST. Return the fixture answer.")
        start_ref=until(lambda: pane_session(pane),35)
        report["start_reference"]=start_ref
        assert start_ref["source"]=="herdr:codex", start_ref
        thread=start_ref["value"]
        until(lambda: count_terminal(thread)==1,30)
        report["restart_exit"]=stop(process)
        assert report["restart_exit"]==0
        process=start("second")
        request=lambda: pane_session(pane)
        restored=until(request,15)
        report["restored_reference"]=restored
        assert restored["value"]==thread, restored
        sleep(4)
        ask(pane,"HERDR-HOOK-AFTER. Return the fixture answer.")
        until(lambda: count_terminal(thread)==2,35)
        report["turn_contexts"]=[{k:r["payload"].get(k) for k in ("turn_id","model","effort")}
                                 for r in rollout(thread) if r["type"]=="turn_context"]
        report["requests"]=[{"model":r["model"],"reasoning":r["reasoning"]} for r in backend.requests]
        assert len(report["turn_contexts"])==2
        assert all(r["model"]=="gpt-6.2-sol" and r["effort"]=="xhigh" for r in report["turn_contexts"])
        report["accepted"]=True
except (AssertionError, RuntimeError, TimeoutError, KeyError, OSError) as error:
    report["error"]=str(error)
    if process and process.poll() is None and report.get("pane"):
        state=cli("pane","read",report["pane"],"--source","recent","--lines","16")
        report["last_screen"]=(state.stdout or state.stderr)[-2500:]
finally:
    if process and process.poll() is None:
        report["last_server_exit"]=stop(process)
    evidence.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({k:report.get(k) for k in ("accepted","error","root")}))
sys.exit(0 if report.get("accepted") else 1)
