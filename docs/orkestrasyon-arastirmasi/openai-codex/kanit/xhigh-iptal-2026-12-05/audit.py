from datetime import datetime
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
rows = []
for arm in ("before-usage", "after-usage"):
    path = root / arm
    get = lambda name: json.loads((path / name).read_text(encoding="utf-8"))
    receipt, parent, child, events = [get(file) for file in ("receipt.json", "parent.json", "child.json", "app-events.json")]
    parent_ctx = [r["payload"] for r in parent if r["type"] == "turn_context"]
    worker_ctx = [r["payload"] for r in child if r["type"] == "turn_context"]
    native_usage = [r for r in child if r["type"] == "token_usage_record" and r["payload"]["thread_id"] == receipt["child"]]
    app_usage = [r for r in events if r["method"] == "thread/tokenUsage/updated" and r["thread_id"] == receipt["child"]]
    child_ends = [r for r in child if r["payload"].get("type") in ("turn_aborted", "task_complete")]
    child_starts = [r for r in child if r["payload"].get("type") == "task_started"]
    assert receipt["child_terminal"] == "interrupted" and receipt["parent_terminal"] == "completed"
    assert parent_ctx and all((r["model"], r["effort"]) == ("gpt-6.2-sol", "xhigh") for r in parent_ctx)
    assert len(child_starts) == len(child_ends) == 1 and child_ends[0]["payload"]["type"] == "turn_aborted"
    expected = 1 if arm == "after-usage" else 0
    assert len(native_usage) == len(app_usage) == expected
    if expected:
        assert len(worker_ctx) == 1 and (worker_ctx[0]["model"], worker_ctx[0]["effort"]) == ("gpt-6.2-sol", "xhigh")
        t = native_usage[0]["payload"]["usage"]
        a = app_usage[0]["usage"]["last"]
        assert (t["input_tokens"], t["output_tokens"], t["total_tokens"]) == (a["inputTokens"], a["outputTokens"], a["totalTokens"])
        assert receipt["trigger"]["method"] == "thread/tokenUsage/updated"
        assert receipt["trigger"]["at"] == app_usage[0]["received_at"]
        assert datetime.fromisoformat(app_usage[0]["received_at"]) <= datetime.fromisoformat(receipt["interrupt_requested_at"])
        terminal = next(r for r in events if r["method"] == "turn/completed" and r["thread_id"] == receipt["child"])
        assert events.index(app_usage[0]) < events.index(terminal)
    rows.append({
        "arm": arm, "worker_effective": worker_ctx[0] if worker_ctx else None,
        "worker_state": receipt["child_terminal"], "parent_state": receipt["parent_terminal"],
        "native_starts": len(child_starts), "native_ends": len(child_ends), "response_count": expected,
        "native_usage": native_usage[0]["payload"]["usage"] if native_usage else None,
        "app_usage": app_usage[0]["usage"]["last"] if app_usage else None,
        "native_start": child_starts[0]["timestamp"], "native_end": child_ends[0]["timestamp"],
        "interrupt_requested_at": receipt["interrupt_requested_at"],
    })
(root / "audit.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
print(json.dumps(rows))
