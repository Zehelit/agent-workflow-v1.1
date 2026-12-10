"""Rebuild E00 per-response measurements from sanitized native records."""

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path

from e00_live import EFFORT, MODEL, save, verify


FIELDS = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens",
          "reasoning_output_tokens", "total_tokens")
APP_FIELDS = {"input_tokens": "inputTokens", "cached_input_tokens": "cachedInputTokens",
              "output_tokens": "outputTokens", "reasoning_output_tokens": "reasoningOutputTokens",
              "total_tokens": "totalTokens"}
PHASES = {"spawn_agent": "dispatch", "wait_agent": "wait_request", "send_message": "mid_message",
          "followup_task": "followup_dispatch", "interrupt_agent": "cancel_dispatch"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sums(responses):
    if not responses:
        return None
    totals = {field: sum(row["usage"][field] for row in responses) for field in FIELDS}
    totals["uncached_input_tokens"] = totals["input_tokens"] - totals["cached_input_tokens"]
    totals["uncached_input_plus_output"] = totals["uncached_input_tokens"] + totals["output_tokens"]
    return totals


def validate_usage(usage):
    assert all(type(usage[k]) is int and usage[k] >= 0 for k in FIELDS), usage
    assert usage["input_tokens"] + usage["output_tokens"] == usage["total_tokens"], usage
    assert usage["cached_input_tokens"] <= usage["input_tokens"], usage
    assert usage["cache_write_input_tokens"] <= usage["input_tokens"], usage
    assert usage["reasoning_output_tokens"] <= usage["output_tokens"], usage


def audit_source(directory, source, root_turn):
    rows = load(directory / source["file"])
    agent = source["agent_path"]
    thread = source["thread_id"]
    meta = [row["payload"] for row in rows if row["type"] == "session_meta"]
    assert len(meta) == 1 and meta[0]["id"] == thread and meta[0]["model_provider"] == "openai", source
    turns, settings, responses, duplicates, tools = {}, {}, {}, 0, []
    current = None
    markers = []
    counters = []
    for row in rows:
        kind, p, stamp = row["type"], row["payload"], row["timestamp"]
        name = p.get("type")
        if kind == "event_msg" and name == "task_started" and p.get("root_turn_id") == root_turn:
            current = p["turn_id"]
            turns[current] = {"started_at": stamp}
            markers = []
        elif kind == "turn_context" and p.get("turn_id") in turns:
            settings[p["turn_id"]] = (p["model"], p["effort"])
        elif kind == "event_msg" and name in {"task_complete", "turn_aborted"} and p.get("turn_id") in turns:
            turns[p["turn_id"]].update(end=stamp, status=name)
            current = None
        elif kind == "response_item" and current is not None:
            if name in {"function_call", "custom_tool_call"}:
                tools.append({"name": p["name"], "line": row["line"], "turn_id": current})
                markers.append(PHASES.get(p["name"], "other_tool"))
            elif name == "message" and p.get("role") == "assistant" and p.get("phase") == "final_answer":
                markers.append("answer" if agent == "/root" else "child_delivery")
        elif kind == "token_usage_record" and p.get("root_turn_id") == root_turn:
            rid, usage = p["response_id"], p["usage"]
            validate_usage(usage)
            assert p["thread_id"] == thread and p["turn_id"] in turns, (source, p)
            if rid in responses:
                original = responses[rid]
                assert (p["turn_id"], usage) == (original["turn_id"], original["usage"]), rid
                duplicates += 1
                continue
            unique = set(markers)
            phase = unique.pop() if len(unique) == 1 else ("mixed" if unique else "unattributed")
            first = next(iter(turns))
            if phase == "child_delivery" and p["turn_id"] != first:
                phase = "child_followup_delivery"
            if phase == "answer" and agent == "/root" and any(t["name"] == "spawn_agent" for t in tools):
                phase = "integration_answer"
            responses[rid] = {"response_id": rid, "thread_id": thread, "turn_id": p["turn_id"], "root_turn_id": root_turn,
                              "timestamp": stamp, "line": row["line"], "phase": phase, "usage": usage}
            markers = []
        elif kind == "event_msg" and name == "token_count" and p.get("info", {}).get("total_token_usage"):
            counters.append(p["info"]["total_token_usage"])
    assert turns and set(settings) == set(turns), (source, turns, settings)
    assert all(setting == (MODEL, EFFORT) for setting in settings.values()), settings
    assert all("status" in turn for turn in turns.values()), turns
    res = list(responses.values())
    total = sums(res)
    if total:
        assert counters and all(counters[-1][k] == total[k] for k in FIELDS), (source, total, counters[-1:])
    else:
        assert all(t["status"] == "turn_aborted" for t in turns.values()), (source, turns)
    for turn_id, turn in turns.items():
        scoped = [row for row in res if row["turn_id"] == turn_id]
        turn.update(model=settings[turn_id][0], effort=settings[turn_id][1], responses=len(scoped), usage=sums(scoped))
    return {**source, "turns": turns, "tools": tools, "response_count": len(res), "duplicates": duplicates,
            "rollout_token_count_matched": bool(total), "usage": total, "responses": res}


def audit(root, arm):
    directory = root / arm
    result = load(directory / "result.json")
    assert result["status"] == "completed" and result["oracle_passed"] and verify(result["answer"], arm), result
    sources = {s["agent_path"]: audit_source(directory, s, result["root_turn_id"]) for s in result["sources"]}
    root_source = sources["/root"]
    assert root_source["thread_id"] == result["thread_id"] and set(root_source["turns"]) == {result["root_turn_id"]}
    assert set(sources) == ({"/root"} if arm == "solo" else {"/root", "/root/validation", "/root/pricing"})
    assert len(sources) - 1 == sum(a["kind"] == "started" for a in result["activities"]), result["activities"]
    all_rows = [row for source in sources.values() for row in source["responses"]]
    assert len(all_rows) == len({row["response_id"] for row in all_rows}), "response ID reused between threads"
    phases = Counter(row["phase"] for row in all_rows)
    observed = load(directory / "app-events.json")
    for source in sources.values():
        totals = source["usage"]
        ticks = [row["usage"]["total"] for row in observed if row["thread_id"] == source["thread_id"] and row.get("usage")]
        if totals:
            assert ticks and all(ticks[-1][v] == totals[k] for k, v in APP_FIELDS.items()), (source["agent_path"], ticks[-1:])
        else:
            assert not ticks, source["agent_path"]
        source["app_server_total_matched"] = bool(totals)
    if arm == "solo":
        assert phases == {"answer": 1}, phases
    else:
        validation = sources["/root/validation"]
        pricing = sources["/root/pricing"]
        v_start = next(iter(validation["turns"].values()))
        p_start = next(iter(pricing["turns"].values()))
        overlap = (min(datetime.fromisoformat(v_start["end"]), datetime.fromisoformat(p_start["end"]))
                   - max(datetime.fromisoformat(v_start["started_at"]), datetime.fromisoformat(p_start["started_at"]))).total_seconds()
        assert overlap > 0, overlap
        result["first_child_turn_overlap_seconds"] = round(overlap, 3)
        assert phases["dispatch"] == 2 and phases["integration_answer"] == 1, phases
        if arm == "team":
            marker = [t for t in validation["tools"] if t["name"] == "send_message"]
            assert len(marker) == 1 and list(t["responses"] for t in validation["turns"].values()) == [2, 1]
            assert all(t["status"] == "task_complete" for t in validation["turns"].values())
            assert phases["followup_dispatch"] == phases["mid_message"] == phases["child_followup_delivery"] == 1
            assert pricing["response_count"] == 1 and p_start["status"] == "task_complete"
        else:
            assert phases["cancel_dispatch"] == 1 and v_start["status"] == "task_complete"
            assert p_start["status"] == "turn_aborted" and pricing["usage"] is None
            assert any(a["kind"] == "interrupted" and a["agentPath"] == "/root/pricing" for a in result["activities"])
    totals_by_phase = {phase: {"responses": count, "usage": sums([row for row in all_rows if row["phase"] == phase])}
                       for phase, count in sorted(phases.items())}
    return {**result, "sources": sources, "response_count": len(all_rows), "totals_from_recorded_responses": sums(all_rows),
            "missing_usage_threads": [s["agent_path"] for s in sources.values() if s["usage"] is None],
            "phases": totals_by_phase}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--arm", choices=("solo", "team", "cancel"), action="append")
    args = parser.parse_args()
    root = args.evidence
    results = {"environment": load(root / "manifest.json"),
              "arms": {arm: audit(root, arm) for arm in args.arm or ("solo", "team", "cancel")}}
    save(args.out, results)
    for arm, result in results["arms"].items():
        print(arm, result["response_count"], result["totals_from_recorded_responses"], result["missing_usage_threads"])


if __name__ == "__main__":
    main()
