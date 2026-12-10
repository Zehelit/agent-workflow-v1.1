import json
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
from uuid import uuid4

common, source, binary, fixtures, evidence = map(Path,sys.argv[1:6])
extra = sys.argv[6:]
sys.path.insert(0,str(common))
from native_fixture import Provider

class RerunFixture(Provider):
    def respond(self, request, headers):
        text=json.dumps(request.get("input",[]))
        items=request.get("input",[])
        user=json.dumps([i for i in items if i.get("role")=="user"])
        tools=[]
        for tool in request.get("tools",[]):
            if tool.get("type")=="function":
                tools.append((None,tool.get("name","")))
            else:
                tools.extend((tool.get("name"), member.get("name","")) for member in tool.get("tools",[]))
        deferred=[]
        for item in items:
            if item.get("type") != "additional_tools":
                continue
            for tool in item.get("tools",[]):
                members=tool.get("tools",[])
                deferred.append({"name":tool.get("name"),"members":[m.get("name") for m in members]})
                if members:
                    tools.extend((tool.get("name"), member.get("name","")) for member in members)
                else:
                    tools.append((None,tool.get("name","")))
        role = "parent" if "RRN-AUDIT-PARENT" in user else "validation" if "RRN-CHILD-VALIDATION" in user else "pricing" if "RRN-CHILD-PRICING" in user else "other"
        data={"actor":role,"effort":request.get("reasoning",{}).get("effort"),"model":request.get("model"),"delegate_tool":[t for t in tools if "delegate_tasks" in t[1]],"deferred":deferred}
        rid="resp_"+uuid4().hex
        if role=="parent":
            tool_results=[i for i in items if i.get("type")=="function_call_output"]
            if not tool_results and data["delegate_tool"]:
                callargs={"tasks":[{"title":"Validation","task":"RRN-CHILD-VALIDATION. Count strictly positive values and return only the integer."},
                                   {"title":"Pricing","task":"RRN-CHILD-PRICING. Compute 4*4+7*7 and return only the integer."}]}
                namespace,name=data["delegate_tool"][0]
                item={"type":"function_call","call_id":"task_"+uuid4().hex,"name":name,"arguments":json.dumps(callargs)}
                if namespace:
                    item["namespace"]=namespace
            else:
                received=json.dumps(tool_results)
                data["received_worker_answers"]="65" in received and "2" in received
                reply='{"validation":2,"pricing":65,"total":67}' if data["received_worker_answers"] else "FIXTURE-DID-NOT-RECEIVE-ANSWERS"
                item={"type":"message","id":"msg_"+uuid4().hex,"role":"assistant","content":[{"type":"output_text","text":reply}]}
        else:
            reply={"validation":"2","pricing":"65"}.get(role,"UNEXPECTED-FIXTURE-REQUEST")
            item={"type":"message","id":"msg_"+uuid4().hex,"role":"assistant","content":[{"type":"output_text","text":reply}]}
        with self.lock:
            self.requests.append(data)
            print(json.dumps(data),flush=True)
        return [{"type":"response.created","response":{"id":rid}},
                {"type":"response.output_item.done","item":item},
                {"type":"response.completed","response":{"id":rid,"usage":{"input_tokens":19,"output_tokens":5,"total_tokens":24,
                  "input_tokens_details":{"cached_tokens":0},"output_tokens_details":{"reasoning_tokens":0}}}}]

root=Path(mkdtemp(prefix="rerun-native-loopback-"))
data=root/"data"
data.mkdir()
obs=root/"evidence"
obs.mkdir()
flags=["node","--disable-warning=ExperimentalWarning","--disable-warning=MODULE_TYPELESS_PACKAGE_JSON","--experimental-transform-types"]
with RerunFixture("standalone") as net:
    setup=subprocess.run([*flags,str(fixtures/"rerun_loopback_connection.mjs"),str(source),str(data),str(obs),str(net.port)],
                          check=True,timeout=25,capture_output=True,text=True,encoding="utf-8")
    try:
        run=subprocess.run([*flags,str(fixtures/"rerun_native_delegate.mjs"),str(source),str(data),str(binary),str(obs),*extra],
                           timeout=65,capture_output=True,text=True,encoding="utf-8",errors="replace")
        exit_code=run.returncode
        stdout,stderr=run.stdout,run.stderr
    except subprocess.TimeoutExpired as error:
        exit_code=124
        def decode(value):
            return value.decode("utf-8",errors="replace") if isinstance(value,bytes) else (value or "")
        stdout,stderr=decode(error.stdout),decode(error.stderr)
    audit={"fixture_directory":str(root),"exit":exit_code,"requests":net.requests,
           "output_tail":stdout[-1700:],"error_tail":stderr[-1800:]}
    result=obs/"live-result.json"
    if result.exists():
        audit["product_and_native"]=json.loads(result.read_text())
    evidence.write_text(json.dumps(audit,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"exit":exit_code,"requests":net.requests,"output_tail":audit["output_tail"],"error_tail":audit["error_tail"]}))
    sys.exit(exit_code)
