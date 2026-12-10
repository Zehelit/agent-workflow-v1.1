import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

provider_fixtures, engine, binary, script, evidence = map(Path,sys.argv[1:6])
auth_control = "--auth-control" in sys.argv[6:]
bridge_control = "--bridge-control" in sys.argv[6:]
stream_control = "--stream-control" in sys.argv[6:]
sys.path.insert(0,str(provider_fixtures))
from native_fixture import Provider

rows=[]
with Provider("standalone") as srv, TemporaryDirectory(prefix="rerun-sdk-effort-") as temp:
    arms = (("no-test-auth","xhigh"),("with-test-auth","xhigh")) if auth_control else (("inherited-xhigh","xhigh"),("explicit-high","high"))
    if bridge_control:
        arms = (("no-bridge","xhigh"),("with-bridge","xhigh"))
    if stream_control:
        arms = (("stream-no-bridge","xhigh"),("stream-with-bridge","xhigh"))
    for arm,expected in arms:
        root=Path(temp)/arm
        home=root/"codex"
        work=root/"work"
        home.mkdir(parents=True)
        work.mkdir()
        if arm == "with-test-auth":
            (home/"auth.json").write_text(json.dumps({"OPENAI_API_KEY":None,"tokens":{"id_token":"","access_token":"local-fixture-not-a-credential","refresh_token":"","account_id":None},"last_refresh":"2026-12-05T18:00:00Z"}),encoding="utf-8")
        (home/"config.toml").write_text(f"""model = "gpt-6.2-sol"
model_reasoning_effort = "xhigh"
model_provider = "fixture"
[model_providers.fixture]
name = "Loopback fixture"
base_url = "http://127.0.0.1:{srv.port}/v1"
wire_api = "responses"
env_key = "RERUN_LOOPBACK_KEY"
supports_websockets = false
request_max_retries = 0
stream_max_retries = 0
""",encoding="utf-8")
        start=len(srv.requests)
        try:
            call=subprocess.run(["node",str(script),str(engine),str(binary),str(home),str(work),arm],
                                stdin=subprocess.DEVNULL,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=22)
        except subprocess.TimeoutExpired:
            call=subprocess.CompletedProcess([],124,"","Test deadline expired")
        found=[{k:req.get(k) for k in ("model","reasoning")} for req in srv.requests[start:]]
        row={"arm":arm,"requested_effort":expected,"exit":call.returncode,"stdout":call.stdout[-950:],"stderr":call.stderr[-1600:],"provider_requests":found}
        rows.append(row)
        evidence.write_text(json.dumps(rows,indent=2)+"\n",encoding="utf-8")
        if not auth_control and not bridge_control and not stream_control:
            assert call.returncode==0 and '"text":"fixture answer"' in call.stdout, row
            assert found and all(req["model"]=="gpt-6.2-sol" and req["reasoning"]["effort"]==expected for req in found), row
print(json.dumps(rows))
