"""Flask application factory for MAA-Procure Intelligence (local-only API)."""
import secrets
from flask import Flask, g, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from .config import Config
from .db import Writer, connect, init_db
from .events import Hub
from .obs import init_observability

limiter = Limiter(key_func=get_remote_address, default_limits=["300 per minute"])


def create_app(overrides: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
    if not app.config["TESTING"] and len(app.config["JWT_SECRET"]) < 32:
        raise RuntimeError("JWT_SECRET missing/short. Run scripts/setup to generate api/.env")
    if app.config["TESTING"] and not app.config["JWT_SECRET"]:
        app.config["JWT_SECRET"] = secrets.token_hex(32)
    init_observability(app)

    init_db(app.config["DB_PATH"])
    app.extensions["writer"] = Writer(app.config["DB_PATH"])
    app.extensions["hub"] = Hub()
    from . import workspace as _ws
    _ws.seed_catalog(app.extensions["writer"])
    limiter.init_app(app)
    from pathlib import Path
    from .gen.sim import Simulator
    app.extensions["sim"] = Simulator(app.extensions["writer"], app.extensions["hub"], app.config["DB_PATH"],
                                      seed=app.config["SIM_SEED"], public_dir=Path(app.config["PUBLIC_DIR"]))

    app.extensions["scorer_box"] = {"s": None}
    from .ml.rescore import Rescorer
    app.extensions["rescorer"] = Rescorer(app)

    @app.before_request
    def _csrf_guard():
        # State-changing calls must carry a custom header a cross-site form cannot set.
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.headers.get("X-MAA-Client") != "web":
            return jsonify(error="missing client header"), 400

    @app.before_request
    def _open_db():
        g.db = connect(app.config["DB_PATH"])

    @app.teardown_request
    def _close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.after_request
    def _headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        resp.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        resp.headers["Cache-Control"] = "no-store"
        return resp

    from .auth import load_user
    app.before_request(load_user)

    from .routes import action_routes, auth_routes, control_routes, domain_routes, phase6_routes, phase6b_routes, phase7_routes, phase8_routes, health_routes, stream_routes, users_routes, workspace_routes
    for bp in (health_routes.bp, auth_routes.bp, users_routes.bp, control_routes.bp, stream_routes.bp, domain_routes.bp, action_routes.bp, phase6_routes.bp, phase6b_routes.bp, phase7_routes.bp, phase8_routes.bp, workspace_routes.bp):
        app.register_blueprint(bp)
    return app
