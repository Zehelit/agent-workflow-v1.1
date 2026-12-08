"""Versioned task graphs with pinned inputs and one writer per path."""

from dataclasses import asdict, dataclass
import hashlib
from pathlib import Path
from graphlib import CycleError, TopologicalSorter

from .io_atomic import canonical_json
from .paths import UnsafePath, identifier, project_hashes, unique_paths
from .store import Store


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    role: str = "implementer"
    depends_on: tuple[str, ...] = ()
    claimed_writes: tuple[str, ...] = ()
    file_inputs: tuple[str, ...] = ()
    criteria: tuple[str, ...] = ()

    def __post_init__(self):
        identifier(self.task_id)
        identifier(self.role)
        object.__setattr__(self, "depends_on", tuple(dict.fromkeys(map(identifier, self.depends_on))))
        object.__setattr__(self, "claimed_writes", unique_paths(self.claimed_writes))
        object.__setattr__(self, "file_inputs", unique_paths(self.file_inputs))
        if self.claimed_writes and self.role in {"verifier", "researcher", "architect", "coordinator"}:
            raise ValueError(f"{self.role} cannot claim writes")
        if not all(isinstance(item, str) and item.strip() for item in self.criteria):
            raise ValueError("criteria must be nonempty strings")
        object.__setattr__(self, "criteria", tuple(self.criteria))


def _fingerprint(value):
    return hashlib.sha256(canonical_json(value)).hexdigest()


def _plan(specs):
    tasks = {}
    writers = {}
    for task in specs:
        if task.task_id in tasks:
            raise ValueError(f"duplicate task: {task.task_id}")
        tasks[task.task_id] = task
        for path in task.claimed_writes:
            folded = path.casefold()
            for other, owner in writers.items():
                if folded == other or folded.startswith(other + "/") or other.startswith(folded + "/"):
                    raise ValueError(f"write claim conflicts with {owner}: {path}")
            writers[folded] = task.task_id
    unique_paths(path for task in tasks.values() for path in (*task.claimed_writes, *task.file_inputs))
    for task in tasks.values():
        if unknown := set(task.depends_on) - tasks.keys():
            raise ValueError(f"unknown dependencies for {task.task_id}: {sorted(unknown)}")
    try:
        tuple(TopologicalSorter({name: spec.depends_on for name, spec in tasks.items()}).static_order())
    except CycleError as exc:
        raise ValueError("dependency cycle") from exc
    return tasks


class TaskGraph:
    def __init__(self, store: Store, project: Path):
        self.store = store
        self.project = Path(project)

    def install(self, run_id, specs, *, expected_version=None, tx=None) -> int:
        planned = _plan(specs)
        if tx is not None:
            return self._install(run_id, planned, expected_version, tx)
        with self.store.transaction(write=True) as tx:
            return self._install(run_id, planned, expected_version, tx)

    def _install(self, run_id, planned, expected_version, tx):
        state = self.store.run(run_id, tx)
        version = state.get("plan_version", 0)
        if expected_version is not None and expected_version != version:
            raise ValueError("plan version changed")
        for key, old in self.current(run_id, tx).items():
            if old["status"] == "running":
                raise ValueError(f"cannot replace an active writer or reviewer: {key}")
        events = self.store.records("subagent_events", run_id, tx)
        native = {(row["agent_id"], row["turn_id"]): set() for row in events.values()
                  if row["plan_version"] == version}
        for row in events.values():
            key = row["agent_id"], row["turn_id"]
            if row["plan_version"] == version and row["round"] is None:
                native[key].add(row["kind"])
        if any(kinds == {"start"} for kinds in native.values()):
            raise ValueError("cannot replace a plan while a native worker is active")
        version += 1
        for name, spec in planned.items():
            contract = {"revision": version, **asdict(spec)}
            record = {"contract": contract, "assignment_hash": _fingerprint(contract),
                      "status": "pending", "agent_id": None, "pins": {}, "output_hashes": {},
                      "invalid_reason": None}
            self.store.put("tasks", run_id, f"{version}:{name}", record, tx, immutable=True)
        state.update(plan_version=version, verifier=None)
        self.store.save_run(run_id, state, tx)
        return version

    def current(self, run_id, tx, *, state=None):
        if state is None:
            state = self.store.run(run_id, tx)
        prefix = f"{state.get('plan_version', 0)}:"
        return {key[len(prefix):]: value for key, value in self.store.records("tasks", run_id, tx).items()
                if key.startswith(prefix)}

    def _write(self, run_id, key, entry, tx):
        self.store.put("tasks", run_id, f"{entry['contract']['revision']}:{key}", entry, tx)

    def _invalidate(self, run_id, entries, tasks, tx):
        for name, reason in tasks.items():
            if entries[name]["status"] == "invalid":
                continue
            entries[name].update(status="invalid", invalid_reason=reason)
            self._write(run_id, name, entries[name], tx)

    def begin(self, run_id, task_id, agent_id):
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("an agent id is required")
        with self.store.transaction(write=True) as tx:
            entries = self.current(run_id, tx)
            invalid = self._check(run_id, entries, tx)
            error = self._begin(run_id, task_id, agent_id, entries, invalid, tx)
        if error:
            raise ValueError(error)

    def _begin(self, run_id, task_id, agent_id, entries, invalid, tx):
        entry = entries[task_id]
        contract = entry["contract"]
        if task_id in invalid or entry["status"] != "pending":
            return f"task is not dispatchable: {task_id}"
        if any(entries[dep]["status"] != "done" for dep in contract["depends_on"]):
            return f"unfinished dependencies: {task_id}"
        try:
            pins = project_hashes(self.project, contract["file_inputs"])
        except (UnsafePath, OSError):
            self._invalidate(run_id, entries, {task_id: "input could not be pinned"}, tx)
            return f"unsafe file inputs: {task_id}"
        entry.update(status="running", pins=pins, agent_id=agent_id)
        self._write(run_id, task_id, entry, tx)
        return None

    def finish(self, run_id, task_id, agent_id):
        with self.store.transaction(write=True) as tx:
            entries = self.current(run_id, tx)
            entry = entries[task_id]
            if entry["agent_id"] != agent_id or entry["status"] not in {"running", "done"}:
                raise ValueError(f"task is not owned by its reporting agent: {task_id}")
            invalid = self._check(run_id, entries, tx)
            if task_id not in invalid and entry["status"] == "running":
                try:
                    outputs = project_hashes(self.project, entry["contract"]["claimed_writes"])
                except (UnsafePath, OSError):
                    self._invalidate(run_id, entries, {task_id: "output could not be pinned"}, tx)
                    invalid = {task_id}
                else:
                    entry.update(status="done", output_hashes=outputs)
                    self._write(run_id, task_id, entry, tx)
        if task_id in invalid:
            raise ValueError(f"task inputs or outputs changed: {task_id}")
        return entry["output_hashes"]

    def fail(self, run_id, task_id, agent_id, reason):
        with self.store.transaction(write=True) as tx:
            entries = self.current(run_id, tx)
            entry = entries[task_id]
            if entry["agent_id"] != agent_id or entry["status"] not in {"running", "invalid"}:
                raise ValueError(f"task is not owned by its reporting agent: {task_id}")
            self._invalidate(run_id, entries, {task_id: reason}, tx)
            self._check(run_id, entries, tx)

    def invalidate_drift(self, run_id) -> tuple[str, ...]:
        with self.store.transaction(write=True) as tx:
            return tuple(sorted(self._check(run_id, self.current(run_id, tx), tx)))

    def _check(self, run_id, entries, tx):
        invalid = {}
        downstream = {name: set() for name in entries}
        dependencies = {name: entry["contract"]["depends_on"] for name, entry in entries.items()}
        order = tuple(TopologicalSorter(dependencies).static_order())
        for name in reversed(order):
            entry = entries[name]
            if entry["status"] == "done":
                downstream[name].update(entry["output_hashes"])
            for dependency in dependencies[name]:
                downstream[dependency].update(downstream[name])
        for name in order:
            entry = entries[name]
            contract = entry["contract"]
            if entry["status"] == "invalid":
                invalid[name] = entry["invalid_reason"]
            elif _fingerprint(contract) != entry["assignment_hash"]:
                invalid[name] = "assignment changed"
            elif any(dependency in invalid for dependency in contract["depends_on"]):
                invalid[name] = "dependency invalidated"
            elif entry["status"] in {"running", "done"}:
                pinned = {path: digest for path, digest in entry["pins"].items()
                          if path not in downstream[name] and path not in contract["claimed_writes"]}
                try:
                    expected = {**pinned, **entry["output_hashes"]}
                    if project_hashes(self.project, expected) != expected:
                        invalid[name] = "input or output drift"
                except (UnsafePath, OSError):
                    invalid[name] = "unsafe input or output"
        self._invalidate(run_id, entries, invalid, tx)
        return set(invalid)

    def verifier_context(self, run_id, task_id, *, git_diff, test_summary):
        with self.store.transaction(write=True) as tx:
            entries = self.current(run_id, tx)
            invalid = self._check(run_id, entries, tx)
            entry = entries[task_id]
        if task_id in invalid or entry["status"] != "done":
            raise ValueError("only current completed outputs can be submitted to verification")
        def bounded(text, limit):
            if not isinstance(text, str) or len(text) > limit:
                raise ValueError("verifier context exceeds its size budget")
            return text
        return {"git_diff": bounded(git_diff, 60_000), "changed_paths": sorted(entry["output_hashes"]),
                "output_hashes": entry["output_hashes"], "criteria": entry["contract"]["criteria"],
                "test_summary": bounded(test_summary, 8_000)}
