"""SQLite access: WAL mode, read connections per request, ONE writer thread for all writes."""
import queue
import sqlite3
import threading
from concurrent.futures import Future
from pathlib import Path
from typing import Any, Callable

SCHEMAS = [Path(__file__).with_name("schema.sql"), Path(__file__).with_name("schema_domain.sql"), Path(__file__).with_name("schema_phase4.sql"), Path(__file__).with_name("schema_phase6.sql"), Path(__file__).with_name("schema_workspace.sql")]


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


def init_db(path: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(path)
    for f in SCHEMAS:
        conn.executescript(f.read_text(encoding="utf-8"))
    conn.close()


class Writer:
    """Serialises every write (generator ticks, model outputs, user actions)."""

    def __init__(self, path: str) -> None:
        self._path = path
        self._q: "queue.Queue[tuple[Callable[[sqlite3.Connection], Any], Future] | None]" = queue.Queue()
        self._t = threading.Thread(target=self._run, name="db-writer", daemon=True)
        self._t.start()

    def _run(self) -> None:
        conn = connect(self._path)
        while True:
            item = self._q.get()
            if item is None:
                break
            fn, fut = item
            try:
                conn.execute("BEGIN IMMEDIATE")
                result = fn(conn)
                conn.execute("COMMIT")
                fut.set_result(result)
            except BaseException as exc:  # noqa: BLE001 - propagate to caller
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                fut.set_exception(exc)
        conn.close()

    def submit(self, fn: Callable[[sqlite3.Connection], Any], timeout: float = 15.0) -> Any:
        fut: Future = Future()
        self._q.put((fn, fut))
        return fut.result(timeout)

    def close(self) -> None:
        self._q.put(None)
        self._t.join(5)
