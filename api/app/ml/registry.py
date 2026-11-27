"""SQLite-backed model registry + file artifacts (api/models_store). Promotion only if better than the current production model."""
import json
from pathlib import Path


def next_version(conn, name):
    return conn.execute("SELECT COALESCE(MAX(version),0)+1 FROM model_registry WHERE name=?", (name,)).fetchone()[0]


def register(writer, name, version, path, metrics):
    writer.submit(lambda c: c.execute("INSERT INTO model_registry(name,version,path,metrics) VALUES (?,?,?,?)", (name, version, str(path), json.dumps(metrics, default=float))))


def production(conn, name):
    r = conn.execute("SELECT * FROM model_registry WHERE name=? AND stage='production' ORDER BY version DESC LIMIT 1", (name,)).fetchone()
    return dict(r) if r else None


def maybe_promote(writer, conn, name, version, key, lower_better=True):
    cur, new = production(conn, name), json.loads(conn.execute("SELECT metrics FROM model_registry WHERE name=? AND version=?", (name, version)).fetchone()[0])
    better = cur is None or (new[key] < json.loads(cur["metrics"])[key] if lower_better else new[key] > json.loads(cur["metrics"])[key])
    if better:
        def _p(c):
            c.execute("UPDATE model_registry SET stage='archived' WHERE name=? AND stage='production'", (name,))
            c.execute("UPDATE model_registry SET stage='production' WHERE name=? AND version=?", (name, version))
        writer.submit(_p)
    return better


def set_stage(writer, name, version, stage):
    """Manual promote / rollback (used by Model Ops with models:promote permission)."""
    def _s(c):
        if stage == "production":
            c.execute("UPDATE model_registry SET stage='archived' WHERE name=? AND stage='production'", (name,))
        c.execute("UPDATE model_registry SET stage=? WHERE name=? AND version=?", (stage, name, version))
    writer.submit(_s)
