from flask import Blueprint, Response, current_app, stream_with_context
from ..rbac import require_perm

bp = Blueprint("stream", __name__, url_prefix="/api")


@bp.get("/events/stream")
@require_perm("events:read")
def stream():
    hub = current_app.extensions["hub"]
    resp = Response(stream_with_context(hub.stream()), mimetype="text/event-stream")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["X-Accel-Buffering"] = "no"
    return resp
