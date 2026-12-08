"""Versioned SQLite store. Connections live for one transaction."""

from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3

from .io_atomic import canonical_json, strict_loads
from .locks import FileLock
from .paths import check_ancestry, checked_stat, identifier


SCHEMA_VERSION = 3
TABLES = ("tasks", "subagent_events", "debate_rounds", "checkpoints",
          "decision_holds", "stop_blocks", "audit_log")


class Store:
    def __init__(self, path: Path):
        self.path = check_ancestry(Path(path))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with FileLock(self.path.with_name(self.path.name + ".lock")):
            with closing(self._connect()) as tx:
                version = tx.execute("PRAGMA user_version").fetchone()[0]
                if version == SCHEMA_VERSION:
                    return
                if version != 0 or tx.execute(
                    "SELECT 1 FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'"
                ).fetchone():
                    raise ValueError(f"unsupported store schema version: {version}")
                if tx.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                    raise OSError("SQLite WAL could not be enabled")
                with tx:
                    tx.execute("BEGIN IMMEDIATE")
                    tx.execute("CREATE TABLE runs (run_id TEXT PRIMARY KEY, data BLOB NOT NULL)")
                    for table in TABLES:
                        tx.execute(f"""CREATE TABLE {table} (
                            run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
                            record_id TEXT NOT NULL, data BLOB NOT NULL,
                            PRIMARY KEY (run_id, record_id)) WITHOUT ROWID""")
                    tx.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    def _connect(self):
        check_ancestry(self.path.parent)
        for name in (self.path, self.path.with_name(self.path.name + "-wal"),
                     self.path.with_name(self.path.name + "-shm")):
            checked_stat(name)
        conn = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        try:
            conn.execute("PRAGMA busy_timeout=5000")
            conn.execute("PRAGMA foreign_keys=ON")
        except BaseException:
            conn.close()
            raise
        return conn

    @contextmanager
    def transaction(self, *, write=False):
        with closing(self._connect()) as tx, tx:
            if not write:
                tx.execute("PRAGMA query_only=ON")
            tx.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield tx

    def create_run(self, run_id, state, tx=None):
        identifier(run_id)
        if tx is None:
            with self.transaction(write=True) as transaction:
                self.create_run(run_id, state, transaction)
            return
        tx.execute("INSERT INTO runs VALUES (?, ?)", (run_id, canonical_json(state)))

    def run(self, run_id, tx=None):
        if tx is None:
            with self.transaction() as transaction:
                return self.run(run_id, transaction)
        row = tx.execute("SELECT data FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if row is None:
            raise KeyError(run_id)
        return strict_loads(row[0])

    def save_run(self, run_id, state, tx):
        count = tx.execute("UPDATE runs SET data=? WHERE run_id=?",
                           (canonical_json(state), run_id)).rowcount
        if not count:
            raise KeyError(run_id)

    @staticmethod
    def _table(table):
        if table not in TABLES:
            raise ValueError(f"unknown table: {table}")
        return table

    def put(self, table, run_id, record_id, data, tx, *, immutable=False):
        table = self._table(table)
        conflict = ("ON CONFLICT DO NOTHING" if immutable
                    else "ON CONFLICT DO UPDATE SET data=excluded.data")
        payload = canonical_json(data)
        count = tx.execute(f"INSERT INTO {table} VALUES (?, ?, ?) {conflict}",
                           (run_id, record_id, payload)).rowcount
        if not count and self.get(table, run_id, record_id, tx) != data:
            raise ValueError(f"record already sealed: {table}/{record_id}")

    def get(self, table, run_id, record_id, tx):
        table = self._table(table)
        row = tx.execute(f"SELECT data FROM {table} WHERE run_id=? AND record_id=?",
                         (run_id, record_id)).fetchone()
        return strict_loads(row[0]) if row else None

    def records(self, table, run_id, tx):
        table = self._table(table)
        rows = tx.execute(f"SELECT record_id, data FROM {table} WHERE run_id=? ORDER BY record_id",
                          (run_id,))
        return {key: strict_loads(value) for key, value in rows}

    def delete(self, table, run_id, record_id, tx):
        table = self._table(table)
        tx.execute(f"DELETE FROM {table} WHERE run_id=? AND record_id=?", (run_id, record_id))

    def snapshot(self, run_id, tx):
        return {"schema_version": SCHEMA_VERSION, "run_id": run_id, "run": self.run(run_id, tx),
                **{table: self.records(table, run_id, tx) for table in TABLES}}
