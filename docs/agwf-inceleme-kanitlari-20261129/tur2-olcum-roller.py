"""Round-two regression observations against one immutable installed AGWF release.

Run with python -X utf8 -B tur2-olcum-roller.py. UTF-8 JSON goes to stdout.
Inputs and all generated native-like records live only in a TemporaryDirectory.
"""
import hashlib
import json
import os
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path


PIN = "59b2ef20b460992b412ba6c06257feb5624a0ec8db0806ec1d11db47a4bcbc25"
PACKAGE = Path.home() / ".codex/workflow-releases/agent-workflow-v1-1/packages" / PIN / "agent-workflow-v1-1"
MANIFEST = PACKAGE / "manifest.json"
PHASES = ("implementation", "repair", "independent_review", "external_wait", "closure")
INDEX = {"input_tokens": 8, "cached_input_tokens": 2, "cache_write_input_tokens": 0,
         "output_tokens": 3, "reasoning_output_tokens": 1, "total_tokens": 11}
RESULTS = []


def check(name, kind, expected, observed, lines):
    RESULTS.append(dict(case=name, classification=kind, expected_observed_behavior=expected,
                        actual=observed, matched=expected == observed, source=lines))


def dump(path, item):
    path.write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")


def at(second):
    return f"2026-01-01T00:00:{second:02d}Z"


def item(kind, second, payload):
    return dict(type=kind, timestamp=at(second), payload=payload)


def response(rid, second, usage=None, cumulative=None):
    return item("token_usage_record", second, dict(thread_id="main", session_id="main",
                turn_id="turn", response_id=rid, usage=INDEX if usage is None else usage,
                thread_token_usage=INDEX if cumulative is None else cumulative))


def source(path, identifier, ranges):
    raw = path.read_bytes()
    return dict(source_id=identifier, task_id="task", agent_path="/root", thread_id="main",
                session_id="main", ranges=ranges, path=str(path), prefix_bytes=len(raw),
                sha256=hashlib.sha256(raw).hexdigest(), main_client_selected=True,
                requested_model=None, requested_effort=None)


def phase(kind, source_id, start, end):
    return dict(phase=kind, task_id="task", source_id=source_id, authority="fixture",
                start=at(start) if start is not None else None, end=at(end) if end is not None else None)


def cli(file, *args):
    return subprocess.run([sys.executable, "-X", "utf8", "-B", str(file), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8", timeout=30, check=False,
                          env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})


def source_file(folder, name, rows):
    path = folder / f"{name}.jsonl"
    data = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode("utf-8")
    path.write_bytes(data)
    return path


def telemetry(folder):
    tool = PACKAGE / "tools/extract-usage.py"
    api = runpy.run_path(str(tool))
    header = item("session_meta", 0, {"id": "main", "session_id": "main"})
    ctx = item("turn_context", 1, dict(turn_id="turn", model="observed", effort="medium"))
    call = item("response_item", 2, dict(type="function_call", call_id="c"))
    out = item("response_item", 6, dict(type="function_call_output", call_id="c", output="ç"))
    rows = [header, ctx, call, response("r1", 3), response("r1", 4), out]
    path = source_file(folder, "base", rows)
    cfg = source(path, "src", [[1, len(rows)]])
    phases = [phase(k, "src", ix, ix + 10) for ix, k in enumerate(PHASES)]
    run = dict(run_id="A", sources=[cfg], phases=phases, coverage_gaps=[])
    manifest = dict(runs=[run], checks=[], evidence_pins=[], comparison_pairs=[])
    input_path, output = folder / "input.json", folder / "report.json"
    dump(input_path, manifest)
    invoke = lambda: cli(tool, "--manifest", input_path, "--output", output)
    first = invoke()
    first_report = output.read_bytes()
    report = json.loads(first_report)
    real = report["runs"][0]
    src = real["sources"][0]
    check("ordinary CLI publication", "positive_control",
          [0, True, True, True], [first.returncode,
          json.loads(first.stdout)["sha256"] == hashlib.sha256(first_report).hexdigest(),
          src["pin"]["sha256"] == cfg["sha256"], real["coverage_complete"]], "extract-usage.py:157-171,575-643")
    check("dedup and non-additive subsets", "positive_control",
          [1, 11, 6, 2, "r1", 14.0, 14.0], [real["response_count"], real["totals"]["total_tokens"],
          real["totals"]["cache_excluded_input_tokens"], real["tool_output_utf8_representation_bytes"],
          src["tool_outputs"][0]["response_id"], real["phases"]["observed_wall_union_seconds"],
          real["phases"]["observed_agent_interval_seconds_sum"]], "extract-usage.py:93-111,178-183,244-278,309-324,361-402")
    check("observed settings and economic limits", "explicit_limit",
          ["observed", None, None, None, None, False], [src["responses"][0]["observed"]["model"],
          src["responses"][0]["observed"]["effective_model"], real["cost"]["amount"], real["cache_miss_cause"],
          real["phases"]["agent_active_seconds_sum"], report["independent_acceptance"]], "measurement.md:40-80")
    repeated = invoke()
    check("fresh output required", "positive_control", [2, True],
          [repeated.returncode, output.read_bytes() == first_report], "extract-usage.py:619-642")

    def read_case(name, events, ranges=None, phase_list=None, gaps=None):
        file = source_file(folder, name, events)
        s = source(file, "src", ranges or [[1, len(events)]])
        config = dict(run, sources=[s], phases=phases if phase_list is None else phase_list, coverage_gaps=gaps or [])
        return api["extract"](dict(manifest, runs=[config]))["runs"][0]

    bad = read_case("chronology", [header, response("repeat", 1), response("repeat", 5), response("next", 4)])
    check("duplicate advances chronology watermark", "positive_control", [None, ["response_chronology_nonmonotonic"]],
          [bad["response_count"], bad["reasons"]], "extract-usage.py:247-268")
    gap = read_case("gap", rows, ranges=[[1, 2], [4, 6]])
    check("discontinuous scope", "explicit_limit", [None, True, None],
          [gap["totals"]["total_tokens"], "range_gaps_unmeasured" in gap["reasons"],
           gap["phases"]["complete_wall_union_seconds"]], "extract-usage.py:210-214,432-440")
    incomplete = read_case("phase-gap", rows, phase_list=[phase("implementation", "src", 1, None)],
                           gaps=["closure_missing"])
    check("incomplete lifecycle keeps bounded tokens", "positive_control", [11, 2, False, None, None],
          [incomplete["totals"]["total_tokens"], incomplete["tool_output_utf8_representation_bytes"],
           incomplete["coverage_complete"], incomplete["phases"]["observed_wall_union_seconds"],
           incomplete["phases"]["complete_wall_union_seconds"]], "measurement.md:66-80")
    no_tools = read_case("plain-answer", [header, response("r", 1)])
    check("text-only response has unknown tool coverage", "explicit_limit", [11, None, False, ["tool_outputs_missing"]],
          [no_tools["totals"]["total_tokens"], no_tools["tool_output_utf8_representation_bytes"],
           no_tools["coverage_complete"], no_tools["sources"][0]["tool_reasons"]], "extract-usage.py:355-357,426-435")
    bad_math = read_case("invalid-total", [header, response("r", 1, dict(INDEX, total_tokens=99))])
    check("incorrect response total", "positive_control", [None, True], [bad_math["totals"]["total_tokens"],
          "usage_total_violation" in bad_math["reasons"]], "extract-usage.py:93-101")
    decreasing = read_case("cumulative", [header, response("a", 1, cumulative=dict(INDEX, input_tokens=18, total_tokens=21)),
                                           response("b", 2)])
    diag = next(d for d in decreasing["sources"][0]["cumulative_streams"] if d["stream"].startswith("token_usage_record"))
    check("cumulative reset isolated from per-response accounting", "positive_control", [22, True, None],
          [decreasing["totals"]["total_tokens"], "cumulative_reset_or_restart" in diag["reasons"], diag["delta"]],
          "extract-usage.py:328-348")
    changed = read_case("independent-record", [header, response("outside", 1),
        response("outside", 2, dict(INDEX, input_tokens=18, total_tokens=21)), response("selected", 3)], ranges=[[4, 4]])
    check("unselected conflict nulls independent selected count", "scope_contract_ambiguity",
          [["selected"], None, ["duplicate_response_scope_or_usage_conflict"]],
          [[r["response_id"] for r in changed["sources"][0]["responses"]], changed["totals"]["total_tokens"],
           changed["reasons"]], "extract-usage.py:255-269,349-355; measurement.md:26-33")
    file = source_file(folder, "split", [header, response("a", 1), response("b", 2)])
    two = [source(file, "partA", [[1, 2]]), source(file, "partB", [[3, 3]])]
    same = dict(run, sources=two, phases=[phase("implementation", s["source_id"], 0, 10) for s in two])
    paired = api["extract"](dict(manifest, runs=[same]))["runs"][0]
    check("one native agent represented by two sources", "calculation_defect", [22, 10, 20],
          [paired["totals"]["total_tokens"], paired["phases"]["observed_wall_union_seconds"],
           paired["phases"]["observed_agent_interval_seconds_sum"]], "extract-usage.py:391-401,405-431; measurement.md:66-77")
    null_check = dict(check_id="unknown", reason="fixture", passed=True, expected_response_count=None,
                      observed_response_count=None, expected_tool_output_bytes=None, observed_tool_output_bytes=None)
    public = api["extract"](dict(manifest, runs=[dict(run, sources=[dict(cfg, requested_model="manifest-model",
        requested_effort="medium")])], checks=[null_check], evidence_pins=[dict(real["sources"][0]["pin"], source_id="external")]))
    r = public["runs"][0]
    check("unassigned main settings can be populated", "contract_defect", ["manifest-model", "medium", True],
          [r["sources"][0]["requested"][k] for k in ("model", "effort", "main_client_selected")],
          "extract-usage.py:195-199,349-354,503-505; measurement.md:56-60")
    check("both missing observations compare equal", "contract_defect", [True, 1],
          [public["checks"][0]["passed"], r["response_count"]], "extract-usage.py:571-572,587-589")
    check("top-level evidence pin has independent origin", "unverified_metadata", ["external", "src"],
          [public["evidence_pins"][0]["source_id"], r["sources"][0]["pin"]["source_id"]], "extract-usage.py:587-595")
    dump(input_path, dict(manifest, comparison_pairs=[["A"]]))
    mismatch = invoke()
    check("malformed comparison CLI error format", "contract_defect", [1, True, False],
          [mismatch.returncode, "ValueError" in mismatch.stderr, bool(mismatch.stdout.strip())], "extract-usage.py:583-586,640-643")

    other = dict(run, run_id="B", sources=[source(file, "src", [[1, 3]])], phases=[phase(k, "src", 0, 1) for k in PHASES])
    comparison = api["extract"](dict(manifest, runs=[run, other], comparison_pairs=[["A", "B"]]))["comparisons"][0]
    check("bounded speed and token changes without economic acceptance", "explicit_limit", [-13, 11, True, None, False],
          [comparison[k] for k in ("observed_wall_union_seconds_change", "raw_total_tokens_change",
           "faster_but_more_raw_tokens", "faster_but_more_costly", "economic_acceptance")], "extract-usage.py:445-455")


def roles_and_context(folder):
    mod = runpy.run_path(str(PACKAGE / "tools/render-active-run.py"))
    engine = mod["workflow"].Workflow(folder, folder)
    candidate = cli(PACKAGE / "scripts/candidate.py", "--manifest", MANIFEST, "--manifest-sha256", PIN,
                    "--version", "1.1", "--project", folder, "--run-id", "isolated", "workflow", "validate")
    outcome = json.loads(candidate.stdout)
    target = folder / ".agent-workflow-v1-1/runs/isolated"
    defaults = {"architect": "xhigh", "coordinator": "xhigh", "verifier": "xhigh",
                "researcher": "medium", "implementer": "medium", "limit_watcher": "medium"}
    expected = {name: dict(model="gpt-6.1-terra" if name == "limit_watcher" else "gpt-6.2-sol",
                          reasoning_effort=e) for name, e in defaults.items()}
    check("pinned candidate created disposable namespace", "positive_control", [0, True, PIN],
          [candidate.returncode, Path(outcome["state_base"]) == target, outcome["manifest_sha256"]],
          "candidate.py:90-99,151-158,739-743")
    check("candidate default model and effort matrix", "positive_control", expected, outcome["roles"], "roles/*.toml:3-9; SKILL.md:59-61")
    efforts = ("none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra")
    overrides = {}
    for role in defaults:
        overrides[role] = {}
        for effort in efforts:
            try:
                overrides[role][effort] = engine.settings(role, effort)["reasoning_effort"]
            except mod["workflow"].Error:
                overrides[role][effort] = "refused"
    wanted = {role: {effort: effort if (effort == "medium" or role != "limit_watcher" and effort in
              ("high", "xhigh", "max", "ultra")) else "refused" for effort in efforts} for role in defaults}
    check("explicit effort matrix for six roles (48 combinations)", "configured_policy", wanted, overrides,
          "workflow.py:1906-1920; private/limit-watcher/role.json:4-13")
    state = dict(schema_version=2, status="inactive", tasks={})
    dump(target / "state.json", state)
    refs = folder / "refs.json"
    dump(refs, [])
    def render():
        return cli(PACKAGE / "tools/render-active-run.py", "--project", folder, "--codex-home", folder,
                   "--references", refs, "--as-of", 123)
    result = render()
    failure = json.loads(result.stdout)
    check("standalone renderer with candidate layout only", "integration_defect", [2, "CONTEXT_IO", True, False],
          [result.returncode, failure.get("code"), (target / "state.json").is_file(), engine.path.is_file()],
          "render-active-run.py:16-33; workflow.py:887-899; candidate.py:96")
    dump(engine.path, dict(state, objective="legacy-root-state"))
    rendered = render()
    view = json.loads(rendered.stdout)
    check("renderer with both namespaces present", "integration_defect", [1, "legacy-root-state", False],
          [rendered.returncode, view.get("objective"), view.get("dispatch_authorized")], "render-active-run.py:16-35")
    explicit = mod["workflow"].Workflow(folder, folder, state_base=target)
    correct = explicit.render_context(state, [], 123)
    check("direct renderer with correct state binding", "positive_control", [None, False, True],
          [correct["objective"], correct["dispatch_authorized"], "RUN_NOT_ACTIVE" in {b["code"] for b in correct["blockers"]}],
          "workflow.py:1010-1048,1095-1103")


def main():
    manifest_hash = hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
    if manifest_hash != PIN:
        raise RuntimeError("Unexpected installed manifest")
    listed = json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]
    if any(hashlib.sha256((PACKAGE / name).read_bytes()).hexdigest() != digest for name, digest in listed.items()):
        raise RuntimeError("Installed manifest payload mismatch")
    with tempfile.TemporaryDirectory(prefix="agwf-measurement-review-") as scratch:
        temporary = Path(scratch)
        telemetry(temporary)
        roles_and_context(temporary)
    print(json.dumps(dict(manifest_sha256=manifest_hash, verified_manifest_files=len(listed),
        fixture_deleted=not temporary.exists(), source="installed release and synthetic fixtures only",
        meaning_of_matched="Test expectation matches observed behavior, including documented defects.",
        cases=RESULTS), ensure_ascii=False, indent=2))
    return int(any(not result["matched"] for result in RESULTS))


if __name__ == "__main__":
    sys.exit(main())
