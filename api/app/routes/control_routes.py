"""Generator control exists ONLY at app start: one admin call, then locked."""
from flask import Blueprint, current_app, g, jsonify, request
from ..events import append_event
from ..rbac import require_perm

bp = Blueprint("control", __name__, url_prefix="/api/control")


@bp.get("/status")
@require_perm("dashboard:read")
def status():
    row = g.db.execute("SELECT value FROM runtime_state WHERE key='generator_started'").fetchone()
    cfg = g.db.execute("SELECT value FROM runtime_state WHERE key='generator_config'").fetchone()
    return jsonify(started=row["value"] == "1", config=cfg["value"] if cfg else None)


@bp.post("/start")
@require_perm("control:start")
def start():
    body = request.get_json(silent=True) or {}
    speed = body.get("speed", 1)
    if speed not in (1, 2, 5, 10):
        return jsonify(error="speed must be 1, 2, 5 or 10"), 400
    w = current_app.extensions["writer"]

    def _claim(conn):
        cur = conn.execute("UPDATE runtime_state SET value='1' WHERE key='generator_started' AND value='0'")
        if cur.rowcount == 1:
            conn.execute("INSERT OR REPLACE INTO runtime_state(key,value) VALUES ('generator_config',?)", (f"speed={speed}",))
        return cur.rowcount == 1

    if not w.submit(_claim):
        return jsonify(error="generator already started; control is locked"), 409
    append_event(w, current_app.extensions["hub"], "generator.started", g.user["username"], "user", "generator", {"speed": speed})
    if current_app.config["RESCORE_THREAD"]:
        current_app.extensions["rescorer"].start()
    current_app.extensions["sim"].start(speed, run_thread=current_app.config["SIM_RUN_THREAD"])
    return jsonify(started=True, speed=speed)
