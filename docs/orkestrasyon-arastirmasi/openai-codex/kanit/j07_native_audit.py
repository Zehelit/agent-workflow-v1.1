"""Validate native J07 receipts and compute usage by actor and response phase."""

import argparse
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from e00_audit import APP_FIELDS, audit_source, load, sums
from e00_live import save


def audit(root):
    manifest = load(root / "manifest.json")
    output = {"environment": manifest, "arms": {}}
    baseline = None
    for arm in manifest["arms"]:
        directory = root / arm
        receipt = load(directory / "receipt.json")
        assert receipt["arm"] == arm
        if baseline is None:
            baseline = receipt["initial_sha256"]
        assert baseline == receipt["initial_sha256"]
        root_turn = receipt["turn_id"]
        app = load(directory / "app-events.json")
        sources, rows, markers = {}, [], []
        for role in receipt["sources"]:
            source = audit_source(directory, {"agent_path": role["agent_path"], "thread_id": role["thread_id"],
                                              "file": role["rollout"]}, root_turn)
            path = source["agent_path"]
            assert path not in sources
            source["calls"] = role["calls"]
            markers.extend({"agent": path, "call_id": call["call_id"]} for call in role["calls"] if call["has_milestone"])
            source_totals = source["usage"]
            ticks = [r["usage"]["total"] for r in app if r["thread_id"] == source["thread_id"] and r.get("usage")]
            if source_totals:
                assert ticks and all(ticks[-1][v] == source_totals[k] for k, v in APP_FIELDS.items()), path
            sources[path] = source
            rows.extend(source["responses"])
        assert len(rows) == len({r["response_id"] for r in rows})
        for role, source in sources.items():
            phases = defaultdict(list)
            for row in source["responses"]:
                phases[row["phase"]].append(row)
            source["phases"] = {name: {"response_count": len(items), "usage": sums(items)} for name, items in phases.items()}
        received = {e["agentPath"] for e in receipt["activities"] if e["kind"] == "started"}
        assert received == set(sources) - {"/root"}, receipt["activities"]
        expected = set() if arm == "solo" else {"/root/validation", "/root/pricing"}
        overlap = None
        if received == expected and expected:
            spans = [next(iter(sources[name]["turns"].values())) for name in expected]
            of = datetime.fromisoformat
            overlap = max(0.0, round((min(of(s["end"]) for s in spans) - max(of(s["started_at"]) for s in spans)).total_seconds(), 3))
        acceptance = receipt.get("acceptance") or {}
        output["arms"][arm] = {**receipt, "sources": sources, "recorded_usage": sums(rows), "responses": len(rows),
                               "expected_workers_observed": received == expected, "child_first_turn_overlap_seconds": overlap,
                               "marker_calls": markers}
        print(arm, receipt["status"], "accepted", acceptance.get("passed"), "responses", len(rows), "overlap", overlap)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    save(args.out, audit(args.work))
