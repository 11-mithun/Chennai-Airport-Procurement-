"""Append-only event log + in-process SSE hub (every page updates live from this)."""
import json
import queue
import threading
from typing import Any, Iterator


class Hub:
    def __init__(self) -> None:
        self._subs: set["queue.Queue[str]"] = set()
        self._lock = threading.Lock()

    def publish(self, event: dict[str, Any]) -> None:
        data = json.dumps(event, separators=(",", ":"))
        with self._lock:
            for q in list(self._subs):
                try:
                    q.put_nowait(data)
                except queue.Full:
                    self._subs.discard(q)  # drop slow consumers

    def stream(self, heartbeat: float = 15.0) -> Iterator[str]:
        q: "queue.Queue[str]" = queue.Queue(maxsize=256)
        with self._lock:
            self._subs.add(q)
        try:
            yield "retry: 3000\n\n"
            while True:
                try:
                    yield f"data: {q.get(timeout=heartbeat)}\n\n"
                except queue.Empty:
                    yield ": keep-alive\n\n"
        finally:
            with self._lock:
                self._subs.discard(q)


def append_event(writer, hub: Hub, type_: str, actor: str, source: str, entity: str = "", payload: dict | None = None) -> int:
    body = json.dumps(payload or {}, separators=(",", ":"))

    def _write(conn):
        cur = conn.execute(
            "INSERT INTO events(type,actor,entity,payload,source) VALUES (?,?,?,?,?)",
            (type_, actor, entity, body, source),
        )
        return cur.lastrowid

    eid = writer.submit(_write)
    hub.publish({"id": eid, "type": type_, "actor": actor, "entity": entity, "source": source, "payload": payload or {}})
    return eid
