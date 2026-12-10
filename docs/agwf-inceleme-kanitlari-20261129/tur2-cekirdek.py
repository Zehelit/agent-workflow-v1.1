"""Reproduce the AGWF v1.1 core audit with: python -X utf8 -B tur2-cekirdek.py

Stdout is the JSON evidence. Every project, checkpoint and restore destination
is inside a TemporaryDirectory. Goal, inventory, usage and spawn observations
are declared fixture inputs. This does not call native collaboration or start
a watcher. CLI controls are limited to workflow validate/status and rendering.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


PIN = "59b2ef20b460992b412ba6c06257feb5624a0ec8db0806ec1d11db47a4bcbc25"
PACKAGE = (Path(os.environ["USERPROFILE"]) / ".codex/workflow-releases/agent-workflow-v1-1"
           / "packages" / PIN / "agent-workflow-v1-1")
MANIFEST = PACKAGE / "manifest.json"
sys.dont_write_bytecode = True


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(condition, label):
    if not condition:
        raise AssertionError(label)


check(sha(MANIFEST) == PIN, "wrong installed manifest")
declared = json.loads(MANIFEST.read_bytes())["files"]
for name, expected in declared.items():
    check(sha(PACKAGE / name) == expected, "wrong package bytes: " + name)
sys.path.insert(0, str(PACKAGE / "scripts"))
import workflow as w
from coordination import Coordination


def refused(call, fragment):
    try:
        call()
    except w.Error as error:
        check(fragment in str(error), f"unexpected refusal: {error}")
        return {"code": error.code, "message": str(error)}
    raise AssertionError("expected refusal: " + fragment)


def sample(when, used):
    return {"observed_at": when, "rateLimits": {
        "primary": {"windowDurationMins": 300, "usedPercent": used, "resetsAt": when // 3600 * 3600 + 36000},
        "secondary": {"windowDurationMins": 10080, "usedPercent": 10, "resetsAt": when // 3600 * 3600 + 604800}}}


class Fixture:
    def __init__(self, temporary, name):
        self.project = temporary / name
        self.project.mkdir()
        self.now = 1_800_000_000
        self.base = self.project / ".agent-workflow-v1-1/runs" / name
        self.engine = w.Workflow(self.project, PACKAGE, lambda: self.now, state_base=self.base, run_id=name)
        self.run = self.engine.execute
        self.sessions = {}
        self.goal = {"goal_id": "fixture-goal", "thread_id": "fixture-thread", "objective": name,
                     "goal_created_at": self.now - 10, "observed_at": self.now}
        self.run("bind-active-goal", {
            "objective": name,
            "models": {"gpt-6.2-sol": ["medium", "high", "xhigh", "max", "ultra"],
                       "gpt-6.2-astra": ["medium", "high", "xhigh", "max", "ultra"]},
            "slot_limit": 5, "inventory": [], "observed_at": self.now,
            "native_binding": {**self.goal, "run_id": name, "binding_id": "fixture-binding",
                               "scope": {"kind": "objective", "id": "fixture-scope", "objective": name}},
            "app_goal_observation": {**self.goal, "source_kind": "get_goal", "source_id": "fixture-initial",
                                     "status": "active"},
            "interpretation": "Synthetic core test", "procedural_check": "Disposable fixture only"})
        self.run("usage", sample(self.now, 10))
        self.observe()

    def observe(self, at=None):
        receipt = {"agents": [{"agent_name": name, "agent_status": status} for name, status in self.sessions.items()]}
        return self.run("inventory", {
            "inventory": w.native_inventory(receipt), "observed_at": self.now if at is None else at,
            "observation": {"source_kind": "collaboration.list_agents", "source_id": "fixture-inventory",
                            "receipt": receipt}})

    def task(self, key, **kwargs):
        return self.run("task", dict(id=key, role="implementer", objective="Fixture " + key,
                                     criteria=["Inspect fixture output"], revision="r1") | kwargs)

    def launch(self, key, check_duplicate=False):
        prepared = self.run("prepare", {"id": key})
        start = {"id": key, "intent_id": prepared["intent_id"]}
        dispatched = self.run("dispatch-start", start)
        check(dispatched["state"] == "uncertain", "missing pending native boundary")
        duplicate = refused(lambda: self.run("dispatch-start", start), "reconcile uncertain") if check_duplicate else None
        session_id = "fixture/" + key
        self.sessions[session_id] = "running"
        self.observe()
        result = Coordination(self.engine).receipt("receipt_" + key, key, dispatched["arguments"],
                                                   session_id, {"agent_id": session_id},
                                                   "Synthetic native-result fixture")
        check(result["blocker"] is None, str(result["blocker"]))
        return duplicate

    def done(self, key):
        self.sessions["fixture/" + key] = {"completed": "Synthetic fixture final"}
        self.observe()

    def state(self):
        return w.read_json(self.engine.path)

    def snapshot(self):
        result = self.run("snapshot", {"writers_quiescent": True, "next_action": "Inspect fixture outputs"})
        check(result["restore_verified"] is True, "snapshot rehearsal")
        return self.base / "checkpoints" / result["checkpoint"]["id"]


def lifecycle(tmp):
    f = Fixture(tmp, "lifecycle")
    f.task("author", writes=["artifact.txt"], independent_review=True)
    duplicate = f.launch("author", check_duplicate=True)
    accepted = {"id": "author", "accepted": True, "evidence": "Fixture author result"}
    still_running = refused(lambda: f.run("finish", accepted), "writer still running")
    artifact = f.project / "artifact.txt"
    artifact.write_text("author wrote this", encoding="utf-8")
    f.done("author")
    after_done = f.run("status", {})["task_observations"]["tasks"]["author"]
    check(after_done["execution"]["state"] == "done" and after_done["acceptance"]["state"] == "pending"
          and after_done["write_ownership"] == "retained", "quiescence incorrectly granted acceptance")
    missing_review = refused(lambda: f.run("finish", accepted), "independent accepted review")
    f.task("reviewer", role="verifier", review_targets=[{"producer_id": "author", "revision": "r1"}])
    f.launch("reviewer")
    f.done("reviewer")
    f.run("finish", {"id": "reviewer", "accepted": True, "evidence": "Fixture independent review"})
    f.run("finish", accepted | {"review_task": "reviewer"})
    final_author = f.run("status", {})["task_observations"]["tasks"]["author"]
    check(final_author["acceptance"]["independent"] and final_author["write_ownership"] == "released",
          "independent review control")
    checkpoint = f.snapshot()
    restored = tmp / "lifecycle-restore"
    f.run("restore", {"destination": str(restored)})
    output_matches = sha(artifact) == sha(restored / "files/artifact.txt")
    check(output_matches, "restored file changed")
    f.run("compact", {})
    archive_tasks = sorted(w.read_json(checkpoint / "state.json")["tasks"])
    check(archive_tasks == ["author", "reviewer"] and f.state()["tasks"] == {}, "current archive control")
    complete = f.run("complete", {})
    check(complete["status"] == "complete", "normal closure")
    return {"evidence": "observed normal core lifecycle with synthetic external observations",
            "uncertain_duplicate_refused": duplicate, "finish_during_execution_refused": still_running,
            "done_before_review": [after_done["execution"]["state"], after_done["acceptance"]["state"],
                                   after_done["write_ownership"]],
            "missing_review_refused": missing_review, "distinct_session_review": final_author["acceptance"],
            "restored_bytes_match": output_matches, "current_checkpoint_tasks": archive_tasks,
            "closed": complete["status"]}


def late_archive(tmp, operation):
    f = Fixture(tmp, "late_" + operation)
    checkpoint = f.snapshot()
    f.task("late", writes=["late.txt"])
    f.launch("late")
    (f.project / "late.txt").write_text("after the checkpoint", encoding="utf-8")
    f.done("late")
    f.run("finish", {"id": "late", "accepted": True, "evidence": "Result after previous checkpoint"})
    before = sorted(f.state()["tasks"])
    result = f.run(operation, {})
    archived = sorted(w.read_json(checkpoint / "state.json")["tasks"])
    archived_files = sorted(w.read_json(checkpoint / "manifest.json")["files"])
    current = sorted(f.state()["tasks"])
    check(before == ["late"] and not archived and not archived_files, "wrong late fixture")
    check(current == ([] if operation == "compact" else ["late"]), "unexpected current tasks")
    check(result["status"] == ("active" if operation == "compact" else "complete"), "wrong terminal outcome")
    return {"evidence": "observed old checkpoint accepted by " + operation,
            "before_tasks": before, "after_tasks": current, "archive_tasks": archived,
            "archive_files": archived_files, "later_file_still_on_disk": (f.project / "late.txt").is_file(),
            "status": result["status"], "scope": "Core state and this checkpoint; other journals can retain evidence."}


def restore_drift(tmp):
    f = Fixture(tmp, "drift")
    live = f.project / "saved.txt"
    live.write_text("checkpoint bytes", encoding="utf-8")
    snap = f.run("snapshot", {"writers_quiescent": True, "next_action": "Inspect", "files": [live.name]})
    copied = f.base / "checkpoints" / snap["checkpoint"]["id"] / "files" / live.name
    saved = sha(copied)
    live.write_text("ordinary later edit", encoding="utf-8")
    changed_current_refusal = refused(lambda: f.run("complete", {}), "project changed after checkpoint")
    positive = tmp / "regular-change-restore"
    f.run("restore", {"destination": str(positive)})
    check(sha(positive / "files" / live.name) == saved, "regular-file restore")
    live.rename(f.project / "ordinary-edit.txt")
    live.mkdir()
    negative = tmp / "directory-change-restore"
    failure = refused(lambda: f.run("restore", {"destination": str(negative)}), "not directories")
    check(sha(copied) == saved and not negative.exists(), "unexpected restore effects")
    return {"evidence": "reproduced file-to-directory difference", "regular_edit_restore": True,
            "closure_refused_changed_file_already_in_checkpoint": changed_current_refusal,
            "directory_replacement_refusal": failure, "checkpoint_bytes_still_match": True,
            "new_destination_created_on_refusal": False}


def chronological(tmp):
    f = Fixture(tmp, "chronology")
    f.now += 20
    latest = f.run("usage", sample(f.now, 12))
    previous = f.run("usage", sample(f.now - 10, 11))
    check(latest["at"] > previous["at"] and previous["at"] == f.state()["usage"]["at"]
          and latest["estimated_seconds_to_threshold"] is not None
          and previous["estimated_seconds_to_threshold"] is None, "usage ordering")
    f.sessions["fixture/test"] = "idle"
    f.observe()
    f.sessions["fixture/test"] = "running"
    f.observe(f.now - 10)
    inventory = f.state()["inventory"]
    check(inventory["at"] == f.now - 10 and inventory["items"][0]["status"] == "running", "inventory ordering")
    stale = refused(lambda: f.observe(f.now - 61), "fresh observed inventory")
    return {"evidence": "older observations within TTL replaced newer ones",
            "usage_at_before_after": [latest["at"], previous["at"]],
            "horizon_seconds_before_after": [latest["estimated_seconds_to_threshold"],
                                             previous["estimated_seconds_to_threshold"]],
            "inventory_at_before_after": [f.now, inventory["at"]], "status_before_after": ["idle", "running"],
            "outside_inventory_ttl": stale, "scope": "Core observations; watcher was not started."}


def run_cli(*args):
    return subprocess.run([sys.executable, "-X", "utf8", "-B", *map(str, args)], capture_output=True,
                          encoding="utf-8", timeout=30, check=False)


def context_and_status(tmp):
    f = Fixture(tmp, "context")
    manifest = f.project / "references.json"
    manifest.write_text("[]", encoding="utf-8")
    f.task("first", file_inputs=[{"path": manifest.name, "revision": "r1"}])
    f.task("later", depends_on=["first"])
    summary = f.engine.render_context(f.state(), [], f.now)
    summary_path = f.project / "summary.json"
    w.write_json(summary_path, summary)
    pin = {"path": summary_path.name, "sha256": sha(summary_path),
           "manifest_path": manifest.name, "manifest_sha256": sha(manifest)}
    refusal = refused(lambda: f.run("prepare", {"id": "first", "current_context": pin}), "unresolved blockers")
    check(summary["blockers"] == [{"code": "DEPENDENCY_NOT_ACCEPTED", "task_id": "later", "detail": "first"}],
          str(summary["blockers"]))
    ordinary = f.run("prepare", {"id": "first"})
    check(ordinary["arguments"]["task_name"] == "first", "ordinary prepare control")
    cli = run_cli(PACKAGE / "tools/render-active-run.py", "--project", f.project, "--codex-home", PACKAGE,
                  "--references", manifest, "--as-of", f.now)
    cli_error = json.loads(cli.stdout)
    flat = f.project / ".agent-workflow-v1-1/state.json"
    check(cli.returncode == 2 and cli_error["code"] == "CONTEXT_IO" and not flat.exists() and f.engine.path.is_file(),
          "unexpected renderer failure: " + cli.stdout)
    flat.write_bytes(f.engine.path.read_bytes())
    flat_control = run_cli(PACKAGE / "tools/render-active-run.py", "--project", f.project, "--codex-home", PACKAGE,
                           "--references", manifest, "--as-of", f.now)
    rendered = json.loads(flat_control.stdout)
    check(flat_control.returncode == 1 and rendered["context_version"] == 1
          and rendered["identity"]["run_id"] == "context" and rendered["blockers"] == summary["blockers"],
          "flat-copy positive control: " + flat_control.stdout)
    project = tmp / "status"
    project.mkdir()
    args = [PACKAGE / "scripts/candidate.py", "--manifest", MANIFEST, "--manifest-sha256", PIN,
            "--version", "1.1", "--project", project, "--run-id", "status", "workflow"]
    validated = run_cli(*args, "validate")
    check(validated.returncode == 0, validated.stderr)
    state = project / ".agent-workflow-v1-1/runs/status/state.json"
    check(not state.exists(), "unexpected state at validate")
    queried = run_cli(*args, "status")
    check(queried.returncode == 0 and json.loads(queried.stdout)["status"] == "inactive" and state.is_file(),
          queried.stderr)
    return {"evidence": "observed installed renderer and pinned candidate subprocesses plus core option comparison",
            "renderer_exit": cli.returncode, "renderer_code": cli_error["code"],
            "attempted_state": ".agent-workflow-v1-1/state.json",
            "existing_run_state": ".agent-workflow-v1-1/runs/context/state.json",
            "flat_copy_control_exit": flat_control.returncode, "flat_copy_control_rendered_context_version": 1,
            "unrelated_task_blockers": summary["blockers"], "summary_prepare": refusal,
            "ordinary_prepare_task": ordinary["arguments"]["task_name"],
            "candidate_validate_exit": validated.returncode, "state_present_before_status": False,
            "candidate_status_exit": queried.returncode, "state_after_status": w.read_json(state),
            "retry_pin_before_after": [None, sha(state)],
            "limit": "Observed status changes the missing-state fingerprint. No failed watcher startup or actual retry exercised here."}


def main():
    with tempfile.TemporaryDirectory(prefix="agwf-core-audit-") as directory:
        tmp = Path(directory)
        results = {"normal": lifecycle(tmp), "compact": late_archive(tmp, "compact"),
                   "complete": late_archive(tmp, "complete"), "restore": restore_drift(tmp),
                   "ordering": chronological(tmp), "context_and_status": context_and_status(tmp)}
    check(not tmp.exists(), "fixture cleanup")
    check(sha(MANIFEST) == PIN and all(sha(PACKAGE / name) == expected for name, expected in declared.items()),
          "installed package changed during tests")
    print(json.dumps({"manifest_sha256": PIN, "verified_payload_files": len(declared),
                      "python": sys.version.split()[0],
                      "verified_payload_unchanged_after_tests": True,
                      "checks": "Every listed observation is asserted before JSON emission.",
                      "inputs": "Synthetic local fixture observations; no live goal, native spawn, account, or watcher.",
                      "temporary_tree_removed": True, "results": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
